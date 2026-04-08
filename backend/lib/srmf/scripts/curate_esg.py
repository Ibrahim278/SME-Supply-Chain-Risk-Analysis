#!/usr/bin/env python3
"""Curate World Bank ESG CSV into offline JSON files.

Input:  ESG_CSV.zip extracted to a directory (ESGCSV.csv + ESGCountry.csv)
Output: data/curated/wgi_scores.json    — 6 WGI governance indicators by country
        data/curated/wb_cl_rates.json      — child labor % by country

Usage:
    python scripts/curate_esg.py /tmp/esg_data
    python scripts/curate_esg.py /tmp/esg_data --output-dir data/curated
"""
import argparse
import csv
import json
import sys
from pathlib import Path

WGI_INDICATORS = {
    "CC.EST": "control_of_corruption",
    "GE.EST": "government_effectiveness",
    "PV.EST": "political_stability",
    "RL.EST": "rule_of_law",
    "RQ.EST": "regulatory_quality",
    "VA.EST": "voice_and_accountability",
}

CHILD_LABOR_INDICATOR = "SL.TLF.0714.ZS"

TARGET_INDICATORS = set(WGI_INDICATORS.keys()) | {CHILD_LABOR_INDICATOR}

# WGI starts 1996, child labor has sporadic data from ~1994
MIN_YEAR = 1990


def build_iso3_to_iso2(country_csv: Path) -> dict[str, str]:
    """Map ISO-3 country codes to ISO-2 from ESGCountry.csv."""
    mapping = {}
    with open(country_csv, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            iso3 = row.get("Country Code", "").strip()
            iso2 = row.get("2-alpha code", "").strip()
            if iso3 and iso2 and len(iso2) == 2:
                mapping[iso3] = iso2.upper()
    return mapping


def parse_esg_data(data_csv: Path, iso3_to_iso2: dict) -> tuple[dict, dict]:
    """Parse ESGCSV.csv, return (wgi_data, child_labor_data) keyed by ISO-2."""
    wgi = {}       # {iso2: {indicator_key: {year: value, ...}, ...}}
    child_labor = {}  # {iso2: {year: value, ...}}

    with open(data_csv, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        year_columns = [c for c in reader.fieldnames if c.isdigit() and int(c) >= MIN_YEAR]

        for row in reader:
            indicator_code = row.get("Indicator Code", "").strip()
            if indicator_code not in TARGET_INDICATORS:
                continue

            iso3 = row.get("Country Code", "").strip()
            iso2 = iso3_to_iso2.get(iso3)
            if not iso2:
                continue

            # Extract year -> value pairs (skip empty cells)
            year_values = {}
            for yr_col in year_columns:
                val = row.get(yr_col, "").strip()
                if val:
                    try:
                        year_values[int(yr_col)] = round(float(val), 6)
                    except ValueError:
                        continue

            if not year_values:
                continue

            if indicator_code in WGI_INDICATORS:
                key = WGI_INDICATORS[indicator_code]
                if iso2 not in wgi:
                    wgi[iso2] = {}
                wgi[iso2][key] = year_values
            elif indicator_code == CHILD_LABOR_INDICATOR:
                child_labor[iso2] = year_values

    return wgi, child_labor


def build_wgi_json(wgi_data: dict) -> dict:
    """Structure WGI data for output.

    Format:
    {
        "BD": {
            "latest_year": 2023,
            "wgi_avg": -0.816,
            "indicators": {
                "control_of_corruption": {"2023": -1.12, "2022": -1.08, ...},
                ...
            }
        }
    }
    """
    output = {}
    for iso2, indicators in sorted(wgi_data.items()):
        # Find the latest year that has data across all 6 indicators
        all_years = set()
        for yearly in indicators.values():
            all_years.update(yearly.keys())

        # Find latest year where at least some indicators have data
        latest_year = max(all_years) if all_years else None
        if not latest_year:
            continue

        # Compute WGI average for the latest year
        latest_values = []
        for key in WGI_INDICATORS.values():
            if key in indicators and latest_year in indicators[key]:
                latest_values.append(indicators[key][latest_year])

        wgi_avg = round(sum(latest_values) / len(latest_values), 6) if latest_values else None

        output[iso2] = {
            "latest_year": latest_year,
            "wgi_avg": wgi_avg,
            "indicators": {
                k: {str(yr): v for yr, v in sorted(yearly.items())}
                for k, yearly in indicators.items()
            },
        }

    return output


def build_child_labor_json(cl_data: dict) -> dict:
    """Structure child labor data for output.

    Format:
    {
        "BD": {"latest_year": 2013, "rate": 5.002, "all_years": {"2013": 5.002, ...}}
    }
    """
    output = {}
    for iso2, yearly in sorted(cl_data.items()):
        if not yearly:
            continue
        latest_year = max(yearly.keys())
        output[iso2] = {
            "latest_year": latest_year,
            "rate": yearly[latest_year],
            "all_years": {str(yr): v for yr, v in sorted(yearly.items())},
        }
    return output


def main():
    parser = argparse.ArgumentParser(description="Curate World Bank ESG CSV to JSON")
    parser.add_argument("input_dir", help="Directory containing extracted ESG CSV files")
    parser.add_argument("--output-dir", default="data/curated", help="Output directory")
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    data_csv = input_dir / "ESGCSV.csv"
    country_csv = input_dir / "ESGCountry.csv"

    if not data_csv.exists():
        print(f"ERROR: {data_csv} not found", file=sys.stderr)
        sys.exit(1)
    if not country_csv.exists():
        print(f"ERROR: {country_csv} not found", file=sys.stderr)
        sys.exit(1)

    print("Loading country code mapping...")
    iso3_to_iso2 = build_iso3_to_iso2(country_csv)
    print(f"  {len(iso3_to_iso2)} country codes mapped")

    print("Parsing ESG data...")
    wgi_data, cl_data = parse_esg_data(data_csv, iso3_to_iso2)
    print(f"  WGI: {len(wgi_data)} countries")
    print(f"  Child labor: {len(cl_data)} countries")

    print("Building output files...")

    wgi_json = build_wgi_json(wgi_data)
    wgi_path = output_dir / "wgi_scores.json"
    with open(wgi_path, "w") as f:
        json.dump(wgi_json, f, indent=2)
    print(f"  Wrote {wgi_path} ({len(wgi_json)} countries)")

    cl_json = build_child_labor_json(cl_data)
    cl_path = output_dir / "wb_cl_rates.json"
    with open(cl_path, "w") as f:
        json.dump(cl_json, f, indent=2)
    print(f"  Wrote {cl_path} ({len(cl_json)} countries)")

    # Quick sanity check — print Bangladesh
    if "BD" in wgi_json:
        bd = wgi_json["BD"]
        print(f"\nSanity check — Bangladesh (BD):")
        print(f"  Latest year: {bd['latest_year']}")
        print(f"  WGI avg: {bd['wgi_avg']}")
        for k, v in bd["indicators"].items():
            latest = bd["latest_year"]
            val = v.get(str(latest), "N/A")
            print(f"  {k}: {val} ({latest})")
    if "BD" in cl_json:
        bd_cl = cl_json["BD"]
        print(f"  Child labor: {bd_cl['rate']}% ({bd_cl['latest_year']})")


if __name__ == "__main__":
    main()
