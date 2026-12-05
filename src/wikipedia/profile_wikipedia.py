
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup


BASE_DIR = Path(__file__).resolve().parents[2]

RAW_FILE = BASE_DIR / "data/raw/wikipedia/wikipedia_raw.html"
INPUT_FILE = BASE_DIR / "data/interim/wikipedia/wikipedia_stations.csv"
CLEANED_FILE = BASE_DIR / "data/interim/wikipedia/wikipedia_cleaned.csv"

REPORTS_DIR = BASE_DIR / "reports/wikipedia"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

PROFILE_FILE = REPORTS_DIR / "wikipedia_profile.csv"
REPORT_FILE = REPORTS_DIR / "wikipedia_profiling_report.md"
SHARED_FILE = REPORTS_DIR / "wikipedia_shared_stations.csv"


def create_profile(df, stage):

    return pd.DataFrame({
        "stage": stage,
        "column": df.columns,
        "data_type": df.dtypes.astype(str).values,
        "total_rows": len(df),
        "non_null": df.notna().sum().values,
        "missing_values": df.isna().sum().values,
        "missing_percentage": (
            df.isna().mean() * 100
        ).round(2).values,
        "unique_values": df.nunique().values
    })


def profile_dataset():

    raw = pd.read_csv(INPUT_FILE)
    cleaned = pd.read_csv(CLEANED_FILE)

    excluded_columns = [
        "source_row_id",
        "station_order"
    ]

    raw_duplicates = raw.drop(
        columns=excluded_columns
    ).duplicated().sum()

    cleaned_duplicates = cleaned.drop(
        columns=excluded_columns
    ).duplicated().sum()

    raw_profile = create_profile(
        raw,
        "Before Cleaning"
    )

    cleaned_profile = create_profile(
        cleaned,
        "After Cleaning"
    )

    profile = pd.concat(
        [raw_profile, cleaned_profile],
        ignore_index=True
    )

    profile.to_csv(
        PROFILE_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    same_line_duplicates = cleaned.duplicated(
        subset=[
            "station_name_en_normalized",
            "line_name"
        ]
    ).sum()

    shared_stations = (
        cleaned.groupby("station_key")
        .agg(
            station_name_en_normalized=(
                "station_name_en_normalized",
                "first"
            ),
            station_name_ar=(
                "station_name_ar",
                "first"
            ),
            number_of_lines=(
                "line_name",
                "nunique"
            ),
            lines=(
                "line_name",
                lambda x: ", ".join(sorted(set(x)))
            ),
            source_row_ids=(
                "source_row_id",
                lambda x: ", ".join(sorted(set(x)))
            ),
            latitude=("latitude", "first"),
            longitude=("longitude", "first"),
            record_count=("source_row_id", "count")
        )
        .reset_index()
    )

    shared_stations = shared_stations[
        shared_stations["number_of_lines"] > 1
    ]

    shared_stations = shared_stations.sort_values(
        "station_name_en_normalized"
    )

    shared_stations.to_csv(
        SHARED_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    unique_stations = cleaned["station_key"].nunique()

    line_counts = (
        cleaned["line_name"]
        .value_counts()
        .sort_index()
    )

    valid_coordinates = (
        cleaned["coordinate_status"]
        .eq("Valid")
        .sum()
    )

    soup = BeautifulSoup(
        RAW_FILE.read_bytes(),
        "html.parser"
    )

    tables = soup.select("table.wikitable")

    merged_rows = sum(
        1
        for table in tables
        for cell in table.select("[rowspan]")
        if cell.get("rowspan", "1").isdigit()
        and int(cell["rowspan"]) > 1
    )

    merged_columns = sum(
        1
        for table in tables
        for cell in table.select("[colspan]")
        if cell.get("colspan", "1").isdigit()
        and int(cell["colspan"]) > 1
    )

    report = [
        "# Wikipedia Data Profiling Report",
        "",
        "## Dataset Dimensions",
        "",
        f"- Rows before cleaning: {len(raw)}",
        f"- Rows after cleaning: {len(cleaned)}",
        f"- Columns before cleaning: {len(raw.columns)}",
        f"- Columns after cleaning: {len(cleaned.columns)}",
        f"- Unique station keys: {unique_stations}",
        "",
        "## Missing Values",
        "",
        "| Column | Missing Before | Missing After |",
        "|---|---:|---:|"
    ]

    for column in cleaned.columns:

        before = (
            int(raw[column].isna().sum())
            if column in raw.columns
            else "N/A"
        )

        after = int(
            cleaned[column].isna().sum()
        )

        report.append(
            f"| {column} | {before} | {after} |"
        )

    report.extend([
        "",
        "## Duplicate Analysis",
        "",
        f"- Exact duplicate records before cleaning: {raw_duplicates}",
        f"- Exact duplicate records after cleaning: {cleaned_duplicates}",
        f"- Potential same-line duplicates: {same_line_duplicates}",
        f"- Unique station keys: {unique_stations}",
        f"- Shared stations: {len(shared_stations)}",
        f"- Records belonging to shared stations: {shared_stations['record_count'].sum()}",
        "",
        "- Generated source identifiers are excluded from duplicate detection.",
        "- Station keys are derived from cleaned Arabic and English names and coordinates.",
        "- Shared station records are retained because a station may serve multiple lines.",
        "- Station keys represent source-level identities and are not final cross-source IDs.",
        "",
        "## Records per Line",
        ""
    ])

    for line, count in line_counts.items():

        report.append(f"- {line}: {count}")

    report.extend([
        "",
        "## Opening Date Precision",
        ""
    ])

    date_counts = cleaned[
        "opening_date_precision"
    ].value_counts()

    for precision, count in date_counts.items():

        report.append(
            f"- {precision}: {count}"
        )

    report.extend([
        "",
        "## Coordinate Quality",
        "",
        f"- Valid coordinate pairs: {valid_coordinates}",
        f"- Invalid or missing coordinate pairs: {len(cleaned) - valid_coordinates}",
        f"- Minimum latitude: {cleaned['latitude'].min()}",
        f"- Maximum latitude: {cleaned['latitude'].max()}",
        f"- Minimum longitude: {cleaned['longitude'].min()}",
        f"- Maximum longitude: {cleaned['longitude'].max()}",
        "",
        "## HTML Table Structure",
        "",
        f"- Tables found: {len(tables)}",
        f"- Actual merged rows: {merged_rows}",
        f"- Actual merged columns: {merged_columns}",
        "- Pandas read_html expands merged cells.",
        "- Line names were extracted from section headings.",
        "",
        "## Data Types",
        "",
        "| Column | Data Type |",
        "|---|---|"
    ])

    for column, dtype in cleaned.dtypes.items():

        report.append(
            f"| {column} | {dtype} |"
        )

    report.extend([
        "",
        "## Known Issues and Limitations",
        "",
        "- Wikipedia station names may differ from other sources.",
        "- Opening dates have mixed precision and formats.",
        "- Opening dates may refer to the original station opening rather than the opening of each line.",
        "- Original opening dates are retained.",
        "- No missing month or day is invented.",
        "- Station keys require cross-source review before final integration.",
        "- Station order represents the source table order.",
        "- Coordinates were converted from DMS to decimal degrees.",
        "- Coordinate validity does not prove geographic accuracy.",
        "- No rows were removed during initial cleaning.",
        "- Bus and monorail stations are not covered by this metro page.",
        "- Missing values are retained without inventing information.",
        "- Wikipedia content may change over time."
    ])

    REPORT_FILE.write_text(
        "\n".join(report),
        encoding="utf-8"
    )

    print("=" * 60)
    print("WIKIPEDIA DATA PROFILING")
    print("=" * 60)

    print(f"Rows before cleaning: {len(raw)}")
    print(f"Rows after cleaning: {len(cleaned)}")
    print(f"Columns before cleaning: {len(raw.columns)}")
    print(f"Columns after cleaning: {len(cleaned.columns)}")

    print("\nMissing values:")
    print(cleaned.isna().sum())

    print("\nData types:")
    print(cleaned.dtypes)

    print(f"\nExact duplicates before cleaning: {raw_duplicates}")
    print(f"Exact duplicates after cleaning: {cleaned_duplicates}")
    print(f"Potential same-line duplicates: {same_line_duplicates}")

    print(f"\nUnique station keys: {unique_stations}")

    print(f"Shared stations: {len(shared_stations)}")

    print(
        "Records belonging to shared stations:",
        shared_stations["record_count"].sum()
    )

    print("\nShared station candidates:")
    print(shared_stations.to_string(index=False))

    print("\nOpening date precision:")
    print(date_counts)

    print(
        f"\nValid coordinates: "
        f"{valid_coordinates}/{len(cleaned)}"
    )

    print(f"\nActual merged rows: {merged_rows}")
    print(f"Actual merged columns: {merged_columns}")

    print(f"\nProfile CSV: {PROFILE_FILE}")
    print(f"Profiling report: {REPORT_FILE}")
    print(f"Shared stations CSV: {SHARED_FILE}")

    print("\nData profiling completed successfully!")


if __name__ == "__main__":
    profile_dataset()
