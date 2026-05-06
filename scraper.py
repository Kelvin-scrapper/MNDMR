"""
MNDMR scraper — Mortgage News Daily Rate Index
Source: https://www.mortgagenewsdaily.com/mortgage-rates/mnd

Data sources:
  1. charts/embed/mtg-rates-mnd-full — inline chartData JS var with full history:
       MND 30 Yr. Fixed  (from 1980-01-03)
       MND 15 Yr. Fixed  (from 1991-09-05)
       MND 30 Yr. FHA    (from 2009-04-29)
       MND 30 Yr. Jumbo  (from 2009-04-29)
       MND 7/6 SOFR      (from 2009-04-29)

  2. mortgage-rates/mnd main page — Historical Mortgage Rates table:
       30 Yr. VA (not in chartData embed; ~22 most recent rows visible)
       All other series (cross-check for latest values)

Returns:
  {
    "records": [
        {"date": "YYYY-MM-DD", "fixed30": float|None, "fixed15": float|None,
         "jumbo30": float|None, "fha30": float|None, "va30": float|None,
         "sofr76": float|None},
        ...
    ]
  }

Usage:
  from scraper import fetch_rates
  data = fetch_rates()
"""

import json
import os
import re
import sys

import requests
from bs4 import BeautifulSoup

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

EMBED_URL = "https://www.mortgagenewsdaily.com/charts/embed/mtg-rates-mnd-full"
TABLE_URL = "https://www.mortgagenewsdaily.com/mortgage-rates/mnd"
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36"
_HEADERS = {"User-Agent": _UA}


def _parse_chart_data(html: str) -> dict[str, dict[str, float]]:
    """
    Extract chartData JSON from the embed page inline script.
    Returns {series_key: {date_str: value}} for each series.
    """
    soup = BeautifulSoup(html, "html.parser")
    data_json = None
    for script in soup.find_all("script", src=False):
        txt = script.get_text()
        if "chartData" not in txt:
            continue
        marker = "var chartData = "
        start = txt.index(marker) + len(marker)
        depth = 0
        end = start
        for i, ch in enumerate(txt[start:], start):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        data_json = json.loads(txt[start:end])
        break

    if data_json is None:
        raise ValueError("chartData not found in embed page")

    # Map series description → output key
    key_map = {
        "MND 30 Yr. Fixed": "fixed30",
        "MND 15 Yr. Fixed": "fixed15",
        "MND 30 Yr. FHA":   "fha30",
        "MND 30 Yr. Jumbo": "jumbo30",
        "MND 7/6 SOFR":     "sofr76",
    }

    result: dict[str, dict[str, float]] = {k: {} for k in key_map.values()}

    for series in data_json.get("chartSeries", []):
        desc = series.get("dataType", {}).get("description", "")
        key = key_map.get(desc)
        if key is None:
            continue
        for point in series.get("data", []):
            raw_d = point.get("d", "")[:10]  # "2026-05-05T..."
            val = point.get("v")
            if raw_d and val is not None:
                result[key][raw_d] = float(val)

    for key, vals in result.items():
        print(f"[scraper] {key}: {len(vals)} records")

    return result


def _parse_va_table(html: str) -> dict[str, float]:
    """
    Parse the Historical Mortgage Rates table on the main page.
    Returns {date_str: va_rate} for the 30 Yr. VA column.

    Table structure:
      Col 0: Date (M/D/YYYY)
      Col 1+2: 30Y Fixed rate+change
      Col 3+4: 15Y Fixed
      Col 5+6: 30Y Jumbo
      Col 7+8: 7/6 SOFR ARM
      Col 9+10: 30Y FHA
      Col 11+12: 30Y VA
    """
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", class_="full")
    if not table:
        return {}

    va_map: dict[str, float] = {}
    rows = table.find_all("tr")

    # Find VA column index from header
    # Header row 1: product names (30 Yr. Fixed x2, 15 Yr. Fixed x2, ...)
    # We look for VA in columns
    va_col = None
    if len(rows) >= 2:
        hdrs = [td.get_text(strip=True) for td in rows[0].find_all(["th", "td"])]
        for i, h in enumerate(hdrs):
            if "VA" in h:
                va_col = i
                break

    if va_col is None:
        # Default: column 11 based on known table layout
        va_col = 11

    for row in rows[2:]:  # Skip 2 header rows
        cells = [td.get_text(strip=True) for td in row.find_all(["th", "td"])]
        if not cells or not cells[0]:
            continue
        # Parse date M/D/YYYY → YYYY-MM-DD
        try:
            from datetime import datetime
            dt = datetime.strptime(cells[0], "%m/%d/%Y")
            date_str = dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

        if va_col < len(cells):
            raw = cells[va_col]
            # Cell may contain "6.04%-0.01%" — extract just the rate part
            m = re.match(r"([\d.]+)%", raw)
            if m:
                va_map[date_str] = float(m.group(1))

    print(f"[scraper] va30 (from table): {len(va_map)} records")
    return va_map


def fetch_rates(downloads_dir: str = "downloads") -> dict:
    """
    Fetch full historical mortgage rate data from MND.
    Returns {"records": [{"date", "fixed30", "fixed15", "jumbo30", "fha30", "va30", "sofr76"}, ...]}
    """
    os.makedirs(downloads_dir, exist_ok=True)

    # ── Fetch embed page (full history for 5 series) ─────────────────────────
    print(f"[scraper] Fetching embed page ({EMBED_URL})...")
    r = requests.get(EMBED_URL, headers=_HEADERS, timeout=60)
    r.raise_for_status()
    with open(os.path.join(downloads_dir, "debug_embed.html"), "w", encoding="utf-8") as f:
        f.write(r.text)
    chart = _parse_chart_data(r.text)

    # ── Fetch main page (VA rate from table) ─────────────────────────────────
    print(f"[scraper] Fetching main page ({TABLE_URL})...")
    r2 = requests.get(TABLE_URL, headers=_HEADERS, timeout=30)
    r2.raise_for_status()
    va_map = _parse_va_table(r2.text)

    # ── Merge all series by date ──────────────────────────────────────────────
    all_dates = sorted(
        set(chart["fixed30"])
        | set(chart["fixed15"])
        | set(chart["fha30"])
        | set(chart["jumbo30"])
        | set(chart["sofr76"])
        | set(va_map)
    )

    records = []
    for d in all_dates:
        records.append({
            "date":    d,
            "fixed30": chart["fixed30"].get(d),
            "fixed15": chart["fixed15"].get(d),
            "jumbo30": chart["jumbo30"].get(d),
            "fha30":   chart["fha30"].get(d),
            "va30":    va_map.get(d),
            "sofr76":  chart["sofr76"].get(d),
        })

    print(f"[scraper] Total: {len(records)} date records ({records[0]['date']} → {records[-1]['date']})")
    return {"records": records}


if __name__ == "__main__":
    data = fetch_rates()
    print("Records:", len(data["records"]))
    for r in data["records"][-5:]:
        print(r)
