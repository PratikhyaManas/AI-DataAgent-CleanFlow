from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ColumnProfile:
    missing_count: int
    missing_pct: float
    n_unique: int


@dataclass(frozen=True)
class DatasetProfile:
    n_rows: int
    n_cols: int
    memory_kb: float
    columns: dict[str, ColumnProfile]


@dataclass(frozen=True)
class PipelineMetrics:
    raw_rows: int
    clean_rows: int
    exact_duplicates_removed: int
    near_duplicates_removed: int
    outliers_flagged: int
    invalid_emails_flagged: int
    invalid_quantity_flagged: int


@dataclass(frozen=True)
class TransformationStep:
    step: str
    rationale: str
    before: Any
    after: Any
    rows_affected: int
    timestamp: str


@dataclass(frozen=True)
class RuleConfig:
    remove_exact_duplicates: bool = True
    remove_near_duplicates: bool = True
    standardize_customer_name: bool = True
    standardize_email_and_validate: bool = True
    normalize_country: bool = True
    normalize_phone_missing: bool = True
    parse_order_date: bool = True
    parse_order_amount: bool = True
    detect_order_amount_outliers: bool = True
    flag_invalid_quantity: bool = True
    normalize_returning_customer: bool = True
    clean_notes_text: bool = True
