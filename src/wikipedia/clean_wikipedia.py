
import re
import hashlib
import unicodedata

from datetime import datetime
from pathlib import Path

import pandas as pd

from ..cairo_conventions import (
    SHARED_COLUMNS,
    standardize_shared_view,
    TEAM_BBOX,
    line_from_name,
    make_match_key,
    normalize_arabic as shared_normalize_arabic,
    normalize_english as shared_normalize_english,
)


BASE_DIR = Path(__file__).resolve().parents[2]

INPUT_FILE = BASE_DIR / "data/interim/wikipedia/wikipedia_stations.csv"
OUTPUT_FILE = BASE_DIR / "data/interim/wikipedia/wikipedia_cleaned.csv"
SHARED_FILE = BASE_DIR / "data/interim/wikipedia/wikipedia_shared_view.csv"

REPORTS_DIR = BASE_DIR / "reports/wikipedia"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

CHANGELOG_FILE = REPORTS_DIR / "wikipedia_cleaning_changelog.csv"


def clean_text(value):

    if pd.isna(value):
        return pd.NA

    value = str(value)

    value = re.sub(
        r"\[(?:[a-zA-Z]+|\d+)\]",
        "",
        value
    )

    value = re.sub(r"\s+", " ", value).strip()

    return value if value else pd.NA


def normalize_arabic(value):
    """
    Arabic matching name. Uses the shared team function in
    cairo_conventions.py (shared by the three sources).
    Original station names remain unchanged.
    """

    result = shared_normalize_arabic(
        None if pd.isna(value) else value
    )

    return pd.NA if result is None else result


def normalize_english(value):
    """
    English matching name. Uses the shared team function in
    cairo_conventions.py (shared by the three sources).
    Original station names remain unchanged.
    """

    result = shared_normalize_english(
        None if pd.isna(value) else value
    )

    return pd.NA if result is None else result


def convert_coordinates(value):

    if pd.isna(value):
        return None, None, "Missing"

    pattern = (
        r"(\d+)°\s*(\d+)[′']\s*"
        r"(\d+(?:\.\d+)?)[″\"]\s*([NSEW])"
    )

    matches = re.findall(
        pattern,
        str(value)
    )

    if len(matches) != 2:
        return None, None, "Invalid format"

    coordinates = {}

    for degrees, minutes, seconds, direction in matches:

        degrees = float(degrees)
        minutes = float(minutes)
        seconds = float(seconds)

        limit = (
            90 if direction in ("N", "S")
            else 180
        )

        if not (
            0 <= minutes < 60
            and 0 <= seconds < 60
        ):

            return None, None, "Invalid DMS values"

        decimal = (
            degrees
            + minutes / 60
            + seconds / 3600
        )

        if decimal > limit:

            return None, None, "Invalid coordinate range"

        if direction in ("S", "W"):

            decimal *= -1

        key = (
            "lat"
            if direction in ("N", "S")
            else "lon"
        )

        coordinates[key] = round(
            decimal,
            8
        )

    if set(coordinates) != {"lat", "lon"}:

        return None, None, "Invalid directions"

    return (
        coordinates["lat"],
        coordinates["lon"],
        "Valid"
    )


def normalize_opening_date(value):

    value = clean_text(value)

    if pd.isna(value):

        return pd.NA, "missing"

    months = {
        name: i
        for i, name in enumerate(
            "jan feb mar apr may jun jul aug sep oct nov dec".split(),
            1
        )
    }

    full_months = {
        name: i
        for i, name in enumerate(
            "january february march april may june july august september october november december".split(),
            1
        )
    }

    months.update(full_months)

    try:

        if re.fullmatch(r"[0-9]{4}", value):

            year = int(value)

            datetime(year, 1, 1)

            return f"{year:04d}", "year"

        match = re.fullmatch(
            r"(?:([0-9]{1,2}) )?([A-Za-z]+) ([0-9]{4})",
            value
        )

        if match:

            day, month_name, year_text = match.groups()

            month = months.get(
                month_name.lower()
            )

            if month is not None:

                year = int(year_text)

                date = datetime(
                    year,
                    month,
                    int(day) if day else 1
                )

                if day is None:

                    return (
                        f"{year:04d}-{month:02d}",
                        "month"
                    )

                return (
                    date.date().isoformat(),
                    "day"
                )

    except ValueError:
        pass

    return pd.NA, "invalid"


def create_station_key(row):
    """
    Generate a deterministic station identifier from
    cleaned source names and coordinates.

    Matching-name normalization does not change this key.
    """

    name_en = row["station_name_en"]
    name_ar = row["station_name_ar"]

    latitude = row["latitude"]
    longitude = row["longitude"]

    required_values = [
        name_en,
        name_ar,
        latitude,
        longitude
    ]

    if (
        any(pd.isna(value) for value in required_values)
        or row["coordinate_status"] != "Valid"
    ):

        identity = (
            f"unresolved|{row['source_row_id']}"
        )

    else:

        identity = (
            f"{str(name_en).casefold().strip()}|"
            f"{str(name_ar).strip()}|"
            f"{float(latitude):.8f}|"
            f"{float(longitude):.8f}"
        )

    digest = hashlib.sha256(
        identity.encode("utf-8")
    ).hexdigest()

    return f"WIKI-ST-{digest[:16]}"


def export_shared_view(df):
    """
    Write the shared integration view (same column names as the OSM
    part): one row per cleaned Wikipedia row. The cleaned file and its
    own columns are not changed.
    """

    from .settings import CONFIG

    if CONFIG["validation"]["cairo_bbox"] != TEAM_BBOX:
        raise ValueError(
            "config.yaml cairo_bbox differs from TEAM_BBOX in "
            "cairo_conventions.py"
        )

    view = pd.DataFrame({
        "source": "Wikipedia",
        "source_record_id": df["source_row_id"],
        "name_ar": df["station_name_ar"],
        "name_en": df["station_name_en"],
        "name_ar_normalized": df["station_name_ar_normalized"],
        "name_en_normalized": df["station_name_en_normalized"],
        "line": df["line_name"].apply(line_from_name),
        "lat": df["latitude"],
        "lon": df["longitude"],
    })

    view["match_key"] = [
        make_match_key(
            line,
            None if pd.isna(name) else name
        )
        for line, name in zip(
            view["line"],
            view["name_ar_normalized"]
        )
    ]

    def flag(row):
        problems = []
        if pd.isna(row["lat"]) or pd.isna(row["lon"]):
            problems.append("no valid coordinates")
        if pd.isna(row["name_ar_normalized"]):
            problems.append("no Arabic name")
        if pd.isna(row["line"]):
            problems.append("line not mapped")
        return "; ".join(problems) if problems else pd.NA

    view["review_flag"] = view.apply(flag, axis=1)

    # Own extra columns of this part follow the shared columns.
    for column in [
        "station_key",
        "opening_date",
        "opening_date_precision",
        "coordinate_status"
    ]:
        view[column] = df[column]

    assert list(view.columns[:len(SHARED_COLUMNS)]) == SHARED_COLUMNS

    view = standardize_shared_view(view)
    view.to_csv(
        SHARED_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    return view


def clean_dataset():

    df = pd.read_csv(
        INPUT_FILE,
        dtype={
            "station_name_en": "string",
            "station_name_ar": "string",
            "opening_date_raw": "string",
            "location_raw": "string"
        }
    )

    original = df.copy()

    changes = []

    def log_change(
        row_id,
        column,
        rule,
        before,
        after
    ):

        changes.append({
            "source_row_id": row_id,
            "column": column,
            "rule": rule,
            "before": before,
            "after": after
        })

    # Clean source text without inventing values.

    for column in [
        "station_name_en",
        "station_name_ar",
        "line_name"
    ]:

        before = df[column].copy()

        df[column] = df[column].apply(
            clean_text
        )

        for i in df.index:

            old = before.loc[i]
            new = df.loc[i, column]

            if str(old) != str(new):

                log_change(
                    df.loc[i, "source_row_id"],
                    column,
                    "Remove reference markers and extra whitespace",
                    old,
                    new
                )

    # Generate Arabic matching names.

    df["station_name_ar_normalized"] = (
        df["station_name_ar"]
        .apply(normalize_arabic)
    )

    # Generate English matching names.

    df["station_name_en_normalized"] = (
        df["station_name_en"]
        .apply(normalize_english)
    )

    # Convert DMS coordinates.

    coordinates = pd.DataFrame(
        df["location_raw"]
        .apply(convert_coordinates)
        .tolist(),
        columns=[
            "latitude",
            "longitude",
            "coordinate_status"
        ],
        index=df.index
    )

    df = pd.concat(
        [df, coordinates],
        axis=1
    )

    # Normalize opening dates.

    dates = pd.DataFrame(
        df["opening_date_raw"]
        .apply(normalize_opening_date)
        .tolist(),
        columns=[
            "opening_date",
            "opening_date_precision"
        ],
        index=df.index
    )

    df = pd.concat(
        [df, dates],
        axis=1
    )

    # Generate source-level station identifiers.

    df["station_key"] = df.apply(
        create_station_key,
        axis=1
    )

    # Record actual text changes.

    for i in df.index:

        row_id = df.loc[i, "source_row_id"]

        normalization_rules = [
            (
                "station_name_ar",
                "station_name_ar_normalized",
                "Normalize Arabic letters and remove diacritics"
            ),
            (
                "station_name_en",
                "station_name_en_normalized",
                "Normalize English spelling, case and punctuation"
            )
        ]

        for source_column, target_column, rule in normalization_rules:

            old = df.loc[i, source_column]
            new = df.loc[i, target_column]

            # Do not count unchanged matching names.

            if str(old) != str(new):

                log_change(
                    row_id,
                    target_column,
                    rule,
                    old,
                    new
                )

        # Record coordinate derivation.

        log_change(
            row_id,
            "latitude,longitude",
            "Convert DMS coordinates to decimal degrees",
            df.loc[i, "location_raw"],
            f"{df.loc[i, 'latitude']}, {df.loc[i, 'longitude']}"
        )

        # Record date derivation.

        log_change(
            row_id,
            "opening_date,opening_date_precision",
            "Derive ISO opening date and preserve source precision",
            df.loc[i, "opening_date_raw"],
            f"{df.loc[i, 'opening_date']} "
            f"({df.loc[i, 'opening_date_precision']})"
        )

        # Record station key generation.

        log_change(
            row_id,
            "station_key",
            "Generate station identifier from names and coordinates",
            "",
            df.loc[i, "station_key"]
        )

    # Save cleaned data.

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    export_shared_view(df)

    # Save the cleaning change log.

    changelog = pd.DataFrame(
        changes,
        columns=[
            "source_row_id",
            "column",
            "rule",
            "before",
            "after"
        ]
    )

    changelog.to_csv(
        CHANGELOG_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    shared_stations = (
        df.groupby("station_key")["line_name"]
        .nunique()
        .gt(1)
        .sum()
    )

    arabic_changes = (
        df["station_name_ar"].fillna("")
        != df["station_name_ar_normalized"].fillna("")
    ).sum()

    english_changes = (
        df["station_name_en"].fillna("")
        != df["station_name_en_normalized"].fillna("")
    ).sum()

    same_line_duplicates = df.duplicated(
        subset=[
            "station_name_en_normalized",
            "line_name"
        ]
    ).sum()

    print("=" * 60)
    print("WIKIPEDIA INITIAL CLEANING")
    print("=" * 60)

    print(f"Rows before cleaning: {len(original)}")
    print(f"Rows after cleaning: {len(df)}")

    print(
        f"Columns before cleaning: "
        f"{len(original.columns)}"
    )

    print(
        f"Columns after cleaning: "
        f"{len(df.columns)}"
    )

    print("\nText normalization results:")

    print(
        f"Arabic names changed: "
        f"{arabic_changes}"
    )

    print(
        f"English names changed: "
        f"{english_changes}"
    )

    print(
        f"Potential same-line duplicates: "
        f"{same_line_duplicates}"
    )

    print("\nCoordinate status:")

    print(
        df["coordinate_status"].value_counts()
    )

    print("\nOpening date precision:")

    print(
        df["opening_date_precision"].value_counts()
    )

    print(
        f"\nUnique station keys: "
        f"{df['station_key'].nunique()}"
    )

    print(
        f"Shared stations: "
        f"{shared_stations}"
    )

    print(
        f"\nRecorded transformations: "
        f"{len(changelog)}"
    )

    print("\nTransformations by column:")

    print(
        changelog["column"].value_counts()
    )

    print("\nCleaned data preview:")

    print(
        df[[
            "station_name_en",
            "station_name_en_normalized",
            "station_name_ar",
            "station_name_ar_normalized",
            "line_name"
        ]].head(10).to_string(index=False)
    )

    print(f"\nCleaned file: {OUTPUT_FILE}")
    print(f"Shared view: {SHARED_FILE}")
    print(f"Change log: {CHANGELOG_FILE}")

    print("\nInitial cleaning completed successfully!")


if __name__ == "__main__":

    clean_dataset()
