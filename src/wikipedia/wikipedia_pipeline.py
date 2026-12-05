from ..raw_integrity import manifest_key

import argparse
import time
import hashlib
import logging

import pandas as pd

from .settings import CONFIG, get_path

from .scraping import (
    download_wikipedia,
    extract_stations
)

from .clean_wikipedia import clean_dataset
from .profile_wikipedia import profile_dataset
from .document_wikipedia import document_source
from .validate_wikipedia import validate_dataset
from .create_data_dictionary import create_data_dictionary


RAW_FILE = get_path("raw_html")
MANIFEST_FILE = get_path("manifest")
LOG_FILE = get_path("log_file")

LOG_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)

logging.Formatter.converter = time.gmtime

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s UTC | %(levelname)s | %(message)s",
    handlers=[
        logging.FileHandler(
            LOG_FILE,
            encoding="utf-8",
            mode="w"
        ),
        logging.StreamHandler()
    ]
)

logger = logging.getLogger("WikipediaPipeline")


def verify_raw_data():

    if not RAW_FILE.exists():

        raise FileNotFoundError(
            "Raw HTML is missing."
        )

    if not MANIFEST_FILE.exists():

        raise FileNotFoundError(
            "Manifest is missing."
        )

    manifest = pd.read_csv(MANIFEST_FILE)

    records = manifest[
        manifest["file"] == manifest_key(RAW_FILE, MANIFEST_FILE)
    ]

    if len(records) != 1:

        raise ValueError(
            "Invalid manifest record."
        )

    expected_hash = records["sha256"].iloc[0]

    actual_hash = hashlib.sha256(
        RAW_FILE.read_bytes()
    ).hexdigest()

    if expected_hash != actual_hash:

        raise ValueError(
            "Raw HTML integrity check failed."
        )

    logger.info(
        "Raw HTML integrity: PASSED"
    )

    return actual_hash


def run_stage(name, function):

    logger.info("Starting: %s", name)

    start = time.perf_counter()

    result = function()

    elapsed = (
        time.perf_counter() - start
    )

    logger.info(
        "Completed: %s | %.2f seconds",
        name,
        elapsed
    )

    return result


def run_pipeline(allow_download=False):

    start = time.perf_counter()

    logger.info("=" * 60)

    logger.info(
        "WIKIPEDIA DATA WRANGLING PIPELINE"
    )

    logger.info(
        "Project: %s",
        CONFIG["project"]["name"]
    )

    logger.info(
        "Mode: %s",
        "collection enabled"
        if allow_download
        else "offline"
    )

    try:

        if (
            not RAW_FILE.exists()
            and not allow_download
        ):

            raise FileNotFoundError(
                "Raw HTML is missing. "
                "Use --download for first-time collection."
            )

        run_stage(
            "Source Collection or Cache Verification",
            download_wikipedia
        )

        original_hash = verify_raw_data()

        stages = [

            (
                "Data Extraction",
                extract_stations
            ),

            (
                "Initial Cleaning",
                clean_dataset
            ),

            (
                "Data Profiling",
                profile_dataset
            ),

            (
                "Source Documentation",
                document_source
            ),

            (
                "Advanced Validation",
                validate_dataset
            ),

            (
                "Data Dictionary",
                create_data_dictionary
            )

        ]

        for name, function in stages:

            run_stage(
                name,
                function
            )

        df = pd.read_csv(
            get_path("cleaned_csv")
        )

        final_hash = verify_raw_data()

        if original_hash != final_hash:

            raise ValueError(
                "Raw HTML was modified."
            )

        unique_stations = (
            df["station_key"].nunique()
        )

        shared_stations = (
            df.groupby("station_key")["line_name"]
            .nunique()
            .gt(1)
            .sum()
        )

        validation_report = pd.read_csv(
            get_path("reports")
            / "wikipedia_validation_report.csv"
        )

        passed = (
            validation_report["status"]
            .eq("PASSED")
            .sum()
        )

        elapsed = (
            time.perf_counter() - start
        )

        logger.info("=" * 60)

        logger.info(
            "PIPELINE COMPLETED SUCCESSFULLY"
        )

        logger.info(
            "Execution time: %.2f seconds",
            elapsed
        )

        logger.info(
            "Records: %s",
            len(df)
        )

        logger.info(
            "Columns: %s",
            len(df.columns)
        )

        logger.info(
            "Unique station keys: %s",
            unique_stations
        )

        logger.info(
            "Shared stations: %s",
            shared_stations
        )

        logger.info(
            "Validation checks: %s/%s",
            passed,
            len(validation_report)
        )

        logger.info(
            "Raw data preserved: YES"
        )

        logger.info(
            "Validation: PASSED"
        )

        logger.info(
            "Dataset ready for integration."
        )

        return df

    except Exception:

        logger.exception(
            "Pipeline execution failed."
        )

        raise


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Wikipedia Data Wrangling Pipeline"
    )

    parser.add_argument(
        "--download",
        action="store_true",
        help=(
            "Allow first-time source collection "
            "when no raw snapshot exists."
        )
    )

    args = parser.parse_args()

    run_pipeline(
        allow_download=args.download
    )
