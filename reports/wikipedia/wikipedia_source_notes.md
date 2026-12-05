# Wikipedia Source Evaluation

## 1. Source Information

- Project: Cairo Public Transport Stations and Lines
- Responsible member: Person 3
- Source: Wikipedia
- Page: List of Cairo Metro stations
- URL: https://en.wikipedia.org/wiki/List_of_Cairo_Metro_stations
- Source format: HTML
- Raw file: data/raw/wikipedia/wikipedia_raw.html
- File size: 332419 bytes
- SHA-256: a54e781c8e81bac1558fe236bbedd8bbbfbd419eb2284b9f4805dae45982941f
- Retrieval time (UTC): 2026-12-04T19:10:51.832126+00:00
- Retrieval time method: Estimated from the original file modification time. The exact historical download time is unavailable.
- Python version: 3.10.11
- Pandas version: 2.3.3

## 2. Source Scope

The Wikipedia page specified in Project 5 is used
as the single Wikipedia source.

Included sections:

- Line 1
- Line 2
- Line 3

Line 4, future lines and other lines are outside
the configured scope of this Wikipedia collection.

Only the station tables belonging to the
three configured metro lines are extracted.

This source does not provide complete coverage
of Cairo bus and monorail networks.

Additional transport coverage is expected from
OpenStreetMap and GeoNames during integration.

## 3. Source Evaluation

### Reliability

Wikipedia is a community-maintained secondary source.

Station names, opening dates and coordinates
require further cross-source review.

### Readability

The station data is organized into HTML tables.

BeautifulSoup identifies the tables and section
headings, while Pandas converts the tables into
structured DataFrames.

### Cleanliness

The source includes:

- Mixed opening date formats.
- Arabic and English spelling variations.
- Citation and reference markers.
- Coordinates represented in DMS format.
- Stations shared between different metro lines.

### Longevity

Wikipedia content may change over time.

The cached HTML snapshot and its SHA-256 checksum
provide reproducible offline processing.

## 4. Collection Method

- Python Requests is used for first-time collection.
- robots.txt permissions are checked before downloading.
- A descriptive User-Agent with a contact email is required.
- The request timeout is 30 seconds.
- At least one second of delay is applied.
- Original HTML bytes are preserved.
- Existing raw snapshots are never overwritten.
- A first download to an unused snapshot path adds the Wikipedia entry to the shared manifest.
- New downloads record the retrieval time in UTC.
- HTTP status, file size, checksum and failures
  are recorded in logs/scrape_log.csv.
- Cache verification does not make HTTP requests.

The existing historical snapshot retains its
original manifest and documented retrieval information.

## 5. Extraction Method

- BeautifulSoup identifies Wikipedia station tables.
- Pandas read_html converts tables into DataFrames.
- Section headings identify the metro line.
- The configured scope excludes unsupported lines.
- Pandas expands rowspan and colspan cells.
- Station order is generated from source table order.
- source_row_id preserves source record traceability.
- Extracted tables are combined into one CSV file.

The saved HTML contains 3 wikitable tables.

The current snapshot does not contain merged
station cells requiring expansion.

Merged-cell handling is tested using the actual
station extraction function and synthetic HTML.

## 6. Initial Processing

- Standardize column names.
- Remove citation markers and unnecessary whitespace.
- Preserve station names separately from matching names.
- Normalize English case, punctuation and spelling.
- Normalize Arabic letters and remove diacritics.
- Convert DMS coordinates to decimal degrees.
- Preserve original opening date strings.
- Standardize opening dates using ISO representations.
- Preserve year, month or day precision.
- Generate deterministic source-level station keys.
- Retain all station-line records.
- Record transformations in the cleaning change log.

No unavailable station information is invented.

## 7. Dataset Summary

- Extracted records: 89
- Cleaned records: 89
- Extracted CSV columns: 10
- Cleaned CSV columns: 18
- Unique station keys: 84
- Shared stations: 5
- Missing values: 0
- Valid coordinate pairs: 89
- Recorded transformations: 401

### Records per Line

- Line 1: 35
- Line 2: 20
- Line 3: 34

### Opening Date Precision

- year: 49
- day: 38
- month: 2

## 8. Station Identity Policy

station_key is generated from cleaned English names,
cleaned Arabic names and decimal coordinates.

Stations with matching source names and coordinates
receive the same key across different lines.

These identifiers are local to the Wikipedia source.

They are not final integrated station IDs.

Different stations are not merged based only
on matching-name spelling.

## 9. Missing Value Policy

Missing values are retained and documented.

No missing day or month is added to partial dates.

Examples:

- 1987 remains 1987 with year precision.
- Apr 1989 becomes 1989-04 with month precision.
- 1 Oct 1996 becomes 1996-10-01 with day precision.

Invalid or missing source values are not fabricated.

## 10. Known Issues and Limitations

- Wikipedia is not an authoritative transport database.
- Only the configured metro lines are included.
- Station order represents the source table order,
  not necessarily the physical order of route branches.
- Opening dates may describe the original station
  opening rather than service commencement on each line.
- Reference markers such as [a], [b] and [c] are removed
  from cleaned station names.
- The text of the "Notes" section that explains the [a], [b]
  and [c] markers was NOT collected. It is only present inside
  the raw HTML and is not part of any extracted or cleaned file.
- Coordinates have not been independently verified
  against official transport records.
- The Greater Cairo bounding box is an approximate
  geographic screening rule, not an administrative boundary.
  It is the team box defined in config.yaml and cairo_conventions.py (latitude
  29.7 to 30.35, longitude 30.85 to 32.0) and must match the OpenStreetMap and
  GeoNames parts.
- Station keys require cross-source review.
- Wikipedia names may differ from GeoNames and OSM.
- Final fuzzy matching, integration and deduplication
  are performed in subsequent team stages.

## 11. Reproducibility

The offline pipeline processes the cached HTML.

The original manifest is not regenerated during
normal offline execution.

The SHA-256 checksum is used to verify raw integrity.

The scrape log is located at:

logs/scrape_log.csv

No live download from Wikipedia was performed. The scrape
log was written by the offline pipeline: it only records that
the cached snapshot was verified (no HTTP request) and that the
tables were extracted. Download events (robots.txt request, HTTP
status) appear in the log only after a real first-time download.

The project also generates profiling, cleaning,
validation and data dictionary reports.
