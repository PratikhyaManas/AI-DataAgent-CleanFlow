from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PipelinePaths:
    raw_path: Path
    clean_path: Path
    log_path: Path
    report_path: Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def default_paths(repo_root: Path | None = None) -> PipelinePaths:
    root = repo_root or REPO_ROOT
    return PipelinePaths(
        raw_path=root / "data" / "raw" / "customer_orders_raw.csv",
        clean_path=root / "data" / "processed" / "customer_orders_clean.csv",
        log_path=root / "reports" / "transformation_log.json",
        report_path=root / "reports" / "data_quality_report.md",
    )
