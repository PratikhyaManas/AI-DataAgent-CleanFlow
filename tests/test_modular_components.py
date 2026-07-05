from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import pandas as pd  # type: ignore[import-untyped]

from src.cleanflow.models import ColumnProfile, DatasetProfile, PipelineMetrics, TransformationStep  # noqa: E402
from src.cleanflow.reporting import build_quality_report_lines  # noqa: E402
from src.cleanflow.validators import iqr_bounds  # noqa: E402


def test_iqr_bounds_returns_expected_shape() -> None:
    series = pd.Series([10.0, 12.0, 14.0, 16.0, 18.0])
    q1, q3, iqr, lower, upper = iqr_bounds(series)
    assert q1 <= q3
    assert iqr >= 0
    assert lower <= upper


def test_report_builder_includes_summary_sections() -> None:
    profile = DatasetProfile(
        n_rows=10,
        n_cols=3,
        memory_kb=1.2,
        columns={
            "country": ColumnProfile(missing_count=2, missing_pct=20.0, n_unique=3)
        },
    )
    metrics = PipelineMetrics(
        raw_rows=10,
        clean_rows=9,
        exact_duplicates_removed=1,
        near_duplicates_removed=0,
        outliers_flagged=1,
        invalid_emails_flagged=0,
        invalid_quantity_flagged=0,
    )

    lines = build_quality_report_lines(
        raw_shape=(10, 3),
        final_shape=(9, 5),
        profile=profile,
        transformation_log=[
            TransformationStep(
                step="Sample step",
                rationale="Why",
                before="before",
                after="after",
                rows_affected=1,
                timestamp="2026-01-01T00:00:00",
            )
        ],
        completeness=95.0,
        metrics=metrics,
        n_flagged_total=1,
    )
    report = "\n".join(lines)
    assert "# Data Quality Report - customer_orders" in report
    assert "## Dataset Summary" in report
    assert "## Applied Cleaning Steps" in report
