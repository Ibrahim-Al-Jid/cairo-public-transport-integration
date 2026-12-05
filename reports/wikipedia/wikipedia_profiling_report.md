# Wikipedia Data Profiling Report

## Dataset Dimensions

- Rows before cleaning: 89
- Rows after cleaning: 89
- Columns before cleaning: 10
- Columns after cleaning: 18
- Unique station keys: 84

## Missing Values

| Column | Missing Before | Missing After |
|---|---:|---:|
| station_name_en | 0 | 0 |
| station_name_ar | 0 | 0 |
| location_raw | 0 | 0 |
| opening_date_raw | 0 | 0 |
| line_name | 0 | 0 |
| station_order | 0 | 0 |
| source | 0 | 0 |
| source_url | 0 | 0 |
| source_table | 0 | 0 |
| source_row_id | 0 | 0 |
| station_name_ar_normalized | N/A | 0 |
| station_name_en_normalized | N/A | 0 |
| latitude | N/A | 0 |
| longitude | N/A | 0 |
| coordinate_status | N/A | 0 |
| opening_date | N/A | 0 |
| opening_date_precision | N/A | 0 |
| station_key | N/A | 0 |

## Duplicate Analysis

- Exact duplicate records before cleaning: 0
- Exact duplicate records after cleaning: 0
- Potential same-line duplicates: 0
- Unique station keys: 84
- Shared stations: 5
- Records belonging to shared stations: 10

- Generated source identifiers are excluded from duplicate detection.
- Station keys are derived from cleaned Arabic and English names and coordinates.
- Shared station records are retained because a station may serve multiple lines.
- Station keys represent source-level identities and are not final cross-source IDs.

## Records per Line

- Line 1: 35
- Line 2: 20
- Line 3: 34

## Opening Date Precision

- year: 49
- day: 38
- month: 2

## Coordinate Quality

- Valid coordinate pairs: 89
- Invalid or missing coordinate pairs: 0
- Minimum latitude: 29.84888889
- Maximum latitude: 30.16333333
- Minimum longitude: 31.18416667
- Maximum longitude: 31.42138889

## HTML Table Structure

- Tables found: 3
- Actual merged rows: 0
- Actual merged columns: 0
- Pandas read_html expands merged cells.
- Line names were extracted from section headings.

## Data Types

| Column | Data Type |
|---|---|
| station_name_en | object |
| station_name_ar | object |
| location_raw | object |
| opening_date_raw | object |
| line_name | object |
| station_order | int64 |
| source | object |
| source_url | object |
| source_table | int64 |
| source_row_id | object |
| station_name_ar_normalized | object |
| station_name_en_normalized | object |
| latitude | float64 |
| longitude | float64 |
| coordinate_status | object |
| opening_date | object |
| opening_date_precision | object |
| station_key | object |

## Known Issues and Limitations

- Wikipedia station names may differ from other sources.
- Opening dates have mixed precision and formats.
- Opening dates may refer to the original station opening rather than the opening of each line.
- Original opening dates are retained.
- No missing month or day is invented.
- Station keys require cross-source review before final integration.
- Station order represents the source table order.
- Coordinates were converted from DMS to decimal degrees.
- Coordinate validity does not prove geographic accuracy.
- No rows were removed during initial cleaning.
- Bus and monorail stations are not covered by this metro page.
- Missing values are retained without inventing information.
- Wikipedia content may change over time.