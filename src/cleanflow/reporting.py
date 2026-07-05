from __future__ import annotations

from dataclasses import asdict
import json
from datetime import datetime
from pathlib import Path

from .models import DatasetProfile, PipelineMetrics, TransformationStep


def write_transformation_log(path: Path, transformation_log: list[TransformationStep]) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump([asdict(step) for step in transformation_log], f, indent=2, default=str)


def build_quality_report_lines(
    raw_shape: tuple[int, int],
    final_shape: tuple[int, int],
    profile: DatasetProfile,
    transformation_log: list[TransformationStep],
    completeness: float,
    metrics: PipelineMetrics,
    n_flagged_total: int,
) -> list[str]:
    report_lines = [
        "# Data Quality Report - customer_orders",
        "",
        f"_Generated: {datetime.now().isoformat(timespec='seconds')}_",
        "",
        "## Dataset Summary",
        "",
        f"- Raw shape: {raw_shape[0]} rows x {raw_shape[1]} columns",
        f"- Cleaned shape: {final_shape[0]} rows x {final_shape[1]} columns",
        f"- Rows removed (exact + near duplicates): {metrics.exact_duplicates_removed + metrics.near_duplicates_removed}",
        f"- Exact duplicates removed: {metrics.exact_duplicates_removed}",
        f"- Near-duplicates removed: {metrics.near_duplicates_removed}",
        "",
        "## Data Quality Assessment",
        "",
        f"- Completeness (post-clean): {completeness}%",
        f"- Uniqueness: {final_shape[0]} unique order_id values",
        f"- Validity flags remaining for manual review: {n_flagged_total}",
        "",
        "## Issues Detected (raw data)",
        "",
    ]
    for col, stats in profile.columns.items():
        if stats.missing_count > 0:
            report_lines.append(
                f"- {col}: {stats.missing_count} missing ({stats.missing_pct}%)"
            )
    report_lines += [
        f"- Exact duplicate rows: {metrics.exact_duplicates_removed}",
        f"- Near-duplicate rows: {metrics.near_duplicates_removed}",
        f"- order_amount outliers: {metrics.outliers_flagged}",
        f"- Invalid quantity rows: {metrics.invalid_quantity_flagged}",
        f"- Structurally invalid emails: {metrics.invalid_emails_flagged}",
        "",
        "## Applied Cleaning Steps",
        "",
    ]
    for idx, step in enumerate(transformation_log, start=1):
        report_lines.append(f"{idx}. {step.step}")
        report_lines.append(f"   - Rationale: {step.rationale}")
        report_lines.append(f"   - Before: {step.before}")
        report_lines.append(f"   - After: {step.after}")
        report_lines.append(f"   - Rows affected: {step.rows_affected}")
        report_lines.append("")
    return report_lines


def write_quality_report(path: Path, lines: list[str]) -> None:
    with path.open("w", encoding="utf-8") as f:
        f.write("\n".join(lines))
