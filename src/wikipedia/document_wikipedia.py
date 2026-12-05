from ..raw_integrity import manifest_key

import hashlib
import platform

from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

from .settings import CONFIG, get_path


RAW_FILE = get_path("raw_html")

MANIFEST_FILE = get_path("manifest")

STATIONS_FILE = get_path("extracted_csv")

CLEANED_FILE = get_path("cleaned_csv")

REPORTS_DIR = get_path("reports")

NOTES_FILE = (
    REPORTS_DIR / "wikipedia_source_notes.md"
)

CHANGELOG_FILE = (
    REPORTS_DIR / "wikipedia_cleaning_changelog.csv"
)

SCRAPE_LOG = (
    get_path("log_file").parent
    / "scrape_log.csv"
)

URL = CONFIG["wikipedia"]["url"]


def calculate_sha256(file_path):

    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:

        for block in iter(
            lambda: file.read(65536),
            b""
        ):

            sha256.update(block)

    return sha256.hexdigest()


def document_source():

    stations = pd.read_csv(
        STATIONS_FILE
    )

    cleaned = pd.read_csv(
        CLEANED_FILE
    )

    manifest = pd.read_csv(
        MANIFEST_FILE
    )

    changelog = pd.read_csv(
        CHANGELOG_FILE
    )

    records = manifest[
        manifest["file"] == manifest_key(RAW_FILE, MANIFEST_FILE)
    ]

    if len(records) != 1:

        raise ValueError(
            "Invalid manifest record."
        )

    file_hash = calculate_sha256(
        RAW_FILE
    )

    expected_hash = records[
        "sha256"
    ].iloc[0]

    if file_hash != expected_hash:

        raise ValueError(
            "Raw HTML integrity check failed."
        )

    retrieval_time = records[
        "retrieved_at_utc"
    ].iloc[0]

    manifest_notes = str(
        records["notes"].iloc[0]
    )

    if "estimated" in manifest_notes.lower():

        retrieval_method = (
            "Estimated from the original file modification time. "
            "The exact historical download time is unavailable."
        )

    else:

        retrieval_method = (
            "Recorded at the time of download."
        )

    soup = BeautifulSoup(
        RAW_FILE.read_bytes(),
        "html.parser"
    )

    tables = soup.select(
        "table.wikitable"
    )

    line_counts = (
        cleaned["line_name"]
        .value_counts()
        .sort_index()
    )

    unique_stations = (
        cleaned["station_key"].nunique()
    )

    shared_stations = (
        cleaned.groupby("station_key")["line_name"]
        .nunique()
        .gt(1)
        .sum()
    )

    valid_coordinates = (
        cleaned["coordinate_status"]
        .eq("Valid")
        .sum()
    )

    missing_values = int(
        cleaned.isna().sum().sum()
    )

    date_counts = cleaned[
        "opening_date_precision"
    ].value_counts()

    python_version = platform.python_version()

    pandas_version = pd.__version__

    line_summary = "\n".join(
        f"- {line}: {count}"
        for line, count in line_counts.items()
    )

    date_summary = "\n".join(
        f"- {precision}: {count}"
        for precision, count in date_counts.items()
    )

    notes = f"""# Wikipedia Source Evaluation

## 1. Source Information

- Project: Cairo Public Transport Stations and Lines
- Responsible member: Person 3
- Source: Wikipedia
- Page: List of Cairo Metro stations
- URL: {URL}
- Source format: HTML
- Raw file: data/raw/wikipedia/wikipedia_raw.html
- File size: {RAW_FILE.stat().st_size} bytes
- SHA-256: {file_hash}
- Retrieval time (UTC): {retrieval_time}
- Retrieval time method: {retrieval_method}
- Python version: {python_version}
- Pandas version: {pandas_version}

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

The saved HTML contains {len(tables)} wikitable tables.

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

- Extracted records: {len(stations)}
- Cleaned records: {len(cleaned)}
- Extracted CSV columns: {len(stations.columns)}
- Cleaned CSV columns: {len(cleaned.columns)}
- Unique station keys: {unique_stations}
- Shared stations: {shared_stations}
- Missing values: {missing_values}
- Valid coordinate pairs: {valid_coordinates}
- Recorded transformations: {len(changelog)}

### Records per Line

{line_summary}

### Opening Date Precision

{date_summary}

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
  {CONFIG["validation"]["cairo_bbox"]["lat_min"]} to {CONFIG["validation"]["cairo_bbox"]["lat_max"]}, longitude {CONFIG["validation"]["cairo_bbox"]["lon_min"]} to {CONFIG["validation"]["cairo_bbox"]["lon_max"]}) and must match the OpenStreetMap and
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
"""

    REPORTS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    NOTES_FILE.write_text(
        notes,
        encoding="utf-8"
    )

    print("=" * 60)

    print("WIKIPEDIA SOURCE DOCUMENTATION")

    print("=" * 60)

    print(f"Source URL: {URL}")

    print(
        f"Retrieved at UTC: {retrieval_time}"
    )

    print(
        f"Retrieval method: {retrieval_method}"
    )

    print(
        f"Raw file size: "
        f"{RAW_FILE.stat().st_size:,} bytes"
    )

    print(f"SHA-256: {file_hash}")

    print(f"Python version: {python_version}")

    print(f"Pandas version: {pandas_version}")

    print(f"Extracted records: {len(stations)}")

    print(f"Processed records: {len(cleaned)}")

    print(f"Cleaned columns: {len(cleaned.columns)}")

    print(f"Unique station keys: {unique_stations}")

    print(f"Shared stations: {shared_stations}")

    print(
        f"Recorded transformations: "
        f"{len(changelog)}"
    )

    print(f"\nManifest: {MANIFEST_FILE}")

    print(f"Scrape log: {SCRAPE_LOG}")

    print(f"Source notes: {NOTES_FILE}")

    print(
        "\nDocumentation completed successfully!"
    )


if __name__ == "__main__":

    document_source()
