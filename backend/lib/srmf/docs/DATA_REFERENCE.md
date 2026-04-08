# SRMF Data Reference

> External data sources: what they are, where they live, how to access them, what they return.

---

## 1. Structured APIs

### 1.1 GLEIF (LEI Registry)

- **Endpoint**: `https://api.gleif.org/api/v1/lei-records`
- **Query**: `?filter[entity.legalName]=NAME&filter[entity.legalAddress.country]=XX&page[size]=5`
- **Auth**: None
- **Format**: JSON:API
- **Response structure**: `data[0].attributes.entity.{legalName.name, legalAddress.{country, city}, status}`, `data[0].attributes.lei`
- **Parent relationship caveat**: `relationships.direct-parent` contains only `links`, NOT a `data.id` field. Parent LEI must be extracted from the link URL or fetched via a follow-up request. Do NOT assume `relationships["direct-parent"]["data"]["id"]` exists.

### 1.2 Yente (OpenSanctions)

- **Endpoint**: `http://192.168.144.47:8002/match/default` (env: `YENTE_BASE_URL`)
- **Method**: POST
- **Request**: `{"queries": {"q1": {"schema": "LegalEntity", "properties": {"name": ["NAME"], "country": ["XX"]}}}}`
- For persons, use schema "Person". See srmf/entity.py::to_yente_schema() for mapping.
- **Auth**: None
- **Format**: JSON (OpenSanctions FollowTheMoney schema)
- **Response structure**: Results at `response["responses"]["q1"]["results"]`, total at `response["responses"]["q1"]["total"]["value"]`. Each result has `name`, `score`, `match` (boolean), `datasets`, `properties.topics`.

#### Indexed Datasets

| Dataset ID | Source | Records |
|-----------|--------|---------|
| `us_ofac_sdn` | OFAC SDN | ~12k |
| `un_sc_sanctions` | UN Security Council | ~1k |
| `eu_fsf` | EU Financial Sanctions | ~2k |
| `gb_fcdo_sanctions` | UK FCDO Sanctions | ~3k |
| `us_bis_denied` | BIS Denied Persons List | ~590 |
| `worldbank_debarred` | World Bank Debarred Firms | ~1,372 |
| `us_sam_exclusions` | SAM.gov Exclusions | ~105k |
| `interpol_red_notices` | INTERPOL Red Notices | ~7,000 |
| `us_dhs_uflpa` | UFLPA Entity List | ~144 |
| `*_peps` | PEP lists (various) | varies |

Note: `gb_fcdo_sanctions` replaced `gb_hmt_sanctions` (deprecated Jan 2026).

#### Fallback Direct APIs (if Yente unavailable)

| Source | Endpoint | Auth | Format | Notes |
|--------|----------|------|--------|-------|
| BIS DPL | `https://api.trade.gov/static/consolidated_screening_list/consolidated.json` | None | JSON (~3MB) | Filter by `source` field for DPL only |
| World Bank Debarred | `https://apigwext.worldbank.org/dvsvc/v1.0/json/APPLICATION/ADOBE_EXPRNCE_MGR/FIRM/SANCTIONED_FIRM` | Header: `apikey: z9duUaFUiEUYSHs97CU38fcZO7ipOPvm` | JSON | Key from OpenSanctions public repo. Undocumented, no SLA |
| SAM Exclusions | `https://api.sam.gov/entity-information/v4/exclusions?api_key={KEY}` | Free API key (SAM.gov account) | JSON | 10 req/day without role |
| INTERPOL Red Notices | `https://ws-public.interpol.int/notices/v1/red?name={NAME}&forename={NAME}` | None (needs browser User-Agent) | JSON | ~1-2 req/s (Akamai), max 160 results/page |

### 1.3 UFLPA Entity List

- **Operator**: US Customs and Border Protection / DHS
- **Source page**: `https://www.dhs.gov/uflpa-entity-list` (JS-rendered, not directly scrapable)
- **Structured access**: OpenSanctions dataset `us_dhs_uflpa` (extracted daily), available via Yente or direct JSON: `https://data.opensanctions.org/datasets/latest/us_dhs_uflpa/targets.nested.json`
- **Records**: ~144 entities
- **Fields**: entity name, country, related entities

### 1.4 MDB Debarment Lists

Multilateral Development Bank cross-debarment. Primary access via Yente (`worldbank_debarred` dataset). Additional MDBs to check via web search:

| Source | Website |
|--------|---------|
| Asian Development Bank (ADB) | `adb.org` |
| European Bank for Reconstruction and Development (EBRD) | `ebrd.com` |
| Inter-American Development Bank (IADB) | `iadb.org` |
| African Development Bank (AfDB) | `afdb.org` |

### 1.5 World Bank

`{code}` is ISO3 (e.g. `BGD`). `{indicators}` is semicolon-joined list read from `risk_framework.json` → `interpretation_rules`. `mrnev=1` returns most recent non-empty value. Auth: none. Format: JSON.

**Response quirk**: Each call returns a two-element list: `[pagination_metadata, [data_records]]`. Latest value at `data[1][0]["value"]`. `data[1]` may be `null` if no data exists.

**WGI (Worldwide Governance Indicators)**:
- **URL**: `https://api.worldbank.org/v2/country/{code}/indicator/{indicators}?source=3&format=json&mrnev=1`
- **Note**: `source=3` is required for WGI — without it, the API returns no data.
- **Scale**: -2.5 to +2.5 (higher = better)
- **Indicators from**: `interpretation_rules.wgi.applies_to`

**Child Labor**:
- **URL**: `https://api.worldbank.org/v2/country/{code}/indicator/{indicators}?format=json&mrnev=1`
- **Scale**: 0-100 (ages 7-14)
- **Indicators from**: `interpretation_rules.child_labor_wb.applies_to`

### 1.6 CPI (Transparency International)

- **Endpoint**: `https://www.transparency.org/en/api/latest/cpi`
- **Auth**: None
- **Format**: Single GET returns all 182 countries x 14 years (~364KB JSON)
- **Fields**: `score` (0-100, higher = cleaner), `rank`, `sources`, `standardError`, `lower_ci`, `upper_ci`, `year`, `iso3`
- **Update frequency**: Annual (January)

---

## 2. Sanctions XML Downloads

| Source | Download URL |
|--------|-------------|
| **OFAC SDN** | `https://www.treasury.gov/ofac/downloads/sanctions/1.0/sdn_advanced.xml` |
| **UN SC Sanctions** | `https://scsanctions.un.org/resources/xml/en/consolidated.xml` |
| **EU Sanctions** | `https://webgate.ec.europa.eu/fsd/fsf/public/files/xmlFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw` |
| **UK Sanctions** | `https://www.gov.uk/government/publications/the-uk-sanctions-list` |

### XML Format Details

**OFAC** (`sdn_advanced.xml`): ADVANCED_XML format — NOT legacy `<sdnEntry>`. Name path: `DistinctParties/DistinctParty/Profile/Identity/Alias/DocumentedName/NamePartValue`. Default namespace: `xmlns="https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/ADVANCED_XML"` — must be included in all `find`/`findall` calls or results are empty. Download URL redirects to `sanctionslistservice.ofac.treas.gov` — HTTP client must follow redirects.

**UN** (`consolidatedLegacyByPRN.xml`): Entity names in `<FIRST_NAME>` element (not `<NAME>` or `<FULL_NAME>`). Aliases in `<ENTITY_ALIAS><ALIAS_NAME>`. No default namespace. Returns 404 as of Mar 2026 — Yente `un_sc_sanctions` is the primary source.

**EU** (`eu_sanctions.xml`): Names at `<sanctionEntity><nameAlias wholeName="...">`. Namespace: `xmlns="http://eu.europa.ec/fpi/fsd/export"` — same namespace handling required as OFAC.

**UK** (`uk_sanctions.xml`): Name parts split across `<Name1>` through `<Name6>` under `<Names><Name>`. Concatenate all non-empty fields. Entities typically use `<Name6>` only. No default namespace. Download URL is a landing page — actual XML link must be extracted.

---

## 3. DOL ILAB (Child Labor / Forced Labor)

- **Download**: `https://www.dol.gov/sites/dolgov/files/ilab/child_labor_reports/tda2023/2024ListofGoodsExcel.xlsx`
- **Format**: XLSX
- **Fields**: country, good, child_labor (bool), forced_labor (bool)

---

## 4. Static Country Index Files

Pre-extracted JSON, updated annually. No API calls at runtime.

| Source | Countries | Key Fields | Year |
|--------|-----------|-----------|------|
| **EPI** (Yale) | 180 | `score` (0-100, higher = better) | 2024 |
| **ITUC** (Global Rights Index) | 151 | `rating` (1-5+, higher = worse) | 2025 |
| **GSI** (Walk Free) | 180 | `prevalence_per_1000`, `vulnerability_total`, `govt_response_total` | 2023 |
| **TIP** (US State Dept) | 188 | `tier` (1, 2, 2WL, 3, Special Case) | 2024 |

**Update process**: Download source from publisher, re-extract to JSON.
- EPI: `epi.yale.edu/downloads/` (CSV)
- ITUC: `globalrightsindex.org` (PDF, behind Cloudflare — download manually)
- GSI: Walk Free Foundation (Excel)
- TIP: `state.gov` TIP Report (PDF)

---

## 5. Global Company Registry

Two-step strategy using BrightData (no API key needed, implemented as `opencorporates_lookup` tool):

1. **Scrape search results**: `https://opencorporates.com/companies/{country_code}?q={supplier_name}&type=companies&utf8=%E2%9C%93`
   - Extract entity names (from link text) and company numbers (from URL path: `/companies/{jurisdiction}/{company_number}`)
2. **Web search per match**: Agent uses `brightdata_search` for `"{entity_name}" "{company_number}"` to find scrapeable public sources.

OC detail pages (`/companies/{jurisdiction}/{number}`) are **login-gated** — never scrape them directly.

Covers 140+ jurisdictions. Country code is ISO 2-letter lowercase (e.g. `bd`, `us`, `gb`).

---

## 6. Country-Specific Registries

All URLs use `{supplier_name}` placeholder.

### Bangladesh (BD)

| Source | URL | Auth | Notes |
|--------|-----|------|-------|
| DIFE (LIMA) | `https://lima.dife.gov.bd/public-report/factory-profile-list-filter?factory_name={supplier_name}` | None | Dept of Inspection for Factories |
| BGMEA | `https://www.bgmea.com.bd/page/member-list?keyword={supplier_name}` | None | Apparel sector member list |
| RSC/Accord | `https://accord2.fairfactories.org/api/v1/factories?language=en&name={supplier_name}` | None | REST JSON API — factory name, status, worker count, inspection links |

### United Kingdom (GB)

| Source | URL | Auth | Notes |
|--------|-----|------|-------|
| Companies House | `https://find-and-update.company-information.service.gov.uk/search/companies?q={supplier_name}` | None (free search) | REST API with `COMPANIES_HOUSE_API_KEY` available for structured access |

### United States (US)

| Source | URL | Auth | Notes |
|--------|-----|------|-------|
| SEC EDGAR (EFTS) | `https://efts.sec.gov/LATEST/search-index?q={supplier_name}` | None | JSON. User-Agent header required. 10 req/s limit (source-imposed). |
| EPA ECHO | `https://echodata.epa.gov/echo/echo_rest_services.get_facilities?output=JSON&p_fn={supplier_name}` | None | Returns QueryID; call `get_qid?qid=QID&output=JSON` for records. Old domain `ofmpub.epa.gov` is dead. |
| OSHA | `https://www.osha.gov/ords/imis/establishment.search?establishment={supplier_name}` | None | HTML response. Path is `/ords/imis/` (not old `/pls/imis/`). |

### France (FR)

| Source | URL | Auth | Notes |
|--------|-----|------|-------|
| Recherche Entreprises | `https://recherche-entreprises.api.gouv.fr/search?q={supplier_name}` | None | Free govt JSON API — preferred over data.inpi.fr (requires JS) |
| Societe.com | `https://www.societe.com/cgi-bin/search?q={supplier_name}` | None | |

### India (IN)

| Source | URL | Auth | Notes |
|--------|-----|------|-------|
| Zaubacorp | `https://www.zaubacorp.com/companysearchresults/{supplier_name}` | BrightData | MCA mirror — CIN, name, address |
| Tofler | Web search: `"{supplier_name}" site:tofler.in` | BrightData | No direct search URL |

### China (CN)

| Source | URL | Auth | Notes |
|--------|-----|------|-------|
| NECIPS (GSXT) | `https://www.gsxt.gov.cn/corp-query-search-1.html` | None | JS-only + slider CAPTCHA + geo-blocked outside China. Use search pattern fallback: `"{supplier_name}" site:gsxt.gov.cn` |

---

## 7. Modern Slavery Registries

### UK Modern Slavery Statement Registry

- **Operator**: UK Home Office
- **URL pattern**: `https://downloads.modern-slavery-statement-registry.service.gov.uk/publicdownloads/StatementSummaries{YEAR}.csv`
- **Years available**: 2020-2026
- **Format**: CSV, 75 columns, UTF-8 with BOM
- **Scale**: ~33k registered organisations, ~13k statements/year
- **Update**: Daily
- **Key columns**: `OrganisationName`, `CompanyNumber`, `SectorType`, `Turnover`, `StatementURL`, `PDFURL`, `StatementYear`, `StatementIncludesPolicies`, `StatementIncludesRisksAssessment`, `StatementIncludesDueDiligence`, `StatementIncludesTraining`, `ILOIndicatorsInStatement`, `Risk1`-`Risk3`

### Australia Modern Slavery Register

- **Operator**: Australian Government, Attorney-General's Department
- **Search URL**: `https://modernslaveryregister.gov.au/statements/?q={name}`
- **Other query params**: `abn`, `acn`, `page`, `ordering`, `voluntarity`, `arn`, `countries`
- **Format**: Server-rendered HTML (Django), 20 results/page, no JS required
- **Fields**: entity name, ABN, reporting period, statement type, annual revenue band, industry sectors, PDF link
- **Scale**: ~17k statements, ~7.3k covered entities
- **Update**: Real-time on submission
- **Alt data**: AIMS.au on Hugging Face (`mila-ai4h/AIMS.au`, CC BY 4.0) — 5.7k pre-collected statements

### Canada S-211 (Fighting Against Forced Labour in Supply Chains Act)

- **Operator**: Public Safety Canada
- **Search URL**: `https://www.publicsafety.gc.ca/cnt/rsrcs/lbrr/ctlg/rslts-en.aspx?l=7&qs={name}`
- **Catalogue landing**: `https://www.publicsafety.gc.ca/cnt/cntrng-crm/frcd-lbr-cndn-spply-chns/ctlg-en.aspx`
- **Format**: Library catalogue search UI — no structured API, no bulk download. Scrape via BrightData.
- **Fields from catalogue**: entity name, reporting year, PDF report link, joint filing flag
- **Fields NOT public per-entity**: revenue, assets, employees, sector/NAICS, risk areas, mitigation measures (aggregate annual reports only)
- **Reporting threshold**: Listed on Canadian exchange, OR Canadian presence + meets 2 of 3: >=CAD $20M assets, >=CAD $40M revenue, >=250 employees
- **Penalty**: up to CAD $250,000 per offence; directors/officers personally liable
- **Scale**: ~5,800 filings (Year 1, FY2023), ~4,300 on-time (Year 2, FY2024)
- **Update**: Annual (deadline May 31; first reports filed 2024)
- **Usage**: Binary lookup (filed or not). PDF reports contain qualitative disclosures suitable for LLM extraction.
