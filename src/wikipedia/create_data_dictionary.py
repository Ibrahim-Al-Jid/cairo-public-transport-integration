
from pathlib import Path

import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[2]

OUTPUT_FILE = BASE_DIR / "reports/wikipedia/wikipedia_data_dictionary.csv"


def create_data_dictionary():

    data = [

        [
            "station_name_en",
            "String",
            "Cleaned English station name",
            "Helwan"
        ],

        [
            "station_name_ar",
            "String",
            "Cleaned Arabic station name",
            "حلوان"
        ],

        [
            "location_raw",
            "String",
            "Original DMS coordinates",
            "29°50′56″N 31°20′3″E"
        ],

        [
            "opening_date_raw",
            "String",
            "Original station opening date",
            "1987"
        ],

        [
            "line_name",
            "String",
            "Metro line identification",
            "Line 1"
        ],

        [
            "station_order",
            "Integer",
            "Station position in source table",
            "1"
        ],

        [
            "source",
            "String",
            "Data source name",
            "Wikipedia"
        ],

        [
            "source_url",
            "String",
            "Original source page URL",
            "https://en.wikipedia.org/wiki/List_of_Cairo_Metro_stations"
        ],

        [
            "source_table",
            "Integer",
            "Original HTML table number",
            "1"
        ],

        [
            "source_row_id",
            "String",
            "Unique source record identifier",
            "WIKI-T1-R001"
        ],

        [
            "station_name_ar_normalized",
            "String",
            "Normalized Arabic name for matching",
            "حلوان"
        ],

        [
            "station_name_en_normalized",
            "String",
            "Normalized English name for matching",
            "helwan"
        ],

        [
            "latitude",
            "Float",
            "Latitude in decimal degrees",
            "29.848889"
        ],

        [
            "longitude",
            "Float",
            "Longitude in decimal degrees",
            "31.334167"
        ],

        [
            "coordinate_status",
            "String",
            "Coordinate conversion status",
            "Valid"
        ],

        [
            "opening_date",
            "String",
            "ISO opening date preserving source precision",
            "1989-04"
        ],

        [
            "opening_date_precision",
            "String",
            "Source date precision: year, month, day, missing or invalid",
            "month"
        ],

        [
            "station_key",
            "String",
            "Deterministic Wikipedia station identifier derived from cleaned names and coordinates",
            "WIKI-ST-<16 hexadecimal characters>"
        ]

    ]

    df = pd.DataFrame(
        data,
        columns=[
            "column_name",
            "data_type",
            "description",
            "example"
        ]
    )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    print("=" * 60)
    print("WIKIPEDIA DATA DICTIONARY")
    print("=" * 60)

    print(f"Documented columns: {len(df)}")
    print(f"Saved to: {OUTPUT_FILE}")

    print("Data dictionary created successfully!")


if __name__ == "__main__":
    create_data_dictionary()
