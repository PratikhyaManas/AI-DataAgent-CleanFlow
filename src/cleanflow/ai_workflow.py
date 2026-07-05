from __future__ import annotations

import json
import os
from dataclasses import asdict
from typing import Any

import pandas as pd  # type: ignore[import-untyped]

from .models import RuleConfig


def parse_confidence(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        out = float(value)
    elif isinstance(value, str):
        s = value.strip().replace("%", "")
        try:
            out = float(s)
            if "%" in value or out > 1.0:
                out = out / 100.0
        except ValueError:
            return None
    else:
        return None

    if out < 0:
        return 0.0
    if out > 1:
        return 1.0
    return out


def _resolve_provider_settings(
    provider: str,
    model_override: str | None,
    base_url_override: str | None,
    api_key_override: str | None,
) -> dict[str, Any]:
    provider_key = provider.strip().lower()
    if provider_key == "azure":
        api_key = api_key_override or os.getenv("AZURE_OPENAI_API_KEY") or os.getenv("OPENAI_API_KEY")
        model = model_override or os.getenv("AZURE_OPENAI_MODEL") or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        base_url = (
            base_url_override
            or os.getenv("AZURE_OPENAI_ENDPOINT")
            or os.getenv("OPENAI_BASE_URL")
        )
        api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-08-01-preview")
        return {
            "provider": "azure",
            "api_key": api_key,
            "model": model,
            "base_url": base_url,
            "api_version": api_version,
        }

    if provider_key == "github":
        api_key = api_key_override or os.getenv("GITHUB_TOKEN") or os.getenv("OPENAI_API_KEY")
        model = model_override or os.getenv("GITHUB_MODEL") or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        base_url = base_url_override or os.getenv("GITHUB_MODELS_BASE_URL") or "https://models.inference.ai.azure.com"
        return {
            "provider": "github",
            "api_key": api_key,
            "model": model,
            "base_url": base_url,
            "api_version": None,
        }

    api_key = api_key_override or os.getenv("OPENAI_API_KEY")
    model = model_override or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    base_url = base_url_override or os.getenv("OPENAI_BASE_URL")
    return {
        "provider": "openai",
        "api_key": api_key,
        "model": model,
        "base_url": base_url,
        "api_version": None,
    }


def _safe_json_extract(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()
    return json.loads(text)


def merge_rule_overrides(base: RuleConfig, overrides: dict[str, Any]) -> RuleConfig:
    data = asdict(base)
    for key, value in overrides.items():
        if key in data and isinstance(value, bool):
            data[key] = value
    return RuleConfig(**data)


def recommend_workflow(
    df: pd.DataFrame,
    required_columns: list[str],
    base_rule_config: RuleConfig,
    provider: str = "openai",
    model_override: str | None = None,
    base_url_override: str | None = None,
    api_key_override: str | None = None,
    max_rows: int = 25,
) -> tuple[dict[str, Any] | None, str | None, dict[str, Any]]:
    settings = _resolve_provider_settings(
        provider=provider,
        model_override=model_override,
        base_url_override=base_url_override,
        api_key_override=api_key_override,
    )
    api_key = settings["api_key"]
    model = settings["model"]
    base_url = settings["base_url"]

    trace: dict[str, Any] = {
        "provider": settings["provider"],
        "model": model,
        "base_url": base_url,
        "api_version": settings.get("api_version"),
        "request": {},
        "response_text": "",
        "parsed_response": {},
        "error": None,
    }

    if not api_key:
        trace["error"] = "API key is not configured for selected provider."
        return None, "API key is not configured for selected provider.", trace

    try:
        from openai import AzureOpenAI, OpenAI  # type: ignore[import-not-found]
    except Exception:
        trace["error"] = "openai package is not installed."
        return None, "openai package is not installed.", trace

    if settings["provider"] == "azure":
        if not base_url:
            trace["error"] = "AZURE_OPENAI_ENDPOINT or OPENAI_BASE_URL is not configured."
            return None, "AZURE_OPENAI_ENDPOINT or OPENAI_BASE_URL is not configured.", trace
        client = AzureOpenAI(
            api_key=api_key,
            azure_endpoint=base_url,
            api_version=settings["api_version"],
        )
    else:
        client = OpenAI(api_key=api_key, base_url=base_url)

    sample_rows = df.head(max_rows).fillna("").to_dict(orient="records")
    payload = {
        "columns": [str(c) for c in df.columns],
        "required_columns": required_columns,
        "sample_rows": sample_rows,
        "current_rule_config": asdict(base_rule_config),
    }

    system = (
        "You are a data-cleaning workflow planner. Return only strict JSON. "
        "Infer column mapping, rule toggles, and likely PII columns from sample data."
    )
    user = (
        "Return JSON with keys: column_mapping, rule_overrides, pii_columns, confidence, rationale. "
        "Rules: column_mapping must map source->target where target is one of required_columns. "
        "rule_overrides must only include known rule keys and boolean values. "
        "pii_columns must list source columns likely containing PII. "
        "Do not include markdown.\n\n"
        + json.dumps(payload)
    )
    trace["request"] = {
        "system": system,
        "user": user,
        "payload": payload,
    }

    try:
        response = client.chat.completions.create(
            model=model,
            temperature=0,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        content = response.choices[0].message.content or "{}"
        trace["response_text"] = content
        parsed = _safe_json_extract(content)
    except Exception as exc:  # noqa: BLE001
        trace["error"] = f"AI planner call failed: {exc}"
        return None, f"AI planner call failed: {exc}", trace

    mapping = parsed.get("column_mapping", {})
    if not isinstance(mapping, dict):
        mapping = {}

    valid_targets = set(required_columns)
    sanitized_mapping: dict[str, str] = {}
    used_targets: set[str] = set()
    for source, target in mapping.items():
        if not isinstance(source, str) or not isinstance(target, str):
            continue
        if target not in valid_targets or target in used_targets:
            continue
        if source not in df.columns:
            continue
        sanitized_mapping[source] = target
        used_targets.add(target)

    rule_overrides = parsed.get("rule_overrides", {})
    if not isinstance(rule_overrides, dict):
        rule_overrides = {}

    pii_columns = parsed.get("pii_columns", [])
    if not isinstance(pii_columns, list):
        pii_columns = []
    pii_columns = [c for c in pii_columns if isinstance(c, str) and c in df.columns]

    out = {
        "column_mapping": sanitized_mapping,
        "rule_overrides": rule_overrides,
        "pii_columns": sorted(set(pii_columns)),
        "confidence": parse_confidence(parsed.get("confidence", None)),
        "rationale": parsed.get("rationale", []),
    }
    trace["parsed_response"] = out
    return out, None, trace
