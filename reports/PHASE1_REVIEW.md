# Phase 1 review — Cairo Public Transport Stations & Lines

## Farah — GeoNames

- [x] Checked all 35,030 raw lines against the 19-field headerless UTF-8 schema. Verified source IDs, feature classes and codes, the three governorate codes, numeric coordinates and the inclusive bounding box.
- [x] Replaced the stale 63-row narrative with a generated profile of the current 69-row selection. The retained codes are 28 MTRO, 36 RSTN, 1 RSTP and 4 TRANT.
- [x] Reconciled all 34,961 exclusions. There are 34,750 outside the feature selection, 207 outside the governorates and four outside the coordinate window. Each row points to its original line and GeoNames ID.
- [x] Reviewed missing values and duplicates. The 69 retained coordinates are numeric and unique as pairs, with no duplicate IDs or complete rows. One repeated primary name represents distinct IDs. Arabic-script candidates were found on 47 rows. All 69 have source Latin primary spellings of unverified language.
- [x] Added the shared manifest entry. The timestamp remains blank because the original download time is unavailable. The server Last-Modified is in manifest notes.

## Afnan — OpenStreetMap

- [x] Reviewed the retained Overpass query, JSON, timeout, response checks, retry logic, and existing log. Added retry handling for HTTP 408/429 and transient failures, honoring numeric Retry-After values for 429.
- [x] Accounted for all 4,088 elements: 4,075 candidate features and 13 route relations (8 subway, 4 monorail, 1 bus). Exact OSM type/ID pairs were verified against the raw response.
- [x] Expanded the 91-row metro-only handoff to cover all 4,075 original features in this snapshot. The current handoff includes 3,377 bus-only, 305 subway-only, 123 monorail-only, one subway/train and other candidate features. It preserves tags in the source table and original coordinates and IDs in the handoff.
- [x] Verified 233 explicit feature-line pairs. All qualifying stop/platform members in the returned routes have corresponding features. Bus route 990 has eight way members and no qualifying stop/platform members; the full route CSV retains it and the flagged-route ledger explains its absence from the provisional line summary.
- [x] Preserved Afnan's station grouping, duplicate review and sensitivity results as profiling, and updated the notebook to use the reproducible exports. Historical handover PDFs and notes are labeled under reports/reference.

## Ahmed — Wikipedia

- [x] Reparsed three tables directly from the saved HTML. Line 1 has 35 rows, Line 2 has 20 and Line 3 has 34. All 89 source rows and their generated source IDs are preserved.
- [x] Corrected the inspection utility, which counted rowspan="1" as merged. The snapshot has zero row or column spans larger than one. A fixture exercises the existing parser's handling of genuinely merged cells.
- [x] Verified 89 valid DMS coordinate pairs and 89 dates: 49 year, two month and 38 day precision. No same-line duplicate station records were found. Five interchanges retain their ten station-line records. There are 84 source station keys.
- [x] Revalidated Arabic and English normalization, provenance, profile, source dictionary and the row-level change log. Kept Ahmed's original extraction and date handling.

## Shared corrections and completed requirements

- Added the shared raw-only manifest, one normalization module, a shared configuration and exact dependency pins matching the tested environment.
- Reorganized source code, offline entry points, traceable exclusions, reports, logs and tests into the Project 5 layout. Removed duplicated copies of the conventions and generated notebook output. Updated the Wikipedia tests and commands to use package imports.
- Standardized common CSV fields, missing values, line labels and coordinate types. Kept original source IDs, source-specific data and preserved source-specific reports.
- Consolidated source evaluation, generated source statistics and the cleaning changelog. The detailed source reports link decisions to the actual records.
- Used the placeholder team_XX because a team number was not provided. The empty publishing and figure directories are reserved for later phases.

## Raw integrity

Each snapshot was compared byte-for-byte with its file inside the corresponding supplied member ZIP and checked before and after processing. The exact values and original URLs are also in data/raw/MANIFEST.csv.

| Raw snapshot | Bytes | SHA-256 |
| --- | ---: | --- |
| geonames_raw.txt | 7,068,128 | 0b4c57e4ed8cbd372b5b6763265b34aab854ddd05ae5ed46ba3df2efd727c4b0 |
| osm_raw_20261202.json | 1,149,765 | 0ee4e4b3a747812ecf8cd376af571613cfbdfc45b9b3059ea54bd2d55e0ba2b6 |
| wikipedia_raw.html | 332,419 | a54e781c8e81bac1558fe236bbedd8bbbfbd419eb2284b9f4805dae45982941f |

## Limitations

- The GeoNames upstream Egypt ZIP was not supplied. Farah's original archive hash and collection date are documented as reported. The enclosed raw country member was verified against the provided project ZIP.
- The historical retrieval timestamps for OSM and Wikipedia are estimates from the original provenance. OSM's internal timestamp describes the map database, and the historical log records a successful sample but contains no full download log. No live collection was triggered during this review. API retry and Wikipedia first-download behavior were exercised using mocked HTTP.
- The stored OSM query's southern bound is latitude 29.75, compared with the shared 29.70. OSM features and provisional groups estimate available source coverage. The monorail, metro and bus data do not establish service completeness.
- The GeoNames extract cannot establish a network or service status. The Wikipedia article is limited to the three metro lines and its opening dates were verified against the saved page.

## Verification results

- Python 3.10.11 on Windows. All three source-processing entry points ran successfully.
- **58 automated tests passed** in a clean run. This includes 53 existing Wikipedia tests and five Phase 1 tests for raw hashes, record reconciliation, Arabic CSV support and Overpass retry behavior.
- **21/21 OSM checks and 21/21 Wikipedia source checks passed.** Detailed results are stored in the corresponding source report directories.
- With network socket connections disabled, a fresh copy containing only code, config, tests and raw inputs regenerated all 12 interim CSVs and all three exclusion or review ledgers byte-for-byte. The three raw snapshots and their manifest also remained byte-identical.
- Executed all four code cells in the reorganized OSM notebook against the regenerated exports. The Wikipedia inspection command confirmed zero actual row or column merges in the saved HTML.

## Final directory structure

```text
team_XX_cairo_public_transport/
├── data/
│   ├── final/
│   ├── interim/
│   │   ├── geonames/
│   │   │   ├── geonames_cleaned.csv
│   │   │   └── geonames_shared_view.csv
│   │   ├── osm/
│   │   │   ├── osm_duplicate_review.csv
│   │   │   ├── osm_line_summary.csv
│   │   │   ├── osm_physical_station_lines.csv
│   │   │   ├── osm_routes.csv
│   │   │   ├── osm_shared_view.csv
│   │   │   ├── osm_station_routes.csv
│   │   │   └── osm_stations.csv
│   │   └── wikipedia/
│   │       ├── wikipedia_cleaned.csv
│   │       ├── wikipedia_shared_view.csv
│   │       └── wikipedia_stations.csv
│   ├── raw/
│   │   ├── geonames/
│   │   │   └── geonames_raw.txt
│   │   ├── osm/
│   │   │   └── osm_raw_20261202.json
│   │   ├── wikipedia/
│   │   │   └── wikipedia_raw.html
│   │   └── MANIFEST.csv
│   └── rejected/
│       ├── geonames_filter_exclusions.csv
│       ├── osm_rejected.csv
│       └── osm_unresolved_members.csv
├── logs/
│   ├── osm_api_log.txt
│   ├── pipeline.log
│   ├── scrape_log.csv
│   └── wikipedia_pipeline.log
├── notebooks/
│   └── osm_collection.ipynb
├── reports/
│   ├── figures/
│   ├── geonames/
│   │   ├── geonames_profile.csv
│   │   ├── geonames_profiling_report.md
│   │   └── source_evaluation.md
│   ├── osm/
│   │   ├── osm_collection_checks.csv
│   │   ├── osm_derived_manifest.csv
│   │   ├── osm_profiling_report.md
│   │   └── osm_source_notes.md
│   ├── reference/
│   │   ├── CHANGES_AR.md
│   │   ├── osm_handover_corrected_bilingual.pdf
│   │   └── README.md
│   ├── wikipedia/
│   │   ├── wikipedia_cleaning_changelog.csv
│   │   ├── wikipedia_data_dictionary.csv
│   │   ├── wikipedia_profile.csv
│   │   ├── wikipedia_profiling_report.md
│   │   ├── wikipedia_shared_stations.csv
│   │   ├── wikipedia_source_notes.md
│   │   └── wikipedia_validation_report.csv
│   ├── cleaning_changelog.csv
│   ├── data_quality_report.md
│   ├── PHASE1_REVIEW.md
│   └── source_evaluation.md
├── src/
│   ├── geonames/
│   │   ├── __init__.py
│   │   └── geonames_profiling.py
│   ├── osm/
│   │   ├── __init__.py
│   │   ├── osm_api_test.py
│   │   ├── osm_collection.py
│   │   └── overpass_query.txt
│   ├── wikipedia/
│   │   ├── __init__.py
│   │   ├── clean_wikipedia.py
│   │   ├── create_data_dictionary.py
│   │   ├── document_wikipedia.py
│   │   ├── inspect_tables.py
│   │   ├── profile_wikipedia.py
│   │   ├── scraping.py
│   │   ├── settings.py
│   │   ├── validate_wikipedia.py
│   │   └── wikipedia_pipeline.py
│   ├── __init__.py
│   ├── cairo_conventions.py
│   ├── phase1.py
│   └── raw_integrity.py
├── tests/
│   ├── test_phase1_sources.py
│   └── test_wikipedia.py
├── .gitignore
├── config.yaml
├── CONVENTIONS.md
├── README.md
└── requirements.txt
```
