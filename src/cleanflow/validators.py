from __future__ import annotations

import pandas as pd  # type: ignore[import-untyped]

from .models import ColumnProfile, DatasetProfile


def profile_dataset(df: pd.DataFrame) -> DatasetProfile:
    columns: dict[str, ColumnProfile] = {}
    for col in df.columns:
        columns[col] = ColumnProfile(
            missing_count=int(df[col].isna().sum()),
            missing_pct=round(df[col].isna().mean() * 100, 2),
            n_unique=int(df[col].nunique(dropna=True)),
        )
    return DatasetProfile(
        n_rows=df.shape[0],
        n_cols=df.shape[1],
        memory_kb=round(df.memory_usage(deep=True).sum() / 1024, 1),
        columns=columns,
    )


def exact_duplicate_mask(df: pd.DataFrame) -> pd.Series:
    return df.duplicated(subset=[c for c in df.columns if c != "order_id"], keep="first")


def near_duplicate_mask(df: pd.DataFrame) -> pd.Series:
    return df.duplicated(subset=["_email_key", "_name_key"], keep="first")


def invalid_email_mask(email_series: pd.Series) -> pd.Series:
    return ~email_series.str.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", na=False)


def iqr_bounds(series: pd.Series) -> tuple[float, float, float, float, float]:
    q1, q3 = series.quantile([0.25, 0.75])
    iqr = q3 - q1
    lower_bound, upper_bound = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    return float(q1), float(q3), float(iqr), float(lower_bound), float(upper_bound)
