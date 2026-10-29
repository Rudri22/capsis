"""Read raw Excel sheets with the right header row and stable column names."""

import glob
import os
import re
import warnings

import openpyxl
import pandas as pd

from .normalize import clean_text

warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")


def find(folder: str, pattern: str) -> str:
    matches = sorted(glob.glob(os.path.join(folder, pattern)))
    if not matches:
        raise FileNotFoundError(f"No file matching {pattern!r} in {folder!r}")
    return matches[0]


def sheet_names(path: str) -> list[str]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    names = list(wb.sheetnames)
    wb.close()
    return names


def read_sheet(path: str, sheet: str, header_row: int | None = None) -> pd.DataFrame:
    """Read a sheet as text. The header is the row containing 'ID number' (forms), else the
    first row with 4+ filled cells, unless `header_row` is given. Duplicate or blank column
    names become unique ('Points - CRN', 'Points - CRN#2', '<col7>')."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    rows = list(wb[sheet].iter_rows(values_only=True))
    wb.close()
    if header_row is None:
        header_row = next(
            (i for i, r in enumerate(rows) if any(clean_text(c) == "ID number" for c in r)), None
        )
    if header_row is None:
        header_row = next(
            (i for i, r in enumerate(rows) if sum(clean_text(c) is not None for c in r) >= 4), 0
        )
    names, seen = [], {}
    for j, c in enumerate(rows[header_row] if rows else []):
        name = clean_text(c) or f"<col{j + 1}>"
        seen[name] = seen.get(name, 0) + 1
        names.append(name if seen[name] == 1 else f"{name}#{seen[name]}")
    body = [list(r) + [None] * (len(names) - len(r)) for r in rows[header_row + 1 :]]
    df = pd.DataFrame([r[: len(names)] for r in body], columns=names, dtype=object)
    df["_row"] = range(header_row + 2, header_row + 2 + len(df))  # Excel row number
    keep = df.drop(columns="_row").apply(lambda r: any(clean_text(v) for v in r), axis=1)
    return df[keep].reset_index(drop=True)


def col(df: pd.DataFrame, *candidates: str) -> str | None:
    """First existing column among candidates (exact, then case/space-insensitive prefix)."""
    for c in candidates:
        if c in df.columns:
            return c
    norm = {re.sub(r"\s+", " ", str(c)).strip().lower(): c for c in df.columns}
    for c in candidates:
        for k, orig in norm.items():
            if k.startswith(c.lower()):
                return orig
    return None
