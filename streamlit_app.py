from __future__ import annotations

from difflib import get_close_matches
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from typing import Any
import zipfile
from dataclasses import asdict

import pandas as pd  # type: ignore[import-untyped]
import streamlit as st

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from cleanflow.config import PipelinePaths  # noqa: E402
from cleanflow.models import RuleConfig  # noqa: E402
from cleanflow.pipeline import run_pipeline  # noqa: E402
from cleanflow.transforms import parse_amount  # noqa: E402
from cleanflow.ai_workflow import merge_rule_overrides, recommend_workflow  # noqa: E402

REQUIRED_COLUMNS = [
    "order_id",
    "customer_name",
    "email",
    "phone",
    "country",
    "order_date",
    "order_amount",
    "quantity",
    "is_returning_customer",
    "notes",
]

COLUMN_ALIASES = {
    "order_id": ["order id", "orderid", "id", "order_number", "order no"],
    "customer_name": ["customer name", "name", "customer", "client_name"],
    "email": ["email address", "mail", "e-mail"],
    "phone": ["phone number", "mobile", "contact number", "telephone"],
    "country": ["nation", "country_name"],
    "order_date": ["order date", "date", "purchase_date", "transaction_date"],
    "order_amount": ["order amount", "amount", "total", "price", "total_amount"],
    "quantity": ["qty", "units", "count"],
    "is_returning_customer": ["returning customer", "is returning", "is_repeat_customer"],
    "notes": ["note", "comments", "remark", "remarks"],
}

DATA_DICTIONARY = [
    {"column": "order_id", "description": "Unique order identifier", "example": "ORD-1001"},
    {"column": "customer_name", "description": "Customer full name", "example": "Anna Muller"},
    {"column": "email", "description": "Customer email address", "example": "anna@example.com"},
    {"column": "phone", "description": "Customer phone", "example": "+49 555 123456"},
    {"column": "country", "description": "Country name", "example": "Germany"},
    {"column": "order_date", "description": "Date of order", "example": "2024-01-20"},
    {"column": "order_amount", "description": "Total order amount", "example": "120.50"},
    {"column": "quantity", "description": "Quantity purchased", "example": "2"},
    {
        "column": "is_returning_customer",
        "description": "Whether customer is returning",
        "example": "yes",
    },
    {"column": "notes", "description": "Free text order notes", "example": "Gift wrap requested"},
]

RULE_IMPACT_LABELS = [
    "Remove exact duplicate rows",
    "Remove near-duplicate rows (case/whitespace-insensitive email+name match)",
    "Standardize customer_name",
    "Standardize email and flag invalid values",
    "Normalize country names",
    "Normalize phone missing marker",
    "Parse order_date into datetime",
    "Convert order_amount to numeric",
    "Flag order_amount outliers via IQR",
    "Flag invalid quantity values",
    "Normalize is_returning_customer to bool",
    "Clean notes free text",
]


def apply_custom_styles() -> None:
    st.markdown(
        """
        <style>
        .stApp {
            background:
                radial-gradient(1200px 400px at 10% -20%, #d7f5e9 0%, transparent 55%),
                radial-gradient(1000px 420px at 100% -10%, #e8f0ff 0%, transparent 60%),
                #f6f8fb;
        }
        .block-container {
            padding-top: 1.2rem;
            max-width: 1180px;
        }
        .cf-hero {
            background: linear-gradient(135deg, #0f766e 0%, #1d4ed8 100%);
            color: #ffffff;
            border-radius: 16px;
            padding: 1.2rem 1.25rem;
            box-shadow: 0 10px 28px rgba(15, 23, 42, 0.16);
            margin-bottom: 1rem;
        }
        .cf-hero h1 {
            margin: 0;
            font-size: 1.65rem;
            font-weight: 700;
            letter-spacing: 0.2px;
        }
        .cf-hero p {
            margin: 0.45rem 0 0 0;
            font-size: 0.95rem;
            opacity: 0.95;
        }
        .cf-pill-row {
            margin-top: 0.85rem;
            display: flex;
            flex-wrap: wrap;
            gap: 0.45rem;
        }
        .cf-pill {
            background: rgba(255, 255, 255, 0.18);
            border: 1px solid rgba(255, 255, 255, 0.25);
            padding: 0.26rem 0.58rem;
            border-radius: 999px;
            font-size: 0.78rem;
        }
        .cf-section-note {
            background: #ffffff;
            border: 1px solid #e5e7eb;
            border-radius: 12px;
            padding: 0.65rem 0.8rem;
            color: #334155;
            margin-bottom: 0.75rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_hero() -> None:
    st.markdown(
        """
        <div class="cf-hero">
                    <h1>🧼 CleanFlow Data Agent</h1>
          <p>Upload CSV or Excel files, standardize and validate data with auditable rules, and export clean outputs with logs and reports.</p>
          <div class="cf-pill-row">
            <span class="cf-pill">Batch Cleaning</span>
            <span class="cf-pill">Rule Toggles</span>
            <span class="cf-pill">Preview Mode</span>
            <span class="cf-pill">PII Masking</span>
            <span class="cf-pill">Excel Multi-sheet</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _normalize_header(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_")


def _build_alias_index() -> tuple[dict[str, str], list[str]]:
    alias_to_target: dict[str, str] = {}
    for target in REQUIRED_COLUMNS:
        alias_to_target[_normalize_header(target)] = target
        for alias in COLUMN_ALIASES.get(target, []):
            alias_to_target[_normalize_header(alias)] = target
    return alias_to_target, list(alias_to_target.keys())


def auto_map_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    alias_to_target, alias_keys = _build_alias_index()
    used_targets: set[str] = set()
    rename_map: dict[str, str] = {}

    for original_col in df.columns:
        normalized = _normalize_header(str(original_col))
        mapped_target = alias_to_target.get(normalized)

        if mapped_target is None:
            close = get_close_matches(normalized, alias_keys, n=1, cutoff=0.82)
            if close:
                mapped_target = alias_to_target[close[0]]

        if mapped_target is None or mapped_target in used_targets:
            continue

        rename_map[original_col] = mapped_target
        used_targets.add(mapped_target)

    return df.rename(columns=rename_map), rename_map


def apply_manual_mapping_ui(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str], list[str]]:
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if not missing:
        return df, {}, []

    source_columns = [col for col in df.columns if col not in REQUIRED_COLUMNS]
    if not source_columns:
        return df, {}, missing

    st.subheader("🧭 Manual Mapping Override")
    st.write("Map unmatched source columns to required fields.")

    used_targets = {col for col in df.columns if col in REQUIRED_COLUMNS}
    manual_map: dict[str, str] = {}

    for source_col in source_columns:
        available_targets = [target for target in REQUIRED_COLUMNS if target not in used_targets]
        choice = st.selectbox(
            f"Map '{source_col}' to",
            options=["-- skip --"] + available_targets,
            key=f"map_{source_col}",
        )
        if choice != "-- skip --":
            manual_map[source_col] = choice
            used_targets.add(choice)

    if not manual_map:
        return df, {}, [col for col in REQUIRED_COLUMNS if col not in df.columns]

    for destination in manual_map.values():
        if destination in df.columns:
            df = df.drop(columns=[destination])

    df = df.rename(columns=manual_map)
    return df, manual_map, [col for col in REQUIRED_COLUMNS if col not in df.columns]


def apply_recommended_mapping(df: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    if not mapping:
        return df
    used_targets: set[str] = set()
    valid_map: dict[str, str] = {}
    for source, target in mapping.items():
        if source in df.columns and target in REQUIRED_COLUMNS and target not in used_targets:
            valid_map[source] = target
            used_targets.add(target)
    if not valid_map:
        return df

    for destination in valid_map.values():
        if destination in df.columns:
            df = df.drop(columns=[destination])

    return df.rename(columns=valid_map)


def read_csv_optimized(uploaded_file: Any, optimize_large: bool) -> pd.DataFrame:
    if optimize_large:
        return pd.read_csv(uploaded_file, dtype=str, low_memory=True)
    return pd.read_csv(uploaded_file, dtype=str)


def read_uploaded_dataset(uploaded_file: Any, optimize_large: bool, process_all_sheets: bool) -> list[tuple[str, pd.DataFrame]]:
    suffix = Path(uploaded_file.name).suffix.lower()
    datasets: list[tuple[str, pd.DataFrame]] = []

    if suffix == ".csv":
        datasets.append(("sheet1", read_csv_optimized(uploaded_file, optimize_large)))
        return datasets

    if suffix == ".xlsx":
        xls = pd.ExcelFile(uploaded_file)
        sheets = xls.sheet_names if process_all_sheets else [xls.sheet_names[0]]
        for sheet in sheets:
            datasets.append((sheet, pd.read_excel(xls, sheet_name=sheet, dtype=str)))
        return datasets

    raise ValueError("Unsupported file type. Upload CSV or Excel (.xlsx).")


def render_data_dictionary() -> None:
    st.markdown(
        "<div class='cf-section-note'>📘 Expected schema for customer-orders persona and example values.</div>",
        unsafe_allow_html=True,
    )
    st.dataframe(pd.DataFrame(DATA_DICTIONARY), use_container_width=True)


def detect_pii_columns(df: pd.DataFrame) -> list[str]:
    pii_cols: list[str] = []
    for col in df.columns:
        lname = col.lower()
        sample = df[col].dropna().astype(str).head(50)
        if "email" in lname or sample.str.contains(r"@", regex=True).any():
            pii_cols.append(col)
            continue
        if "phone" in lname or sample.str.contains(r"\d{7,}", regex=True).any():
            pii_cols.append(col)
            continue
        if "name" in lname:
            pii_cols.append(col)
    return sorted(set(pii_cols))


def _mask_email(value: Any) -> Any:
    if pd.isna(value):
        return value
    s = str(value)
    if "@" not in s:
        return s
    local, domain = s.split("@", 1)
    if not local:
        return "***@" + domain
    return local[0] + "***@" + domain


def _mask_phone(value: Any) -> Any:
    if pd.isna(value):
        return value
    digits = re.sub(r"\D", "", str(value))
    if len(digits) <= 4:
        return "*" * len(digits)
    return "*" * (len(digits) - 4) + digits[-4:]


def _mask_name(value: Any) -> Any:
    if pd.isna(value):
        return value
    s = str(value).strip()
    if not s:
        return s
    parts = s.split()
    return " ".join([p[0] + "***" for p in parts if p])


def mask_pii(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        lower = col.lower()
        if col not in out.columns:
            continue
        if "email" in lower:
            out[col] = out[col].apply(_mask_email)
        elif "phone" in lower:
            out[col] = out[col].apply(_mask_phone)
        elif "name" in lower:
            out[col] = out[col].apply(_mask_name)
        else:
            out[col] = out[col].astype(str).str[:1] + "***"
    return out


def to_output_bytes(df: pd.DataFrame, output_suffix: str) -> tuple[bytes, str, str]:
    if output_suffix == ".csv":
        return df.to_csv(index=False).encode("utf-8"), "text/csv", "customer_orders_clean.csv"

    output = BytesIO()
    df.to_excel(output, index=False)
    output.seek(0)
    return (
        output.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "customer_orders_clean.xlsx",
    )


def analyze_dataset_for_validation(df: pd.DataFrame) -> tuple[dict[str, Any], dict[str, Any]]:
    exact_duplicates = 0
    if "order_id" in df.columns:
        exact_duplicates = int(
            df.duplicated(subset=[c for c in df.columns if c != "order_id"], keep="first").sum()
        )
    else:
        exact_duplicates = int(df.duplicated(keep="first").sum())

    near_duplicates = 0
    if {"email", "customer_name"}.issubset(df.columns):
        email_key = df["email"].astype(str).str.strip().str.lower()
        name_key = df["customer_name"].astype(str).str.strip().str.lower()
        near_duplicates = int(pd.DataFrame({"e": email_key, "n": name_key}).duplicated().sum())

    invalid_emails = 0
    if "email" in df.columns:
        invalid_emails = int(
            (~df["email"].astype(str).str.strip().str.lower().str.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", na=False)).sum()
        )

    negative_quantity = 0
    if "quantity" in df.columns:
        qty = pd.to_numeric(df["quantity"], errors="coerce")
        negative_quantity = int((qty < 0).sum())

    amount_outliers = 0
    if "order_amount" in df.columns:
        amt = df["order_amount"].apply(parse_amount)
        if amt.notna().sum() >= 4:
            q1, q3 = amt.quantile([0.25, 0.75])
            iqr = q3 - q1
            lower, upper = q1 - 1.5 * iqr, q3 + 1.5 * iqr
            amount_outliers = int(((amt < lower) | (amt > upper)).sum())

    missing_by_column = {
        col: int(df[col].isna().sum()) for col in df.columns if int(df[col].isna().sum()) > 0
    }

    stats = {
        "row_count": int(df.shape[0]),
        "column_count": int(df.shape[1]),
        "exact_duplicates": exact_duplicates,
        "near_duplicates": near_duplicates,
        "invalid_emails": invalid_emails,
        "negative_quantity": negative_quantity,
        "amount_outliers": amount_outliers,
    }
    details = {"missing_by_column": missing_by_column}
    return stats, details


def build_change_diff(raw_df: pd.DataFrame, clean_df: pd.DataFrame) -> pd.DataFrame:
    if "order_id" not in raw_df.columns or "order_id" not in clean_df.columns:
        return pd.DataFrame(columns=["order_id", "column", "before", "after"])

    left = raw_df.drop_duplicates(subset=["order_id"], keep="first").set_index("order_id")
    right = clean_df.drop_duplicates(subset=["order_id"], keep="first").set_index("order_id")
    common_ids = left.index.intersection(right.index)
    compare_cols = [c for c in REQUIRED_COLUMNS if c in left.columns and c in right.columns]

    if len(common_ids) == 0 or not compare_cols:
        return pd.DataFrame(columns=["order_id", "column", "before", "after"])

    left_cmp = left.loc[common_ids, compare_cols].astype("string").fillna("<NA>")
    right_cmp = right.loc[common_ids, compare_cols].astype("string").fillna("<NA>")
    diff_mask = left_cmp.ne(right_cmp)

    rows: list[dict[str, Any]] = []
    for col in compare_cols:
        changed_ids = diff_mask.index[diff_mask[col]].tolist()
        for order_id in changed_ids:
            rows.append(
                {
                    "order_id": order_id,
                    "column": col,
                    "before": left_cmp.at[order_id, col],
                    "after": right_cmp.at[order_id, col],
                }
            )

    return pd.DataFrame(rows)


def aggregate_rule_impact(transformation_log: list[dict[str, Any]]) -> dict[str, int]:
    counters: dict[str, int] = {name: 0 for name in RULE_IMPACT_LABELS}
    for item in transformation_log:
        step_name = str(item.get("step", ""))
        if step_name in counters:
            counters[step_name] += int(item.get("rows_affected", 0))
    return counters


def build_rule_impact_dataframe(
    current_impact: dict[str, int],
    baseline_impact: dict[str, int] | None,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for rule_name in RULE_IMPACT_LABELS:
        current_value = int(current_impact.get(rule_name, 0))
        if baseline_impact is None:
            rows.append({"rule": rule_name, "rows_affected_current": current_value})
        else:
            baseline_value = int(baseline_impact.get(rule_name, 0))
            rows.append(
                {
                    "rule": rule_name,
                    "rows_affected_baseline": baseline_value,
                    "rows_affected_current": current_value,
                    "delta_current_minus_baseline": current_value - baseline_value,
                }
            )
    df = pd.DataFrame(rows)
    if baseline_impact is None:
        return df.sort_values(by="rows_affected_current", ascending=False, kind="stable")
    return df.sort_values(
        by="delta_current_minus_baseline",
        key=lambda s: s.abs(),
        ascending=False,
        kind="stable",
    )


def render_rule_impact_table(impact_df: pd.DataFrame, has_baseline: bool) -> None:
    if impact_df.empty:
        st.info("No rule-impact rows available.")
        return

    if not has_baseline:
        st.dataframe(impact_df, use_container_width=True)
        return

    def _delta_style(value: Any) -> str:
        try:
            val = float(value)
        except (TypeError, ValueError):
            return ""
        if val > 0:
            return "color: #166534; background-color: #dcfce7; font-weight: 700;"
        if val < 0:
            return "color: #991b1b; background-color: #fee2e2; font-weight: 700;"
        return "color: #334155; background-color: #f8fafc;"

    styled = impact_df.style.applymap(_delta_style, subset=["delta_current_minus_baseline"])
    st.dataframe(styled, use_container_width=True)


def build_rule_config_from_ui(optimize_large: bool) -> RuleConfig:
    with st.sidebar:
        st.header("⚙️ Rule Toggles")
        if optimize_large:
            st.caption("Large-file optimization enabled: heavy rules default to OFF.")

        return RuleConfig(
            remove_exact_duplicates=st.checkbox("Remove exact duplicates", value=True),
            remove_near_duplicates=st.checkbox(
                "Remove near duplicates",
                value=not optimize_large,
            ),
            standardize_customer_name=st.checkbox("Standardize customer_name", value=True),
            standardize_email_and_validate=st.checkbox("Standardize + validate email", value=True),
            normalize_country=st.checkbox("Normalize country", value=True),
            normalize_phone_missing=st.checkbox("Normalize phone missing markers", value=True),
            parse_order_date=st.checkbox("Parse order_date", value=True),
            parse_order_amount=st.checkbox("Parse order_amount", value=True),
            detect_order_amount_outliers=st.checkbox(
                "Detect amount outliers",
                value=not optimize_large,
            ),
            flag_invalid_quantity=st.checkbox("Flag invalid quantity", value=True),
            normalize_returning_customer=st.checkbox("Normalize returning customer", value=True),
            clean_notes_text=st.checkbox("Clean notes text", value=not optimize_large),
        )


def process_single_dataset(
    dataset_name: str,
    raw_df: pd.DataFrame,
    output_suffix: str,
    rule_config: RuleConfig,
    preview_only: bool,
    validation_only: bool,
    compare_rule_impact: bool,
    mask_pii_enabled: bool,
    mask_columns: list[str],
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmp_dir:
        temp_root = Path(tmp_dir)
        paths = PipelinePaths(
            raw_path=temp_root / "data" / "raw" / "input.csv",
            clean_path=temp_root / "data" / "processed" / "customer_orders_clean.csv",
            log_path=temp_root / "reports" / "transformation_log.json",
            report_path=temp_root / "reports" / "data_quality_report.md",
        )

        paths.raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_df.to_csv(paths.raw_path, index=False)

        if validation_only:
            validation_stats, validation_details = analyze_dataset_for_validation(raw_df)
            return {
                "dataset_name": dataset_name,
                "stats": validation_stats,
                "validation_details": validation_details,
                "clean_df": raw_df,
                "report_text": "",
                "log_text": "",
                "transformation_log": [],
                "rule_impact_current": {},
                "rule_impact_baseline": {},
                "diff_df": pd.DataFrame(),
                "file_bytes": b"",
                "mime_type": "",
                "clean_filename": "",
            }

        stats = run_pipeline(paths, rule_config=rule_config)
        clean_df = pd.read_csv(paths.clean_path)

        if mask_pii_enabled and mask_columns:
            clean_df = mask_pii(clean_df, mask_columns)

        report_text = paths.report_path.read_text(encoding="utf-8")
        log_text = paths.log_path.read_text(encoding="utf-8")
        transformation_log = json.loads(log_text)
        rule_impact_current = aggregate_rule_impact(transformation_log)
        rule_impact_baseline: dict[str, int] = {}

        if compare_rule_impact:
            baseline_paths = PipelinePaths(
                raw_path=temp_root / "baseline" / "data" / "raw" / "input.csv",
                clean_path=temp_root / "baseline" / "data" / "processed" / "customer_orders_clean.csv",
                log_path=temp_root / "baseline" / "reports" / "transformation_log.json",
                report_path=temp_root / "baseline" / "reports" / "data_quality_report.md",
            )
            baseline_paths.raw_path.parent.mkdir(parents=True, exist_ok=True)
            raw_df.to_csv(baseline_paths.raw_path, index=False)
            run_pipeline(baseline_paths, rule_config=RuleConfig())
            baseline_log_text = baseline_paths.log_path.read_text(encoding="utf-8")
            baseline_log = json.loads(baseline_log_text)
            rule_impact_baseline = aggregate_rule_impact(baseline_log)

        diff_df = build_change_diff(raw_df=raw_df, clean_df=clean_df)

        if preview_only:
            return {
                "dataset_name": dataset_name,
                "stats": stats,
                "clean_df": clean_df,
                "report_text": report_text,
                "log_text": log_text,
                "transformation_log": transformation_log,
                "rule_impact_current": rule_impact_current,
                "rule_impact_baseline": rule_impact_baseline,
                "diff_df": diff_df,
                "file_bytes": b"",
                "mime_type": "",
                "clean_filename": "",
            }

        file_bytes, mime_type, clean_filename = to_output_bytes(clean_df, output_suffix)
        return {
            "dataset_name": dataset_name,
            "stats": stats,
            "clean_df": clean_df,
            "report_text": report_text,
            "log_text": log_text,
            "transformation_log": transformation_log,
            "rule_impact_current": rule_impact_current,
            "rule_impact_baseline": rule_impact_baseline,
            "diff_df": diff_df,
            "file_bytes": file_bytes,
            "mime_type": mime_type,
            "clean_filename": clean_filename,
        }


def main() -> None:
    st.set_page_config(page_title="CleanFlow Data Agent", page_icon="🧼", layout="wide")
    apply_custom_styles()
    render_hero()

    run_tab, dictionary_tab = st.tabs(["🚀 Run Cleaner", "📚 Data Dictionary"])
    with dictionary_tab:
        render_data_dictionary()

    with run_tab:
        st.markdown(
            "<div class='cf-section-note'>Tip: start with preview mode to inspect affected rows and rule impact before exporting files.</div>",
            unsafe_allow_html=True,
        )

        with st.sidebar:
            st.header("🛠️ Run Options")
            preview_only = st.checkbox("Rule preview mode (no file exports)", value=False)
            validation_only = st.checkbox("Validation-only mode (no data modification)", value=False)
            optimize_large = st.checkbox("Optimize for large files", value=False)
            process_all_sheets = st.checkbox("For Excel: process all sheets", value=True)
            mask_pii_enabled = st.checkbox("Detect and mask PII in outputs", value=False)
            show_rule_counters = st.checkbox("Show per-rule rows affected counters", value=True)
            compare_with_baseline = st.checkbox("Compare counters with baseline default rules", value=True)
            st.header("🤖 AI Planner")
            enable_ai_planner = st.checkbox("Enable model-driven recommendations", value=False)
            auto_apply_ai = st.checkbox("Auto-apply AI recommendations", value=False)
            provider_label = st.selectbox(
                "Provider preset",
                options=[
                    "OpenAI",
                    "Azure OpenAI / Foundry-compatible",
                    "GitHub Models (OpenAI-compatible)",
                ],
                index=0,
                help="Select endpoint + auth preset for AI planner calls.",
            )
            confidence_threshold = st.slider(
                "Auto-apply confidence threshold",
                min_value=0.0,
                max_value=1.0,
                value=0.7,
                step=0.05,
                help="Auto-apply only when planner confidence is at or above this value.",
            )
            model_override = st.text_input(
                "Model override (optional)",
                value="",
                help="If empty, uses provider-specific environment defaults.",
            )
            base_url_override = st.text_input(
                "Base URL override (optional)",
                value="",
                help="Optional custom endpoint URL for compatible providers.",
            )
            api_key_override = st.text_input(
                "API key override (optional)",
                value="",
                type="password",
                help="Optional key override for this run only.",
            )

        if auto_apply_ai and not enable_ai_planner:
            st.warning("Enable AI planner first to auto-apply recommendations.")

        provider_preset = {
            "OpenAI": "openai",
            "Azure OpenAI / Foundry-compatible": "azure",
            "GitHub Models (OpenAI-compatible)": "github",
        }[provider_label]

        if validation_only and preview_only:
            st.warning("Validation-only mode is enabled, so preview mode flag is ignored.")

        rule_config = build_rule_config_from_ui(optimize_large)

        uploaded_files = st.file_uploader(
            "📤 Upload one or more files",
            type=["csv", "xlsx"],
            accept_multiple_files=True,
            help="Required fields map to: order_id, customer_name, email, phone, country, order_date, order_amount, quantity, is_returning_customer, notes",
        )

        if not uploaded_files:
            return

        batch_mode = len(uploaded_files) > 1
        all_results: list[dict[str, Any]] = []
        skipped: list[str] = []

        for file_idx, uploaded_file in enumerate(uploaded_files):
            try:
                datasets = read_uploaded_dataset(uploaded_file, optimize_large, process_all_sheets)
            except Exception as exc:  # noqa: BLE001
                skipped.append(f"{uploaded_file.name}: read error ({exc})")
                continue

            for sheet_name, raw_df in datasets:
                dataset_name = f"{uploaded_file.name}::{sheet_name}"
                mapped_df, rename_map = auto_map_columns(raw_df)

                effective_rule_config = rule_config
                ai_hint_cols: list[str] = []
                ai_plan: dict[str, Any] | None = None
                ai_trace: dict[str, Any] | None = None
                ai_auto_applied = False

                if enable_ai_planner:
                    with st.spinner(f"AI planner analyzing {dataset_name}..."):
                        ai_plan, ai_error, ai_trace = recommend_workflow(
                            df=mapped_df,
                            required_columns=REQUIRED_COLUMNS,
                            base_rule_config=rule_config,
                            provider=provider_preset,
                            model_override=model_override or None,
                            base_url_override=base_url_override or None,
                            api_key_override=api_key_override or None,
                        )

                    if ai_error:
                        if not batch_mode:
                            st.warning(f"AI planner skipped: {ai_error}")
                    elif ai_plan is not None:
                        confidence = ai_plan.get("confidence")
                        can_auto_apply = isinstance(confidence, float) and confidence >= confidence_threshold

                        if auto_apply_ai and can_auto_apply:
                            mapped_df = apply_recommended_mapping(
                                mapped_df,
                                ai_plan.get("column_mapping", {}),
                            )
                            effective_rule_config = merge_rule_overrides(
                                rule_config,
                                ai_plan.get("rule_overrides", {}),
                            )
                            ai_auto_applied = True
                            if mask_pii_enabled:
                                pii_hint_cols = [
                                    c for c in ai_plan.get("pii_columns", []) if c in mapped_df.columns
                                ]
                                ai_hint_cols = pii_hint_cols
                                if pii_hint_cols and not batch_mode:
                                    st.info(
                                        "AI planner suggested PII columns: "
                                        + ", ".join(pii_hint_cols)
                                    )
                        elif auto_apply_ai and not batch_mode:
                            shown_conf = "unknown" if confidence is None else f"{confidence:.2f}"
                            st.info(
                                "AI recommendations not auto-applied: confidence "
                                f"{shown_conf} is below threshold {confidence_threshold:.2f}."
                            )

                        if ai_trace is not None:
                            ai_trace["decision"] = {
                                "auto_apply_requested": auto_apply_ai,
                                "auto_apply_applied": ai_auto_applied,
                                "confidence": confidence,
                                "confidence_threshold": confidence_threshold,
                            }

                        if not batch_mode:
                            with st.expander("🤖 AI Planner Recommendations", expanded=False):
                                st.json(ai_plan)
                            if ai_trace is not None:
                                with st.expander("🧾 AI Planner Trace (Audit)", expanded=False):
                                    st.json(ai_trace)

                if rename_map and not batch_mode:
                    st.info(
                        "Auto-mapped columns: "
                        + ", ".join([f"{src} -> {dst}" for src, dst in rename_map.items()])
                    )

                if not batch_mode and file_idx == 0:
                    mapped_df, manual_map, missing_cols = apply_manual_mapping_ui(mapped_df)
                    if manual_map:
                        st.info(
                            "Manual mappings applied: "
                            + ", ".join([f"{src} -> {dst}" for src, dst in manual_map.items()])
                        )
                else:
                    missing_cols = [col for col in REQUIRED_COLUMNS if col not in mapped_df.columns]

                if missing_cols:
                    skipped.append(f"{dataset_name}: missing columns ({', '.join(missing_cols)})")
                    continue

                pii_cols = detect_pii_columns(mapped_df) if mask_pii_enabled else []
                if mask_pii_enabled and ai_hint_cols:
                    pii_cols = sorted(set(pii_cols + ai_hint_cols))
                output_suffix = ".csv" if Path(uploaded_file.name).suffix.lower() == ".csv" else ".xlsx"

                try:
                    result = process_single_dataset(
                        dataset_name=dataset_name,
                        raw_df=mapped_df,
                        output_suffix=output_suffix,
                        rule_config=effective_rule_config,
                        preview_only=preview_only,
                        validation_only=validation_only,
                        compare_rule_impact=(show_rule_counters and compare_with_baseline),
                        mask_pii_enabled=mask_pii_enabled,
                        mask_columns=pii_cols,
                    )
                    result["pii_cols"] = pii_cols
                    result["rule_config"] = asdict(effective_rule_config)
                    result["ai_plan"] = ai_plan
                    result["planner_trace"] = ai_trace
                    result["ai_auto_applied"] = ai_auto_applied
                    result["ai_confidence"] = ai_plan.get("confidence") if ai_plan else None
                    result["ai_confidence_threshold"] = confidence_threshold if enable_ai_planner else None
                    all_results.append(result)
                except Exception as exc:  # noqa: BLE001
                    skipped.append(f"{dataset_name}: cleaning failed ({exc})")

        if skipped:
            st.warning("⚠️ Skipped datasets:\n- " + "\n- ".join(skipped))

        if not all_results:
            st.error("❌ No datasets were successfully processed.")
            return

        st.success(f"✅ Processed {len(all_results)} dataset(s)")

        summary_rows = []
        for result in all_results:
            stats = result["stats"]
            summary_rows.append(
                {
                    "dataset": result["dataset_name"],
                    **stats,
                    "rule_config": json.dumps(result.get("rule_config", {})),
                    "pii_masked_columns": ", ".join(result.get("pii_cols", [])),
                    "ai_auto_applied": result.get("ai_auto_applied", False),
                    "ai_confidence": result.get("ai_confidence"),
                    "ai_confidence_threshold": result.get("ai_confidence_threshold"),
                }
            )
        st.subheader("📊 Batch Summary")
        st.dataframe(pd.DataFrame(summary_rows), use_container_width=True)

        ai_decision_rows: list[dict[str, Any]] = []
        for result in all_results:
            trace = result.get("planner_trace") or {}
            decision = trace.get("decision") if isinstance(trace, dict) else None
            provider = trace.get("provider") if isinstance(trace, dict) else None
            model = trace.get("model") if isinstance(trace, dict) else None
            confidence = result.get("ai_confidence")
            threshold = result.get("ai_confidence_threshold")
            auto_applied = bool(result.get("ai_auto_applied", False))

            if decision is not None and isinstance(decision, dict):
                confidence = decision.get("confidence", confidence)
                threshold = decision.get("confidence_threshold", threshold)
                auto_applied = bool(decision.get("auto_apply_applied", auto_applied))

            skipped_reason = ""
            if provider is None:
                skipped_reason = "ai_planner_disabled_or_not_run"
            elif auto_applied:
                skipped_reason = "applied"
            elif confidence is None:
                skipped_reason = "confidence_missing"
            elif threshold is None:
                skipped_reason = "threshold_missing"
            elif isinstance(confidence, (int, float)) and isinstance(threshold, (int, float)):
                if float(confidence) < float(threshold):
                    skipped_reason = "below_confidence_threshold"
                else:
                    skipped_reason = "auto_apply_not_requested"
            else:
                skipped_reason = "not_applied"

            ai_decision_rows.append(
                {
                    "dataset": result["dataset_name"],
                    "provider": provider or "",
                    "model": model or "",
                    "confidence": confidence,
                    "applied": auto_applied,
                    "reason": skipped_reason,
                }
            )

        ai_decision_df = pd.DataFrame(ai_decision_rows)

        if show_rule_counters and not validation_only:
            st.subheader("📈 Per-Rule Rows Affected")
            for result in all_results:
                with st.expander(f"Rule impact: {result['dataset_name']}", expanded=False):
                    baseline = result.get("rule_impact_baseline") if compare_with_baseline else None
                    impact_df = build_rule_impact_dataframe(
                        current_impact=result.get("rule_impact_current", {}),
                        baseline_impact=baseline,
                    )
                    render_rule_impact_table(impact_df, has_baseline=baseline is not None)

        if validation_only:
            st.subheader("🔎 Validation Details")
            for result in all_results:
                with st.expander(f"Validation: {result['dataset_name']}", expanded=False):
                    st.json(result["stats"])
                    st.json(result.get("validation_details", {}))

            st.download_button(
                label="⬇️ Download Validation Summary (JSON)",
                data=json.dumps(summary_rows, indent=2).encode("utf-8"),
                file_name="cleanflow_validation_summary.json",
                mime="application/json",
            )
            return

        if preview_only:
            st.subheader("🧪 Preview Details")
            for result in all_results:
                with st.expander(f"Preview: {result['dataset_name']}", expanded=False):
                    st.json(result["stats"])
                    st.dataframe(result["clean_df"].head(20), use_container_width=True)
                    steps_df = pd.DataFrame(result["transformation_log"])
                    if not steps_df.empty:
                        st.dataframe(
                            steps_df[["step", "rows_affected", "timestamp"]],
                            use_container_width=True,
                        )
                    if show_rule_counters:
                        baseline = result.get("rule_impact_baseline") if compare_with_baseline else None
                        impact_df = build_rule_impact_dataframe(
                            current_impact=result.get("rule_impact_current", {}),
                            baseline_impact=baseline,
                        )
                        render_rule_impact_table(impact_df, has_baseline=baseline is not None)
            return

        if len(all_results) == 1:
            result = all_results[0]
            st.subheader("✨ Cleaned Preview")
            st.dataframe(result["clean_df"].head(20), use_container_width=True)

            st.download_button(
                label="⬇️ Download Cleaned File",
                data=result["file_bytes"],
                file_name=result["clean_filename"],
                mime=result["mime_type"],
            )
            st.download_button(
                label="⬇️ Download Transformation Log (JSON)",
                data=result["log_text"].encode("utf-8"),
                file_name="transformation_log.json",
                mime="application/json",
            )
            st.download_button(
                label="⬇️ Download Data Quality Report (Markdown)",
                data=result["report_text"].encode("utf-8"),
                file_name="data_quality_report.md",
                mime="text/markdown",
            )
            st.download_button(
                label="⬇️ Download Change Diff (CSV)",
                data=result["diff_df"].to_csv(index=False).encode("utf-8"),
                file_name="change_diff_report.csv",
                mime="text/csv",
            )
            if result.get("planner_trace"):
                st.download_button(
                    label="⬇️ Download Planner Trace (JSON)",
                    data=json.dumps(result["planner_trace"], indent=2).encode("utf-8"),
                    file_name="planner_trace.json",
                    mime="application/json",
                )
            if show_rule_counters:
                baseline = result.get("rule_impact_baseline") if compare_with_baseline else None
                impact_df = build_rule_impact_dataframe(
                    current_impact=result.get("rule_impact_current", {}),
                    baseline_impact=baseline,
                )
                st.download_button(
                    label="⬇️ Download Rule Impact Counters (CSV)",
                    data=impact_df.to_csv(index=False).encode("utf-8"),
                    file_name="rule_impact_counters.csv",
                    mime="text/csv",
                )
            return

        zip_buffer = BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("summary.json", json.dumps(summary_rows, indent=2))
            zf.writestr("ai_decision_summary.csv", ai_decision_df.to_csv(index=False))
            for result in all_results:
                safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", result["dataset_name"])
                base = f"outputs/{safe_name}"
                zf.writestr(f"{base}/cleaned{Path(result['clean_filename']).suffix}", result["file_bytes"])
                zf.writestr(f"{base}/transformation_log.json", result["log_text"])
                zf.writestr(f"{base}/data_quality_report.md", result["report_text"])
                zf.writestr(f"{base}/change_diff_report.csv", result["diff_df"].to_csv(index=False))
                if result.get("planner_trace"):
                    zf.writestr(
                        f"{base}/planner_trace.json",
                        json.dumps(result["planner_trace"], indent=2),
                    )
                if show_rule_counters:
                    baseline = result.get("rule_impact_baseline") if compare_with_baseline else None
                    impact_df = build_rule_impact_dataframe(
                        current_impact=result.get("rule_impact_current", {}),
                        baseline_impact=baseline,
                    )
                    zf.writestr(f"{base}/rule_impact_counters.csv", impact_df.to_csv(index=False))

        zip_buffer.seek(0)
        st.download_button(
            label="⬇️ Download Batch Output ZIP",
            data=zip_buffer.getvalue(),
            file_name="cleanflow_batch_outputs.zip",
            mime="application/zip",
        )


if __name__ == "__main__":
    main()
