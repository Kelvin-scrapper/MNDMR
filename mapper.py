"""
MNDMR mapper — Mortgage News Daily Rate Index

Raw sources:
  charts/embed/mtg-rates-mnd-full → chartData JSON (5 series, full history)
  mortgage-rates/mnd table        → 30 Yr. VA (most recent ~22 rows)

Output format: AfricaAI 2-header-row, daily-append model.
  Row 0: timeseries CODEs
  Row 1: timeseries descriptions
  Row 2+: YYYY-MM-DD | 30yr_fixed | 15yr_fixed | 30yr_jumbo | 5/1_arm | 30yr_fha | 30yr_va | 7/6_sofr

Column order matches reference template MNDMR_DATA_20260424.xlsx:
  [0] date
  [1] MNDMR.RATES.30YRFIXED.B
  [2] MNDMR.RATES.15YRFIXED.B
  [3] MNDMR.RATES.30YRJUMBO.B
  [4] MNDMR.RATES.51ARM.B       (discontinued — always None)
  [5] MNDMR.RATES.30YRFHA.B
  [6] MNDMR.RATES.30YRVA.B
  [7] MNDMR.RATES.76SOFRARM.B
"""

import sys

import openpyxl
import pandas as pd

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

COLUMN_HEADERS = {
    "codes": [
        None,
        "MNDMR.RATES.30YRFIXED.B",
        "MNDMR.RATES.15YRFIXED.B",
        "MNDMR.RATES.30YRJUMBO.B",
        "MNDMR.RATES.51ARM.B",
        "MNDMR.RATES.30YRFHA.B",
        "MNDMR.RATES.30YRVA.B",
        "MNDMR.RATES.76SOFRARM.B",
    ],
    "descriptions": [
        None,
        "Historic Mortgage Rates, 30 Yr. Fixed",
        "Historic Mortgage Rates, 15 Yr. Fixed",
        "Historic Mortgage Rates, 30 Yr. Jumbo",
        "Historic Mortgage Rates, 5/1 ARM",
        "Historic Mortgage Rates, 30 Yr. FHA",
        "Historic Mortgage Rates, 30 Yr. VA",
        "Historic Mortgage Rates, 7/6 SOFR ARM",
    ],
}


def _load_existing(existing_path: str) -> list[list]:
    """Load data rows (row 2+) from existing xlsx."""
    wb = openpyxl.load_workbook(existing_path)
    ws = wb.active
    rows = []
    for row in ws.iter_rows(min_row=3, values_only=True):
        if row[0] is not None:
            rows.append(list(row[:8]))
    return rows


def map_to_output(scraped: dict, existing_path: str = None) -> pd.DataFrame:
    """
    Merge scraped records into existing history and return sorted DataFrame
    in AfricaAI 2-header-row format.

    scraped: {"records": [{"date", "fixed30", "fixed15", "jumbo30",
                           "fha30", "va30", "sofr76"}, ...]}
    """
    rows = []

    if existing_path:
        rows = _load_existing(existing_path)
        print(f"[mapper] Loaded {len(rows)} existing rows")

    existing_dates = {str(r[0]) for r in rows}
    new_count = 0

    if scraped and scraped.get("records"):
        for rec in scraped["records"]:
            d = rec["date"]
            if d not in existing_dates:
                rows.append([
                    d,
                    rec.get("fixed30"),
                    rec.get("fixed15"),
                    rec.get("jumbo30"),
                    None,                # 5/1 ARM discontinued
                    rec.get("fha30"),
                    rec.get("va30"),
                    rec.get("sofr76"),
                ])
                existing_dates.add(d)
                new_count += 1

    if new_count:
        rows.sort(key=lambda r: str(r[0]))
        print(f"[mapper] Appended {new_count} new row(s)")
    else:
        print("[mapper] No new rows to append")

    header_codes = COLUMN_HEADERS["codes"]
    header_descs = COLUMN_HEADERS["descriptions"]
    out_rows = [header_codes, header_descs] + rows
    return pd.DataFrame(out_rows)


def build_metadata_rows() -> list[dict]:
    meta = []
    for code, desc in zip(COLUMN_HEADERS["codes"][1:], COLUMN_HEADERS["descriptions"][1:]):
        meta.append({
            "CODE": code,
            "DESCRIPTION": desc,
            "FREQUENCY": "D",
            "UNIT": "Percent",
            "SOURCE": "Mortgage News Daily",
            "SOURCE_URL": "https://www.mortgagenewsdaily.com/mortgage-rates/mnd",
            "NEXT_RELEASE_DATE": "",
        })
    return meta
