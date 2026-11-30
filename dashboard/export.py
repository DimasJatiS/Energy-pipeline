"""CSV downloads that are safe to open in Excel / Google Sheets."""

from __future__ import annotations

import pandas as pd

# A cell starting with one of these is run as a formula by spreadsheet apps (CSV injection).
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def to_safe_csv(df: pd.DataFrame) -> str:
    safe = df.copy()
    for col in safe.columns:
        if not pd.api.types.is_numeric_dtype(safe[col]) and not pd.api.types.is_bool_dtype(safe[col]):
            safe[col] = safe[col].map(lambda v: "'" + v if isinstance(v, str) and v.startswith(FORMULA_PREFIXES) else v)
    return safe.to_csv(index=False)
