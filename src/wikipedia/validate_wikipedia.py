from ..raw_integrity import manifest_key

import hashlib
import re

from io import StringIO
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup

from .settings import CONFIG

from .clean_wikipedia import (
    clean_text,
    normalize_arabic,
    normalize_english,
    normalize_opening_date,
    create_station_key
)


BASE_DIR = Path(__file__).resolve().parents[2]

RAW_FILE = BASE_DIR / "data/raw/wikipedia/wikipedia_raw.html"
MANIFEST_FILE = BASE_DIR / "data/raw/MANIFEST.csv"

STATIONS_FILE = BASE_DIR / "data/interim/wikipedia/wikipedia_stations.csv"
CLEANED_FILE = BASE_DIR / "data/interim/wikipedia/wikipedia_cleaned.csv"

REPORT_FILE = BASE_DIR / "reports/wikipedia/wikipedia_validation_report.csv"

ALLOWED_LINES = CONFIG["wikipedia"]["lines"]
SOURCE_URL = CONFIG["wikipedia"]["url"]

# Team-wide Greater Cairo bounding box, read from config.yaml.

CAIRO_BBOX = CONFIG["validation"]["cairo_bbox"]

CAIRO_LAT_MIN = CAIRO_BBOX["lat_min"]
CAIRO_LAT_MAX = CAIRO_BBOX["lat_max"]

CAIRO_LON_MIN = CAIRO_BBOX["lon_min"]
CAIRO_LON_MAX = CAIRO_BBOX["lon_max"]


EXPECTED_RAW_COLUMNS = [
    "station_name_en",
    "station_name_ar",
    "location_raw",
    "opening_date_raw",
    "line_name",
    "station_order",
    "source",
    "source_url",
    "source_table",
    "source_row_id"
]


EXPECTED_CLEANED_COLUMNS = EXPECTED_RAW_COLUMNS + [
    "station_name_ar_normalized",
    "station_name_en_normalized",
    "latitude",
    "longitude",
    "coordinate_status",
    "opening_date",
    "opening_date_precision",
    "station_key"
]


def calculate_sha256(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def read_source_records():
    """
    Re-read the original HTML independently of the
    generated CSV files.
    """

    soup = BeautifulSoup(
        RAW_FILE.read_bytes(),
        "html.parser"
    )

    records = []

    for table_index, table in enumerate(
        soup.select("table.wikitable"),
        start=1
    ):

        heading = table.find_previous(
            ["h2", "h3", "h4"]
        )

        if heading is None:
            continue

        match = re.search(
            r"\bLine\s+(\d+)\b",
            heading.get_text(" ", strip=True)
        )

        if match is None:
            continue

        line = f"Line {match.group(1)}"

        if line not in ALLOWED_LINES:
            continue

        table_df = pd.read_html(
            StringIO(str(table))
        )[0]

        required = {
            "Station",
            "Arabic name",
            "Location",
            "Opened"
        }

        if not required.issubset(table_df.columns):

            raise ValueError(
                f"Unexpected HTML table structure: {table_index}"
            )

        for order, (_, row) in enumerate(
            table_df.iterrows(),
            start=1
        ):

            records.append({
                "station_name_en": row["Station"],
                "station_name_ar": row["Arabic name"],
                "location_raw": row["Location"],
                "opening_date_raw": row["Opened"],
                "line_name": line,
                "station_order": order,
                "source": "Wikipedia",
                "source_url": SOURCE_URL,
                "source_table": table_index,
                "source_row_id": (
                    f"WIKI-T{table_index}-R{order:03d}"
                )
            })

    if not records:

        raise ValueError(
            "No station records found in source HTML."
        )

    return pd.DataFrame(
        records,
        columns=EXPECTED_RAW_COLUMNS
    )


def independently_convert_dms(value):
    """
    Independently calculate decimal coordinates
    from the original DMS string.
    """

    if pd.isna(value):
        return None, None

    pattern = (
        r"(\d+)°\s*(\d+)[′']\s*"
        r"(\d+(?:\.\d+)?)[″\"]\s*([NSEW])"
    )

    parts = re.findall(
        pattern,
        str(value)
    )

    if len(parts) != 2:
        return None, None

    latitude = None
    longitude = None

    for degree, minute, second, direction in parts:

        degree = int(degree)
        minute = int(minute)
        second = float(second)

        if not (
            0 <= minute < 60
            and 0 <= second < 60
        ):

            return None, None

        total_seconds = (
            degree * 3600
            + minute * 60
            + second
        )

        decimal = total_seconds / 3600

        if direction in ("S", "W"):
            decimal = -decimal

        if direction in ("N", "S"):

            if latitude is not None:
                return None, None

            latitude = decimal

        else:

            if longitude is not None:
                return None, None

            longitude = decimal

    return latitude, longitude


def equal_values(first, second):

    if pd.isna(first) and pd.isna(second):
        return True

    if pd.isna(first) or pd.isna(second):
        return False

    return str(first).strip() == str(second).strip()


def find_row_mismatches(
    actual,
    expected,
    columns
):

    if (
        "source_row_id" not in actual.columns
        or "source_row_id" not in expected.columns
    ):

        return max(len(actual), len(expected), 1)

    if (
        actual["source_row_id"].duplicated().any()
        or expected["source_row_id"].duplicated().any()
        or actual["source_row_id"].isna().any()
        or expected["source_row_id"].isna().any()
    ):

        return max(len(actual), len(expected), 1)

    if not set(columns).issubset(actual.columns):

        return max(len(actual), 1)

    if not set(columns).issubset(expected.columns):

        return max(len(expected), 1)

    actual = actual.set_index("source_row_id")

    expected = expected.set_index("source_row_id")

    all_ids = actual.index.union(expected.index)

    failures = 0

    for row_id in all_ids:

        if (
            row_id not in actual.index
            or row_id not in expected.index
        ):

            failures += 1
            continue

        for column in columns:

            if not equal_values(
                actual.loc[row_id, column],
                expected.loc[row_id, column]
            ):

                failures += 1
                break

    return failures


def validate_dataset():

    raw = pd.read_csv(STATIONS_FILE)

    df = pd.read_csv(
        CLEANED_FILE,
        dtype={
            "opening_date": "string",
            "opening_date_raw": "string",
            "opening_date_precision": "string"
        }
    )

    manifest = pd.read_csv(MANIFEST_FILE)

    source = read_source_records()

    results = []

    def check(name, passed, failing_rows=None):

        passed = bool(passed)

        if failing_rows is None:

            failing_rows = 0 if passed else 1

        results.append({
            "check": name,
            "status": "PASSED" if passed else "FAILED",
            "failing_rows": int(failing_rows)
        })

    # Check 1: Original HTML integrity.

    manifest_records = manifest[
        manifest["file"] == manifest_key(RAW_FILE, MANIFEST_FILE)
    ]

    valid_hash = (
        len(manifest_records) == 1
        and manifest_records["sha256"].iloc[0]
        == calculate_sha256(RAW_FILE)
    )

    check(
        "Raw HTML integrity",
        valid_hash
    )

    # Check 2: Manifest provenance.

    valid_manifest = (
        len(manifest_records) == 1
        and manifest_records["source_url"].iloc[0]
        == SOURCE_URL
        and equal_values(
            manifest_records["rows"].iloc[0],
            len(source)
        )
        and pd.notna(
            pd.to_datetime(
                manifest_records["retrieved_at_utc"].iloc[0],
                errors="coerce",
                utc=True
            )
        )
    )

    check(
        "Manifest source and record count",
        valid_manifest
    )

    # Check 3: Extracted CSV schema.

    check(
        "Extracted CSV schema",
        list(raw.columns) == EXPECTED_RAW_COLUMNS
    )

    # Check 4: Cleaned CSV schema.

    check(
        "Cleaned CSV schema",
        list(df.columns) == EXPECTED_CLEANED_COLUMNS
    )

    # Check 5: Extracted record count from HTML.

    check(
        "Extracted rows match HTML",
        len(raw) == len(source),
        abs(len(raw) - len(source))
    )

    # Check 6: Cleaned row count.

    check(
        "All source rows preserved",
        len(df) == len(source),
        abs(len(df) - len(source))
    )

    # Check 7: Original source content.

    raw_mismatches = find_row_mismatches(
        raw,
        source,
        [
            "station_name_en",
            "station_name_ar",
            "location_raw",
            "opening_date_raw",
            "line_name",
            "station_order",
            "source_table",
            "source",
            "source_url"
        ]
    )

    check(
        "Extracted values match original HTML",
        raw_mismatches == 0,
        raw_mismatches
    )

    # Check 8: Unique and preserved record IDs.

    valid_ids = (
        df["source_row_id"].notna().all()
        and df["source_row_id"].is_unique
        and set(df["source_row_id"])
        == set(source["source_row_id"])
    )

    check(
        "Unique and preserved source record IDs",
        valid_ids
    )

    # Check 9: Station names available.

    missing_names = (
        df["station_name_en"].fillna("").str.strip().eq("")
        | df["station_name_ar"].fillna("").str.strip().eq("")
    ).sum()

    check(
        "Station names available",
        missing_names == 0,
        missing_names
    )

    # Check 10: Cleaned names match source.

    expected_names = source.copy()

    for column in [
        "station_name_en",
        "station_name_ar"
    ]:

        expected_names[column] = (
            expected_names[column].apply(clean_text)
        )

    name_mismatches = find_row_mismatches(
        df,
        expected_names,
        [
            "station_name_en",
            "station_name_ar"
        ]
    )

    check(
        "Cleaned names match source names",
        name_mismatches == 0,
        name_mismatches
    )

    # Check 11: Normalized matching names.

    normalization_failures = 0

    for _, row in df.iterrows():

        expected_ar = normalize_arabic(
            row["station_name_ar"]
        )

        expected_en = normalize_english(
            row["station_name_en"]
        )

        if (
            not equal_values(
                expected_ar,
                row["station_name_ar_normalized"]
            )
            or not equal_values(
                expected_en,
                row["station_name_en_normalized"]
            )
        ):

            normalization_failures += 1

    check(
        "Correct Arabic and English normalization",
        normalization_failures == 0,
        normalization_failures
    )

    # Check 12: Valid line names.

    invalid_lines = (
        ~df["line_name"].isin(ALLOWED_LINES)
    ).sum()

    check(
        "Valid line names",
        invalid_lines == 0,
        invalid_lines
    )

    # Check 13: Line counts directly from HTML.

    expected_counts = (
        source["line_name"]
        .value_counts()
        .to_dict()
    )

    actual_counts = (
        df["line_name"]
        .value_counts()
        .to_dict()
    )

    check(
        "Line counts match original HTML",
        actual_counts == expected_counts
    )

    # Check 14: Station order and provenance.

    order_mismatches = find_row_mismatches(
        df,
        source,
        [
            "line_name",
            "station_order",
            "source_table",
            "source",
            "source_url"
        ]
    )

    check(
        "Station order and provenance preserved",
        order_mismatches == 0,
        order_mismatches
    )

    # Check 15: Original date and location strings.

    original_value_mismatches = find_row_mismatches(
        df,
        source,
        [
            "opening_date_raw",
            "location_raw"
        ]
    )

    check(
        "Original dates and locations preserved",
        original_value_mismatches == 0,
        original_value_mismatches
    )

    # Check 16: Opening date and precision.

    date_failures = 0

    for _, row in df.iterrows():

        expected_date, expected_precision = (
            normalize_opening_date(
                row["opening_date_raw"]
            )
        )

        if (
            expected_precision not in [
                "year",
                "month",
                "day"
            ]
            or not equal_values(
                expected_date,
                row["opening_date"]
            )
            or not equal_values(
                expected_precision,
                row["opening_date_precision"]
            )
        ):

            date_failures += 1

    check(
        "Valid opening dates and precision",
        date_failures == 0,
        date_failures
    )

    # Check 17: Coordinate conversion.

    coordinate_failures = 0

    source_locations = source.set_index(
        "source_row_id"
    )["location_raw"]

    for _, row in df.iterrows():

        row_id = row["source_row_id"]

        if row_id not in source_locations.index:

            coordinate_failures += 1
            continue

        expected_lat, expected_lon = (
            independently_convert_dms(
                source_locations.loc[row_id]
            )
        )

        if (
            expected_lat is None
            or expected_lon is None
            or pd.isna(row["latitude"])
            or pd.isna(row["longitude"])
            or row["coordinate_status"] != "Valid"
        ):

            coordinate_failures += 1
            continue

        if (
            abs(row["latitude"] - expected_lat) > 0.0000001
            or abs(row["longitude"] - expected_lon) > 0.0000001
        ):

            coordinate_failures += 1

    check(
        "DMS conversion verified against HTML",
        coordinate_failures == 0,
        coordinate_failures
    )

    # Check 18: Approximate Greater Cairo bounds.

    outside_cairo = (
        ~df["latitude"].between(
            CAIRO_LAT_MIN,
            CAIRO_LAT_MAX
        )
        | ~df["longitude"].between(
            CAIRO_LON_MIN,
            CAIRO_LON_MAX
        )
    ).sum()

    check(
        "Coordinates within Greater Cairo bounding box",
        outside_cairo == 0,
        outside_cairo
    )

    # Check 19: Same-line station name duplicates.

    same_line_duplicates = df.duplicated(
        subset=[
            "station_name_en_normalized",
            "line_name"
        ]
    ).sum()

    check(
        "No same-line duplicate station names",
        same_line_duplicates == 0,
        same_line_duplicates
    )

    # Check 20: Station-line pairs.

    duplicate_station_lines = df.duplicated(
        subset=[
            "station_key",
            "line_name"
        ]
    ).sum()

    check(
        "Unique station-line combinations",
        duplicate_station_lines == 0,
        duplicate_station_lines
    )

    # Check 21: Consistent station keys.

    key_failures = 0

    for _, row in df.iterrows():

        expected_key = create_station_key(row)

        if not equal_values(
            expected_key,
            row["station_key"]
        ):

            key_failures += 1

    check(
        "Valid and consistent station keys",
        key_failures == 0,
        key_failures
    )

    # Publish the validation report.

    report = pd.DataFrame(results)

    REPORT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    report.to_csv(
        REPORT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    passed = report["status"].eq("PASSED").sum()

    failed = report["status"].eq("FAILED").sum()

    print("=" * 60)

    print("WIKIPEDIA ADVANCED VALIDATION")

    print("=" * 60)

    print(f"Source HTML records: {len(source)}")
    print(f"Extracted CSV records: {len(raw)}")
    print(f"Cleaned CSV records: {len(df)}")

    print(
        f"Unique station keys: "
        f"{df['station_key'].nunique()}"
    )

    print("\nExpected line counts from HTML:")

    print(expected_counts)

    print("\nValidation results:")

    print(report.to_string(index=False))

    print("\n" + "=" * 60)

    print(f"Total checks: {len(report)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    print(f"\nReport: {REPORT_FILE}")

    if failed:

        raise ValueError(
            f"Validation failed: {failed} checks."
        )

    print("\nALL VALIDATION CHECKS PASSED!")

    return report


if __name__ == "__main__":

    validate_dataset()
