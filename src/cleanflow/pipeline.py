from __future__ import annotations

from dataclasses import asdict
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]

from .config import PipelinePaths
from .models import PipelineMetrics, RuleConfig, TransformationStep
from .reporting import build_quality_report_lines, write_quality_report, write_transformation_log
from .transforms import clean_notes, normalize_bool, normalize_country, parse_amount, parse_date
from .validators import (
    exact_duplicate_mask,
    invalid_email_mask,
    iqr_bounds,
    near_duplicate_mask,
    profile_dataset,
)


def log_step(
    transformation_log: list[TransformationStep],
    step: str,
    rationale: str,
    before_stat: Any,
    after_stat: Any,
    rows_affected: int,
) -> None:
    from datetime import datetime

    transformation_log.append(
        TransformationStep(
            step=step,
            rationale=rationale,
            before=before_stat,
            after=after_stat,
            rows_affected=rows_affected,
            timestamp=datetime.now().isoformat(timespec="seconds"),
        )
    )


def run_pipeline(paths: PipelinePaths, rule_config: RuleConfig | None = None) -> dict[str, int]:
    rules = rule_config or RuleConfig()
    paths.clean_path.parent.mkdir(parents=True, exist_ok=True)
    paths.log_path.parent.mkdir(parents=True, exist_ok=True)
    paths.report_path.parent.mkdir(parents=True, exist_ok=True)

    transformation_log: list[TransformationStep] = []

    df = pd.read_csv(paths.raw_path, dtype=str)
    raw_shape = df.shape

    profile = profile_dataset(df)

    n_exact_dupes = 0
    if rules.remove_exact_duplicates:
        exact_dupe_mask = exact_duplicate_mask(df)
        n_exact_dupes = int(exact_dupe_mask.sum())
        before = len(df)
        df = df.loc[~exact_dupe_mask].copy()
        log_step(
            transformation_log,
            step="Remove exact duplicate rows",
            rationale=(
                "Rows identical on every field except order_id are likely double-submitted "
                "records. Kept the first occurrence."
            ),
            before_stat=f"{before} rows",
            after_stat=f"{len(df)} rows",
            rows_affected=n_exact_dupes,
        )

    n_near_dupes = 0
    if rules.remove_near_duplicates:
        df["_email_key"] = df["email"].str.strip().str.lower()
        df["_name_key"] = df["customer_name"].str.strip().str.lower()
        near_dupe_mask = near_duplicate_mask(df)
        n_near_dupes = int(near_dupe_mask.sum())
        before = len(df)
        df = df.loc[~near_dupe_mask].copy()
        log_step(
            transformation_log,
            step="Remove near-duplicate rows (case/whitespace-insensitive email+name match)",
            rationale=(
                "Rows with only email casing/whitespace differences are treated as near-duplicates."
            ),
            before_stat=f"{before} rows",
            after_stat=f"{len(df)} rows",
            rows_affected=n_near_dupes,
        )
        df.drop(columns=["_email_key", "_name_key"], inplace=True)

    if rules.standardize_customer_name:
        before_sample = df["customer_name"].head(3).tolist()
        df["customer_name"] = (
            df["customer_name"].astype(str).str.strip().str.replace(r"\s+", " ", regex=True).str.title()
        )
        log_step(
            transformation_log,
            step="Standardize customer_name",
            rationale="Trim/collapse whitespace and normalize casing for consistent identity matching.",
            before_stat=before_sample,
            after_stat=df["customer_name"].head(3).tolist(),
            rows_affected=len(df),
        )

    n_invalid_email = 0
    if rules.standardize_email_and_validate:
        df["email"] = df["email"].astype(str).str.strip().str.lower()
        bad_email_mask = invalid_email_mask(df["email"])
        n_invalid_email = int(bad_email_mask.sum())
        df["email_valid"] = ~bad_email_mask
        log_step(
            transformation_log,
            step="Standardize email and flag invalid values",
            rationale="Email is treated as a natural key; malformed values are flagged for review.",
            before_stat="mixed-case/mixed-validity",
            after_stat=f"{n_invalid_email} invalid flagged",
            rows_affected=len(df),
        )
    else:
        df["email_valid"] = True

    country_map = {
        "germany": "Germany",
        "de": "Germany",
        "deutschland": "Germany",
        "france": "France",
        "fr": "France",
        "fr.": "France",
        "united states": "United States",
        "usa": "United States",
        "u.s.a.": "United States",
        "us": "United States",
    }
    if rules.normalize_country:
        before_missing = int(df["country"].isna().sum())
        before_unique = df["country"].dropna().nunique()
        df["country"] = df["country"].apply(lambda v: normalize_country(v, country_map))
        log_step(
            transformation_log,
            step="Normalize country names",
            rationale="Canonicalize known variants (DE/GERMANY/Deutschland, etc.).",
            before_stat=f"{before_unique} distinct raw values",
            after_stat=f"{df['country'].dropna().nunique()} distinct canonical values",
            rows_affected=len(df) - before_missing,
        )

    n_missing_country = int(df["country"].isna().sum())
    log_step(
        transformation_log,
        step="Leave missing country values unchanged",
        rationale="No safe imputation source exists in this dataset.",
        before_stat=f"{n_missing_country} missing",
        after_stat=f"{n_missing_country} missing",
        rows_affected=0,
    )

    if rules.normalize_phone_missing:
        n_missing_phone = int(df["phone"].isna().sum() + (df["phone"] == "N/A").sum())
        df["phone"] = df["phone"].replace("N/A", np.nan)
        log_step(
            transformation_log,
            step="Normalize phone missing marker",
            rationale="Standardize 'N/A' to NaN for consistent null handling.",
            before_stat=f"{n_missing_phone} missing/N-A",
            after_stat=f"{int(df['phone'].isna().sum())} missing",
            rows_affected=n_missing_phone,
        )

    if rules.parse_order_date:
        before_missing_dates = int(df["order_date"].isna().sum())
        df["order_date"] = df["order_date"].apply(parse_date)
        after_missing_dates = int(df["order_date"].isna().sum())
        log_step(
            transformation_log,
            step="Parse order_date into datetime",
            rationale="Support 5 known date formats; unparseable values become NaT.",
            before_stat=f"{before_missing_dates} missing (string)",
            after_stat=f"{after_missing_dates} missing (datetime)",
            rows_affected=abs(after_missing_dates - before_missing_dates),
        )

    if rules.parse_order_amount:
        before_dtype = str(df["order_amount"].dtype)
        n_amount_missing_before = int(
            df["order_amount"].isna().sum()
            + (df["order_amount"].astype(str).str.upper() == "N/A").sum()
        )
        df["order_amount"] = df["order_amount"].apply(parse_amount)
        log_step(
            transformation_log,
            step="Convert order_amount to numeric",
            rationale="Normalize commas and N/A sentinel into float/NaN.",
            before_stat=f"dtype={before_dtype}, {n_amount_missing_before} missing/N-A",
            after_stat=f"dtype=float64, {int(df['order_amount'].isna().sum())} missing",
            rows_affected=len(df),
        )

    n_outliers = 0
    if rules.detect_order_amount_outliers:
        q1, q3, iqr, lower_bound, upper_bound = iqr_bounds(df["order_amount"])
        df["order_amount_outlier"] = (df["order_amount"] < lower_bound) | (df["order_amount"] > upper_bound)
        n_outliers = int(df["order_amount_outlier"].sum())
        log_step(
            transformation_log,
            step="Flag order_amount outliers via IQR",
            rationale=(
                f"Bounds [{lower_bound:.2f}, {upper_bound:.2f}] from Q1={q1:.2f}, Q3={q3:.2f}."
            ),
            before_stat="not flagged",
            after_stat=f"{n_outliers} flagged",
            rows_affected=n_outliers,
        )
    else:
        df["order_amount_outlier"] = False

    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    n_invalid_qty = 0
    if rules.flag_invalid_quantity:
        n_invalid_qty = int((df["quantity"] < 0).sum())
        df["quantity_invalid"] = df["quantity"] < 0
        log_step(
            transformation_log,
            step="Flag invalid quantity values",
            rationale="Negative quantity values are invalid and need manual review.",
            before_stat="not flagged",
            after_stat=f"{n_invalid_qty} flagged",
            rows_affected=n_invalid_qty,
        )
    else:
        df["quantity_invalid"] = False

    true_vals = {"yes", "y", "1", "true"}
    false_vals = {"no", "n", "0", "false"}
    if rules.normalize_returning_customer:
        before_unique_bool = df["is_returning_customer"].dropna().nunique()
        df["is_returning_customer"] = df["is_returning_customer"].apply(
            lambda v: normalize_bool(v, true_vals, false_vals)
        )
        log_step(
            transformation_log,
            step="Normalize is_returning_customer to bool",
            rationale="Map string variants into True/False/NaN.",
            before_stat=f"{before_unique_bool} distinct raw values",
            after_stat="boolean",
            rows_affected=len(df),
        )

    if rules.clean_notes_text:
        before_sample_notes = df["notes"].head(5).tolist()
        df["notes"] = df["notes"].apply(clean_notes)
        log_step(
            transformation_log,
            step="Clean notes free text",
            rationale="Remove HTML, normalize whitespace, and treat empty/N-A as null.",
            before_stat=before_sample_notes,
            after_stat=df["notes"].head(5).tolist(),
            rows_affected=len(df),
        )

    df["order_id"] = df["order_id"].astype(str)
    df["quantity"] = df["quantity"].astype("Int64")

    df.to_csv(paths.clean_path, index=False)
    write_transformation_log(paths.log_path, transformation_log)

    final_shape = df.shape
    completeness = round(100 * (1 - df.isna().sum().sum() / (df.shape[0] * df.shape[1])), 1)
    n_flagged_total = int(
        df["order_amount_outlier"].sum() + df["quantity_invalid"].sum() + (~df["email_valid"]).sum()
    )

    metrics = PipelineMetrics(
        raw_rows=raw_shape[0],
        clean_rows=final_shape[0],
        exact_duplicates_removed=n_exact_dupes,
        near_duplicates_removed=n_near_dupes,
        outliers_flagged=n_outliers,
        invalid_emails_flagged=n_invalid_email,
        invalid_quantity_flagged=n_invalid_qty,
    )

    report_lines = build_quality_report_lines(
        raw_shape=raw_shape,
        final_shape=final_shape,
        profile=profile,
        transformation_log=transformation_log,
        completeness=completeness,
        metrics=metrics,
        n_flagged_total=n_flagged_total,
    )
    write_quality_report(paths.report_path, report_lines)

    return asdict(metrics)
