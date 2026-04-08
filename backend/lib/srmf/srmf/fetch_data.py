"""Download and curate external reference data required by SRMF.

Fetches sanctions XML, UK Modern Slavery CSVs, and curated index
source files from their public endpoints, then processes raw sources
into the JSON format SRMF reads at runtime.
"""
from __future__ import annotations

import csv
import io
import json
import os
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

import httpx
import pycountry
from rich.console import Console
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

# ── Source definitions ────────────────────────────────────────────────

SANCTIONS_SOURCES: dict[str, tuple[str, str]] = {
    "ofac": (
        "https://www.treasury.gov/ofac/downloads/sanctions/1.0/sdn_advanced.xml",
        "sdn_advanced.xml",
    ),
    "un": (
        "https://scsanctions.un.org/resources/xml/en/consolidated.xml",
        "consolidatedLegacyByPRN.xml",
    ),
    "eu": (
        "https://webgate.ec.europa.eu/fsd/fsf/public/files/"
        "xmlFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw",
        "eu_sanctions.xml",
    ),
    "uk": (
        "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml",
        "uk_sanctions.xml",
    ),
}

UK_MSA_URL_TEMPLATE = (
    "https://downloads.modern-slavery-statement-registry.service.gov.uk"
    "/publicdownloads/StatementSummaries{year}.csv"
)
UK_MSA_YEAR_RANGE = range(2020, 2027)

CURATED_SOURCES: dict[str, str] = {
    "cpi": "https://www.transparency.org/en/api/latest/cpi",
    "epi": "https://epi.yale.edu/downloads/epi2024results.csv",
    "ilab": "https://www.dol.gov/sites/dolgov/files/ilab/child_labor_reports/tda2023/2024ListofGoodsExcel.xlsx",
    # GSI: downloaded via Playwright script (scripts/download_gsi.js)
    "esg": "https://databank.worldbank.org/data/download/ESG_CSV.zip",
}


@dataclass
class FetchResult:
    source: str
    filename: str
    ok: bool
    size_bytes: int = 0
    error: str = ""


# ── Download helpers ──────────────────────────────────────────────────

_MAX_RETRIES = 3


def _download_file(
    client: httpx.Client,
    url: str,
    dest: Path,
    label: str,
    progress: Progress,
) -> FetchResult:
    """Stream-download a URL to disk with progress bar and retry."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_error = ""
    for attempt in range(_MAX_RETRIES):
        try:
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                total = int(resp.headers.get("content-length", 0))
                task = progress.add_task(
                    f"{label} (attempt {attempt + 1})" if attempt else label,
                    total=total or None,
                )
                with open(dest, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=65_536):
                        f.write(chunk)
                        progress.update(task, advance=len(chunk))
                size = dest.stat().st_size
                return FetchResult(
                    source=label, filename=dest.name, ok=True, size_bytes=size,
                )
        except httpx.HTTPStatusError as exc:
            return FetchResult(
                source=label,
                filename=dest.name,
                ok=False,
                error=f"HTTP {exc.response.status_code}",
            )
        except httpx.TransportError as exc:
            last_error = str(exc)
            if dest.exists():
                dest.unlink()
    return FetchResult(
        source=label,
        filename=dest.name,
        ok=False,
        error=f"{last_error} (after {_MAX_RETRIES} attempts)",
    )


def _download_bytes(client: httpx.Client, url: str) -> bytes:
    """Download URL content into memory."""
    resp = client.get(url)
    resp.raise_for_status()
    return resp.content


_COUNTRY_NAME_OVERRIDES: dict[str, str] = {
    "Cape Verde": "CV",
    "Democratic Republic of the Congo": "CD",
    "Kosovo": "XK",
    "Lao PDR": "LA",
    "Russia": "RU",
    "Ivory Coast": "CI",
    "Timor Leste": "TL",
    "Eswatini": "SZ",
    "Micronesia": "FM",
    "Republic of the Congo": "CG",
}


def _country_name_to_iso2(name: str) -> str | None:
    """Best-effort country name → ISO-2 mapping."""
    if name in _COUNTRY_NAME_OVERRIDES:
        return _COUNTRY_NAME_OVERRIDES[name]
    try:
        match = pycountry.countries.lookup(name)
        return match.alpha_2
    except LookupError:
        return None


# ── Sanctions & MSA fetchers ─────────────────────────────────────────


def fetch_sanctions(
    data_dir: Path,
    console: Console,
    *,
    sources: list[str] | None = None,
) -> list[FetchResult]:
    """Download sanctions XML files to ``data_dir/cache/``."""
    cache_dir = data_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    targets = SANCTIONS_SOURCES
    if sources:
        targets = {k: v for k, v in targets.items() if k in sources}

    results: list[FetchResult] = []
    with (
        httpx.Client(follow_redirects=True, timeout=120.0) as client,
        Progress(
            TextColumn("[bold]{task.description}"),
            BarColumn(),
            DownloadColumn(),
            TransferSpeedColumn(),
            TimeRemainingColumn(),
            console=console,
        ) as progress,
    ):
        for key, (url, filename) in targets.items():
            dest = cache_dir / filename
            result = _download_file(client, url, dest, key, progress)
            results.append(result)

    ts_path = cache_dir / "download_timestamps.json"
    timestamps: dict[str, float] = {}
    if ts_path.exists():
        timestamps = json.loads(ts_path.read_text())
    for r in results:
        if r.ok:
            timestamps[r.source] = time.time()
    ts_path.write_text(json.dumps(timestamps, indent=2))

    return results


def fetch_uk_modern_slavery(
    data_dir: Path,
    console: Console,
) -> list[FetchResult]:
    """Download UK Modern Slavery Statement CSVs to ``data_dir/uk_modern_slavery/``."""
    msa_dir = data_dir / "uk_modern_slavery"
    msa_dir.mkdir(parents=True, exist_ok=True)

    results: list[FetchResult] = []
    with (
        httpx.Client(follow_redirects=True, timeout=120.0) as client,
        Progress(
            TextColumn("[bold]{task.description}"),
            BarColumn(),
            DownloadColumn(),
            TransferSpeedColumn(),
            TimeRemainingColumn(),
            console=console,
        ) as progress,
    ):
        for year in UK_MSA_YEAR_RANGE:
            url = UK_MSA_URL_TEMPLATE.format(year=year)
            filename = f"StatementSummaries{year}.csv"
            dest = msa_dir / filename
            result = _download_file(client, url, dest, f"uk_msa_{year}", progress)
            results.append(result)

    return results


# ── Curated data fetchers ────────────────────────────────────────────


def _curate_cpi(client: httpx.Client, curated_dir: Path) -> FetchResult:
    """Fetch CPI data from Transparency International API and save as-is."""
    dest = curated_dir / "cpi_data.json"
    try:
        data = _download_bytes(client, CURATED_SOURCES["cpi"])
        # Validate it's valid JSON
        json.loads(data)
        dest.write_bytes(data)
        return FetchResult(source="cpi", filename=dest.name, ok=True, size_bytes=len(data))
    except (httpx.HTTPError, json.JSONDecodeError) as exc:
        return FetchResult(source="cpi", filename=dest.name, ok=False, error=str(exc))


def _curate_epi(client: httpx.Client, curated_dir: Path) -> FetchResult:
    """Download EPI CSV and extract ISO-2 → score mapping."""
    dest = curated_dir / "epi_scores.json"
    try:
        raw = _download_bytes(client, CURATED_SOURCES["epi"])
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        scores: dict[str, float] = {}
        for row in reader:
            iso2 = row.get("iso", "").strip()
            score_str = row.get("EPI.new", "").strip()
            if iso2 and score_str and score_str != "NA" and len(iso2) == 3:
                # CSV has ISO-3 in 'iso' column; convert to ISO-2
                iso2_code = None
                try:
                    country = pycountry.countries.get(alpha_3=iso2)
                    if country:
                        iso2_code = country.alpha_2
                except (LookupError, AttributeError):
                    pass
                if iso2_code:
                    scores[iso2_code] = round(float(score_str), 1)

        output = {
            "source": "Yale Environmental Performance Index 2024",
            "year": 2024,
            "scale": "0-100 (higher = better)",
            "scores": dict(sorted(scores.items())),
        }
        dest.write_text(json.dumps(output, indent=2))
        return FetchResult(
            source="epi", filename=dest.name, ok=True,
            size_bytes=dest.stat().st_size,
        )
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        return FetchResult(source="epi", filename=dest.name, ok=False, error=str(exc))


def _curate_ilab(client: httpx.Client, curated_dir: Path) -> FetchResult:
    """Download ILAB XLSX and convert to goods JSON."""
    dest = curated_dir / "ilab_goods.json"
    try:
        import openpyxl

        raw = _download_bytes(client, CURATED_SOURCES["ilab"])
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True)
        goods: list[dict] = []

        # Sheet 1: "Goods" — columns A-D
        ws = wb["Goods"]
        rows = list(ws.iter_rows(min_row=2, values_only=True))
        for row in rows:
            country = str(row[0] or "").strip()
            good = str(row[1] or "").strip()
            cl = str(row[2] or "").strip().upper() == "X"
            fl = str(row[3] or "").strip().upper() == "X"
            if country and good:
                goods.append({
                    "country": country,
                    "good": good,
                    "child_labor": cl,
                    "forced_labor": fl,
                    "forced_child_labor": cl and fl,
                })

        # Sheet 2: "Downstream Goods" — columns E-G (same row, offset cols)
        downstream: list[dict] = []
        ws2 = wb["Downstream Goods"]
        rows2 = list(ws2.iter_rows(min_row=2, values_only=True))
        for row in rows2:
            # Columns: A=input_country, B=input_good, C=CL, D=FL,
            #          E=output_country, F=downstream_good, G=downstream_goods_at_risk
            in_country = str(row[0] or "").strip()
            in_good = str(row[1] or "").strip()
            cl2 = str(row[2] or "").strip().upper() == "X"
            fl2 = str(row[3] or "").strip().upper() == "X"
            out_country = str(row[4] or "").strip()
            ds_good = str(row[5] or "").strip()
            ds_at_risk = str(row[6] or "").strip()
            if in_country and in_good and out_country and ds_good:
                downstream.append({
                    "input_country": in_country,
                    "input_good": in_good,
                    "child_labor": cl2,
                    "forced_labor": fl2,
                    "output_country": out_country,
                    "downstream_good": ds_good,
                    "downstream_goods_at_risk": ds_at_risk,
                })

        output = {
            "source": "DOL ILAB List of Goods Produced by Child Labor or Forced Labor (2024)",
            "url": "https://www.dol.gov/agencies/ilab/reports/child-labor/list-of-goods",
            "goods": goods,
            "downstream_goods": downstream,
        }
        dest.write_text(json.dumps(output, indent=2))
        return FetchResult(
            source="ilab", filename=dest.name, ok=True,
            size_bytes=dest.stat().st_size,
        )
    except (httpx.HTTPError, Exception) as exc:
        return FetchResult(source="ilab", filename=dest.name, ok=False, error=str(exc))


def _curate_gsi(data_dir: Path, curated_dir: Path) -> FetchResult:
    """Download GSI XLSX via Playwright script and curate to JSON.

    Calls ``scripts/download_gsi.js`` to handle the Walk Free licence
    agreement flow, then converts the XLSX to curated JSON.
    """
    import subprocess

    dest = curated_dir / "gsi_scores.json"
    sources_dir = data_dir / "sources"
    xlsx_path = sources_dir / "2023-Global-Slavery-Index-Data.xlsx"

    try:
        # Download XLSX via Playwright
        script = Path(__file__).resolve().parent.parent / "scripts" / "download_gsi.js"
        if not script.exists():
            return FetchResult(
                source="gsi", filename=dest.name, ok=False,
                error=f"Script not found: {script}",
            )
        env = os.environ.copy()
        node_path = subprocess.run(
            ["npm", "root", "-g"], capture_output=True, text=True,
        ).stdout.strip()
        if node_path:
            env["NODE_PATH"] = node_path
        result = subprocess.run(
            ["node", str(script), "--output-dir", str(sources_dir)],
            capture_output=True, text=True, timeout=60, env=env,
        )
        if result.returncode != 0:
            return FetchResult(
                source="gsi", filename=dest.name, ok=False,
                error=result.stderr.strip() or result.stdout.strip(),
            )
        if not xlsx_path.exists():
            return FetchResult(
                source="gsi", filename=dest.name, ok=False,
                error=f"XLSX not found after download: {xlsx_path}",
            )

        # Curate XLSX → JSON
        import openpyxl

        wb = openpyxl.load_workbook(xlsx_path, read_only=True)
        ws = wb["GSI 2023 summary data"]
        rows = list(ws.iter_rows(min_row=4, values_only=True))

        countries: dict[str, dict] = {}
        for row in rows:
            name = str(row[0] or "").strip()
            if not name:
                continue
            iso2 = _country_name_to_iso2(name)
            if not iso2:
                continue

            def _num(val: object, decimals: int = 2) -> float | None:
                if val is None:
                    return None
                try:
                    return round(float(val), decimals)
                except (ValueError, TypeError):
                    return None

            def _int(val: object) -> int | None:
                if val is None:
                    return None
                try:
                    return int(float(val))
                except (ValueError, TypeError):
                    return None

            countries[iso2] = {
                "country_name": name,
                "region": str(row[2] or "").strip(),
                "population": _int(row[1]),
                "estimated_enslaved": _int(row[4]),
                "prevalence_per_1000": _num(row[3], 4),
                "vulnerability_governance": _num(row[5]),
                "vulnerability_basic_needs": _num(row[6]),
                "vulnerability_inequality": _num(row[7]),
                "vulnerability_disenfranchised": _num(row[8]),
                "vulnerability_conflict": _num(row[9]),
                "vulnerability_total": _num(row[10]),
                "govt_survivors_support": _num(row[11]),
                "govt_criminal_justice": _num(row[12]),
                "govt_coordination": _num(row[13]),
                "govt_risk_factors": _num(row[14]),
                "govt_business_sourcing": _num(row[15]),
                "govt_response_total": _num(row[16]),
            }

        output = {
            "source": "Global Slavery Index 2023",
            "year": 2023,
            "description": "Walk Free Foundation - modern slavery prevalence, vulnerability, and government response data",
            "column_descriptions": {
                "prevalence_per_1000": "Estimated prevalence of modern slavery per 1,000 population",
                "vulnerability_total": "Overall vulnerability score (%)",
                "govt_response_total": "Government response score (%)",
            },
            "countries": dict(sorted(countries.items())),
        }
        dest.write_text(json.dumps(output, indent=2))
        return FetchResult(
            source="gsi", filename=dest.name, ok=True,
            size_bytes=dest.stat().st_size,
        )
    except Exception as exc:
        return FetchResult(source="gsi", filename=dest.name, ok=False, error=str(exc))


def _curate_esg(client: httpx.Client, curated_dir: Path) -> list[FetchResult]:
    """Download World Bank ESG ZIP and curate WGI + child labor JSONs.

    Reimplements the logic from scripts/curate_esg.py so this module
    is self-contained (scripts/ is not an importable package).
    """
    _WGI_INDICATORS = {
        "CC.EST": "control_of_corruption",
        "GE.EST": "government_effectiveness",
        "PV.EST": "political_stability",
        "RL.EST": "rule_of_law",
        "RQ.EST": "regulatory_quality",
        "VA.EST": "voice_and_accountability",
    }
    _CL_INDICATOR = "SL.TLF.0714.ZS"
    _TARGET = set(_WGI_INDICATORS) | {_CL_INDICATOR}
    _MIN_YEAR = 1990

    results: list[FetchResult] = []
    try:
        raw = _download_bytes(client, CURATED_SOURCES["esg"])
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                zf.extractall(tmp_path)

            data_csv = tmp_path / "ESGCSV.csv"
            country_csv = tmp_path / "ESGCountry.csv"
            if not data_csv.exists() or not country_csv.exists():
                for p in tmp_path.rglob("ESGCSV.csv"):
                    data_csv = p
                    country_csv = p.parent / "ESGCountry.csv"
                    break

            # Build ISO-3 → ISO-2 mapping
            iso3_to_iso2: dict[str, str] = {}
            with open(country_csv, encoding="utf-8-sig") as f:
                for row in csv.DictReader(f):
                    iso3 = row.get("Country Code", "").strip()
                    iso2 = row.get("2-alpha code", "").strip()
                    if iso3 and iso2 and len(iso2) == 2:
                        iso3_to_iso2[iso3] = iso2.upper()

            # Parse ESG data
            wgi: dict[str, dict[str, dict[int, float]]] = {}
            child_labor: dict[str, dict[int, float]] = {}
            with open(data_csv, encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                yr_cols = [c for c in (reader.fieldnames or [])
                           if c.isdigit() and int(c) >= _MIN_YEAR]
                for row in reader:
                    ind = row.get("Indicator Code", "").strip()
                    if ind not in _TARGET:
                        continue
                    iso3 = row.get("Country Code", "").strip()
                    iso2 = iso3_to_iso2.get(iso3)
                    if not iso2:
                        continue
                    yv: dict[int, float] = {}
                    for yc in yr_cols:
                        val = row.get(yc, "").strip()
                        if val:
                            try:
                                yv[int(yc)] = round(float(val), 6)
                            except ValueError:
                                continue
                    if not yv:
                        continue
                    if ind in _WGI_INDICATORS:
                        wgi.setdefault(iso2, {})[_WGI_INDICATORS[ind]] = yv
                    elif ind == _CL_INDICATOR:
                        child_labor[iso2] = yv

            # Build WGI output
            wgi_out: dict[str, dict] = {}
            for iso2, indicators in sorted(wgi.items()):
                all_years: set[int] = set()
                for yearly in indicators.values():
                    all_years.update(yearly.keys())
                latest = max(all_years) if all_years else None
                if not latest:
                    continue
                vals = [indicators[k][latest]
                        for k in _WGI_INDICATORS.values()
                        if k in indicators and latest in indicators[k]]
                wgi_out[iso2] = {
                    "latest_year": latest,
                    "wgi_avg": round(sum(vals) / len(vals), 6) if vals else None,
                    "indicators": {
                        k: {str(yr): v for yr, v in sorted(yearly.items())}
                        for k, yearly in indicators.items()
                    },
                }

            wgi_path = curated_dir / "wgi_scores.json"
            wgi_path.write_text(json.dumps(wgi_out, indent=2))
            results.append(FetchResult(
                source="wgi", filename="wgi_scores.json", ok=True,
                size_bytes=wgi_path.stat().st_size,
            ))

            # Build child labor output
            cl_out: dict[str, dict] = {}
            for iso2, yearly in sorted(child_labor.items()):
                if not yearly:
                    continue
                latest = max(yearly.keys())
                cl_out[iso2] = {
                    "latest_year": latest,
                    "rate": yearly[latest],
                    "all_years": {str(yr): v for yr, v in sorted(yearly.items())},
                }

            cl_path = curated_dir / "wb_cl_rates.json"
            cl_path.write_text(json.dumps(cl_out, indent=2))
            results.append(FetchResult(
                source="wb_cl_rates", filename="wb_cl_rates.json", ok=True,
                size_bytes=cl_path.stat().st_size,
            ))
    except Exception as exc:
        results.append(FetchResult(
            source="esg", filename="wgi_scores.json", ok=False, error=str(exc),
        ))
    return results


def fetch_curated(data_dir: Path, console: Console) -> list[FetchResult]:
    """Download and curate all index data to ``data_dir/curated/``.

    Skips TIP (PDF, manual extraction) and ITUC (Cloudflare + PDF).
    """
    curated_dir = data_dir / "curated"
    curated_dir.mkdir(parents=True, exist_ok=True)

    results: list[FetchResult] = []
    with httpx.Client(follow_redirects=True, timeout=120.0) as client:
        console.print("  CPI (Transparency International API)")
        results.append(_curate_cpi(client, curated_dir))

        console.print("  EPI (Yale CSV)")
        results.append(_curate_epi(client, curated_dir))

        console.print("  ILAB (DOL XLSX)")
        results.append(_curate_ilab(client, curated_dir))

        console.print("  WGI + Child Labor (World Bank ESG ZIP)")
        results.extend(_curate_esg(client, curated_dir))

    console.print("  GSI (Walk Free — via Playwright)")
    results.append(_curate_gsi(data_dir, curated_dir))

    console.print(
        "  [dim]Skipped: TIP (PDF, manual extraction),"
        " ITUC (Cloudflare + PDF), UFLPA (manual curation)."
        " These are git-tracked in curated/ and updated manually.[/]"
    )

    return results


# ── Public API ────────────────────────────────────────────────────────


def fetch_all(data_dir: Path, console: Console) -> list[FetchResult]:
    """Download all runtime reference data."""
    console.print(f"\n[bold]Downloading to:[/] {data_dir}\n")

    console.print("[bold cyan]Sanctions XML files[/]")
    results = fetch_sanctions(data_dir, console)

    console.print("\n[bold cyan]UK Modern Slavery CSVs[/]")
    results.extend(fetch_uk_modern_slavery(data_dir, console))

    console.print("\n[bold cyan]Curated index data[/]")
    results.extend(fetch_curated(data_dir, console))

    return results
