from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd  # type: ignore[import-untyped]


def normalize_country(val: Any, country_map: dict[str, str]) -> Any:
    if pd.isna(val):
        return np.nan
    key = str(val).strip().lower()
    return country_map.get(key, str(val).strip())


def parse_date(val: Any) -> pd.Timestamp | pd.NaT:
    if pd.isna(val):
        return pd.NaT
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m-%d-%Y", "%d.%m.%Y", "%Y/%m/%d"):
        try:
            return pd.to_datetime(val, format=fmt)
        except (ValueError, TypeError):
            continue
    return pd.NaT


def parse_amount(val: Any) -> float | None:
    if pd.isna(val) or str(val).strip().upper() == "N/A":
        return np.nan
    s = str(val).replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return np.nan


def normalize_bool(val: Any, true_vals: set[str], false_vals: set[str]) -> Any:
    if pd.isna(val):
        return np.nan
    key = str(val).strip().lower()
    if key in true_vals:
        return True
    if key in false_vals:
        return False
    return np.nan


def clean_notes(val: Any) -> Any:
    if pd.isna(val):
        return np.nan
    s = str(val).strip()
    if s == "" or s.upper() == "N/A":
        return np.nan
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s
