# Phase 1 data quality report

Counts were computed from the shipped snapshots and regenerated CSVs.

| Source | Raw units | Shared rows | Scope and record accounting |
| --- | ---: | ---: | --- |
| GeoNames | 35,030 rows | 69 | 34,961 feature, governorate or coordinate exclusions |
| OSM | 4,088 JSON elements | 4,075 | 4,075 candidate features and 13 route relations preserved |
| Wikipedia | 89 station-line rows | 89 | Every station-line row retained |

## GeoNames

- Feature codes: {'MTRO': 28, 'RSTN': 36, 'RSTP': 1, 'TRANT': 4}.
- Exclusion reasons: {'feature_class_or_code_out_of_scope': 34750, 'governorate_out_of_scope': 207, 'coordinates_outside_bbox_or_invalid': 4}.
- Missing Arabic names: 22. Latin primary spellings with unverified language: 69.
- See [Farah's profile](geonames/geonames_profiling_report.md) for missingness, duplicates and coordinate bounds.

## OpenStreetMap

- Candidate mode tags: {'bus': 3377, 'subway': 305, 'train': 185, 'monorail': 123, 'ferry': 29, 'rail_unspecified': 23, 'unknown': 21, 'light_rail': 9, 'tram': 1, 'subway;train': 1, 'train;light_rail': 1}.
- Route types: {'subway': 8, 'monorail': 4, 'bus': 1}.
- Explicit feature-line pairs: 233. Features without an explicit line: 3,842.
- Unresolved qualifying member references: 0. Bus 990 has zero qualifying stop/platform members and is separately flagged in the route ledger (1 row).
- See [Afnan's profile](osm/osm_profiling_report.md) for geographic and naming checks. Provisional physical groups describe data quality and coverage.

## Wikipedia

- Line counts: {'Line 1': 35, 'Line 2': 20, 'Line 3': 34}.
- Valid coordinate pairs: 89.
- Opening-date precision: {'year': 49, 'day': 38, 'month': 2}.
- Source station keys: 84. Interchanges: 5, represented by 10 station-line rows.
- See [Ahmed's profile](wikipedia/wikipedia_profiling_report.md) for missingness and duplicate checks.
