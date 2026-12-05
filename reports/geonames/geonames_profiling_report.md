# GeoNames profiling — Farah

Raw Egypt extract has 35,030 rows and 19 fields. The selection retains 69 rows.
Screening used class S, 280 matching feature codes, 73 records in the configured governorates and the shared inclusive coordinate window.

## Retained feature codes

| Code | Rows |
| --- | ---: |
| BUSTN | 0 |
| BUSTP | 0 |
| MTRO | 28 |
| RSTN | 36 |
| RSTP | 1 |
| TRANT | 4 |

## Quality checks

| Metric | Egypt | Selected |
| --- | ---: | ---: |
| rows | 35030 | 69 |
| columns | 19 | 6 |
| duplicate rows extra | 0 | 0 |
| duplicate ids extra | 0 | 0 |
| duplicate names extra | 3617 | 1 |
| coordinate pairs present | 35030 | 69 |
| coordinate pairs valid | 35030 | 69 |
| present pairs unparseable or out of range | 0 | 0 |
| duplicate valid coordinate pairs extra | 1267 | 0 |
| latitude south of equator | 4 | 0 |
| alternate names with arabic letters | 22139 | 47 |
| distinct feature codes | 287 | 4 |

Selected latitude spans 29.75 to 30.28333 and longitude spans 30.88333 to 31.98861.
Arabic names are available for 47 records. Latin primary spellings are available for 69 records. The language of those Latin spellings is unverified.
The exclusion ledger accounts for 34,961 rows by one-based raw line and GeoNames ID. Exclusion records include normal scope filtering.
Repeated names with distinct IDs remain in the selection. The source does not supply line memberships.

See geonames_profile.csv for per-column missingness, parse errors, and feature-code and governorate counts.
