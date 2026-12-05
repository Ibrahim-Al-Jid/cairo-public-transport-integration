from ..raw_integrity import manifest_key

import os
import re
import time
import tempfile
import csv
import hashlib

from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from urllib.robotparser import RobotFileParser

import requests
import pandas as pd
from bs4 import BeautifulSoup

from .settings import CONFIG, get_path


RAW_FILE = get_path("raw_html")
OUTPUT_FILE = get_path("extracted_csv")
MANIFEST_FILE = get_path("manifest")

SCRAPE_LOG = get_path("log_file").parent / "scrape_log.csv"

RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
SCRAPE_LOG.parent.mkdir(parents=True, exist_ok=True)

URL = CONFIG["wikipedia"]["url"]
TIMEOUT = CONFIG["wikipedia"]["timeout"]
REQUEST_DELAY = CONFIG["wikipedia"]["request_delay"]
ENCODING = CONFIG["wikipedia"]["encoding"]
ALLOWED_LINES = CONFIG["wikipedia"]["lines"]


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def calculate_sha256(content):
    return hashlib.sha256(content).hexdigest()


def log_scraping(
    event,
    status,
    http_status=None,
    file_size=None,
    sha256=None,
    message=""
):

    record = {
        "timestamp_utc": utc_now(),
        "source_url": URL,
        "event": event,
        "status": status,
        "http_status": http_status,
        "file_size_bytes": file_size,
        "sha256": sha256,
        "message": message
    }

    write_header = (
        not SCRAPE_LOG.exists()
        or SCRAPE_LOG.stat().st_size == 0
    )

    with SCRAPE_LOG.open(
        "a",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=list(record.keys())
        )

        if write_header:
            writer.writeheader()

        writer.writerow(record)


def create_manifest(content, retrieved_at, rows):

    manifest = pd.DataFrame([{
        "file": manifest_key(RAW_FILE, MANIFEST_FILE),
        "source_url": URL,
        "retrieved_at_utc": retrieved_at,
        "sha256": calculate_sha256(content),
        "rows": rows,
        "notes": (
            "Original HTML snapshot. "
            "Retrieval time recorded at download."
        )
    }])

    MANIFEST_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if MANIFEST_FILE.exists():
        existing = pd.read_csv(MANIFEST_FILE, dtype=str, keep_default_na=False)
        if existing["file"].eq(manifest_key(RAW_FILE, MANIFEST_FILE)).any():
            raise FileExistsError("Manifest already has a record for the Wikipedia snapshot.")
        manifest = pd.concat([existing, manifest], ignore_index=True)

    with tempfile.TemporaryDirectory(dir=MANIFEST_FILE.parent) as stage:
        pending = Path(stage) / MANIFEST_FILE.name
        manifest.to_csv(pending, index=False, encoding=ENCODING)
        pending.replace(MANIFEST_FILE)


def parse_station_tables(content):

    soup = BeautifulSoup(content, "html.parser")
    tables = soup.select("table.wikitable")

    all_stations = []

    expected_columns = {
        "Station",
        "Arabic name",
        "Location",
        "Opened"
    }

    print("\n" + "=" * 60)
    print("WIKIPEDIA DATA EXTRACTION")
    print("=" * 60)

    print(f"Total tables found: {len(tables)}")

    for index, table in enumerate(tables, start=1):

        heading = table.find_previous(
            ["h2", "h3", "h4"]
        )

        section = (
            heading.get_text(" ", strip=True)
            if heading else ""
        )

        line_match = re.search(
            r"\bLine\s+(\d+)\b",
            section
        )

        if not line_match:

            print(f"Skipped table {index}: unknown line")

            continue

        line_name = f"Line {line_match.group(1)}"

        if line_name not in ALLOWED_LINES:

            print(f"Skipped table {index}: {line_name}")

            continue

        df = pd.read_html(
            StringIO(str(table))
        )[0]

        if not expected_columns.issubset(df.columns):

            raise ValueError(
                f"Unexpected columns in table {index}"
            )

        df = df.rename(columns={
            "Station": "station_name_en",
            "Arabic name": "station_name_ar",
            "Location": "location_raw",
            "Opened": "opening_date_raw"
        })

        df["line_name"] = line_name

        df["station_order"] = range(
            1, len(df) + 1
        )

        df["source"] = "Wikipedia"
        df["source_url"] = URL
        df["source_table"] = index

        df["source_row_id"] = [
            f"WIKI-T{index}-R{row:03d}"
            for row in range(1, len(df) + 1)
        ]

        all_stations.append(df)

        print(
            f"{line_name}: {len(df)} records extracted"
        )

    if not all_stations:

        raise ValueError(
            "No station tables extracted."
        )

    stations = pd.concat(
        all_stations,
        ignore_index=True
    )

    if set(stations["line_name"]) != set(ALLOWED_LINES):

        raise ValueError(
            "One or more configured lines are missing."
        )

    return stations


def download_wikipedia():

    http_status = None
    content = None
    event = "download"

    try:

        # Never overwrite the existing raw snapshot.
        if RAW_FILE.exists():

            event = "cache"

            if not MANIFEST_FILE.exists():

                raise FileNotFoundError(
                    "Raw HTML exists but MANIFEST.csv is missing. "
                    "Restore the original manifest before processing."
                )

            content = RAW_FILE.read_bytes()

            manifest = pd.read_csv(MANIFEST_FILE)

            records = manifest[
                manifest["file"] == manifest_key(RAW_FILE, MANIFEST_FILE)
            ]

            if len(records) != 1:

                raise ValueError(
                    "Invalid manifest record."
                )

            if records["sha256"].iloc[0] != calculate_sha256(content):

                raise ValueError(
                    "Raw HTML integrity check failed."
                )

            log_scraping(
                event="cache",
                status="SUCCESS",
                file_size=len(content),
                sha256=calculate_sha256(content),
                message=(
                    "Existing raw HTML verified. "
                    "No HTTP request performed."
                )
            )

            print(
                "Raw HTML already exists. "
                "Using verified cached file."
            )

            return

        if MANIFEST_FILE.exists() and pd.read_csv(MANIFEST_FILE)["file"].eq(
            manifest_key(RAW_FILE, MANIFEST_FILE)
        ).any():

            raise FileExistsError(
                "Manifest exists but raw HTML is missing. "
                "Restore the original raw snapshot."
            )

        email = os.environ.get("SCRAPER_EMAIL")

        if not email:

            raise ValueError(
                "Please set SCRAPER_EMAIL first."
            )

        user_agent = (
            f"CairoTransportAcademicProject/1.0 ({email})"
        )

        headers = {
            "User-Agent": user_agent
        }

        robots = RobotFileParser()

        robots.set_url(
            "https://en.wikipedia.org/robots.txt"
        )

        event = "robots"

        robots_response = requests.get(
            robots.url,
            headers=headers,
            timeout=TIMEOUT
        )

        http_status = robots_response.status_code

        robots_response.raise_for_status()

        robots.parse(
            robots_response.text.splitlines()
        )

        if not robots.can_fetch(user_agent, URL):

            raise PermissionError(
                "Scraping is not permitted."
            )

        log_scraping(
            event="robots",
            status="SUCCESS",
            http_status=http_status,
            message="Scraping permitted by robots.txt."
        )

        time.sleep(max(1, REQUEST_DELAY, robots.crawl_delay(user_agent) or 0))

        event = "download"
        http_status = None

        print("Downloading Wikipedia page...")

        response = requests.get(
            URL,
            headers=headers,
            timeout=TIMEOUT
        )

        http_status = response.status_code

        response.raise_for_status()

        retrieved_at = utc_now()

        content = response.content

        # Verify the downloaded page before saving it.
        stations = parse_station_tables(content)

        RAW_FILE.parent.mkdir(parents=True, exist_ok=True)
        with RAW_FILE.open("xb") as file:

            file.write(content)

        create_manifest(
            content=content,
            retrieved_at=retrieved_at,
            rows=len(stations)
        )

        log_scraping(
            event="download",
            status="SUCCESS",
            http_status=http_status,
            file_size=len(content),
            sha256=calculate_sha256(content),
            message="Raw HTML and manifest saved successfully."
        )

        print("Download successful!")
        print(f"Saved to: {RAW_FILE}")
        print(f"File size: {len(content):,} bytes")
        print(f"Retrieved at UTC: {retrieved_at}")
        print(f"Manifest: {MANIFEST_FILE}")
        print(f"Scrape log: {SCRAPE_LOG}")

    except Exception as error:

        log_scraping(
            event=event,
            status="FAILED",
            http_status=http_status,
            file_size=len(content) if content is not None else None,
            sha256=(
                calculate_sha256(content)
                if content is not None else None
            ),
            message=f"{type(error).__name__}: {error}"
        )

        raise


def extract_stations():

    try:

        if not RAW_FILE.exists():

            raise FileNotFoundError(
                "Raw HTML file is missing."
            )

        content = RAW_FILE.read_bytes()

        stations = parse_station_tables(content)

        OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
        stations.to_csv(
            OUTPUT_FILE,
            index=False,
            encoding=ENCODING
        )

        log_scraping(
            event="extraction",
            status="SUCCESS",
            file_size=len(content),
            sha256=calculate_sha256(content),
            message=(
                f"Extracted {len(stations)} records "
                f"and {len(stations.columns)} columns."
            )
        )

        print("\n" + "=" * 60)
        print("EXTRACTION SUCCESSFUL")
        print("=" * 60)

        print(f"Total records: {len(stations)}")

        print(
            f"Total columns: {len(stations.columns)}"
        )

        print("\nRecords per line:")

        print(
            stations["line_name"]
            .value_counts()
            .sort_index()
        )

        print(f"\nSaved to: {OUTPUT_FILE}")

        print("\nFirst 5 records:")

        print(
            stations.head().to_string(index=False)
        )

        return stations

    except Exception as error:

        log_scraping(
            event="extraction",
            status="FAILED",
            message=f"{type(error).__name__}: {error}"
        )

        raise


if __name__ == "__main__":

    download_wikipedia()

    extract_stations()
