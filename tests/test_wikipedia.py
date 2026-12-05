
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch, Mock

import pandas as pd
import requests


BASE_DIR = Path(__file__).resolve().parent.parent

from src.wikipedia import scraping

from src.wikipedia.clean_wikipedia import (
    clean_text,
    normalize_arabic,
    normalize_english,
    normalize_opening_date,
    convert_coordinates,
    create_station_key
)

from src.wikipedia.validate_wikipedia import (
    independently_convert_dms
)


# ============================================================
# TEST FIXTURES
# ============================================================

def make_table(line, rows):

    return f"""
    <h2>{line}</h2>

    <table class="wikitable">

        <tr>
            <th>Station</th>
            <th>Arabic name</th>
            <th>Location</th>
            <th>Opened</th>
        </tr>

        {rows}

    </table>
    """


def make_row(name, arabic, year="1987"):

    return f"""
    <tr>
        <td>{name}</td>
        <td>{arabic}</td>
        <td>30°02′40″N 31°14′8″E</td>
        <td>{year}</td>
    </tr>
    """


def make_sample_html(
    line1_rows=None,
    include_line4=False,
    include_line3=True
):

    if line1_rows is None:

        line1_rows = make_row(
            "Sadat",
            "السادات"
        )

    html = make_table(
        "Line 1",
        line1_rows
    )

    html += make_table(
        "Line 2",
        make_row("Sadat", "السادات")
    )

    if include_line3:

        html += make_table(
            "Line 3",
            make_row("Nasser", "ناصر")
        )

    if include_line4:

        html += make_table(
            "Line 4",
            make_row("Future Station", "محطة مستقبلية")
        )

    return (
        "<html><body>"
        + html
        + "</body></html>"
    ).encode("utf-8")


# ============================================================
# GROUP 1: TEXT CLEANING AND NORMALIZATION
# 12 TESTS
# ============================================================

class TestTextNormalization(unittest.TestCase):

    def test_01_remove_references(self):

        self.assertEqual(
            clean_text("Omm El-Masryeen[c]"),
            "Omm El-Masryeen"
        )

    def test_02_remove_extra_spaces(self):

        self.assertEqual(
            clean_text("  Cairo   University  "),
            "Cairo University"
        )

    def test_03_missing_text(self):

        self.assertTrue(
            pd.isna(clean_text(None))
        )

    def test_04_empty_text(self):

        self.assertTrue(
            pd.isna(clean_text("   "))
        )

    def test_05_arabic_alef_normalization(self):

        self.assertEqual(
            normalize_arabic("أم المصريين"),
            "ام المصريين"
        )

    def test_06_arabic_diacritics(self):

        self.assertEqual(
            normalize_arabic("حُلْوَان"),
            "حلوان"
        )

    def test_07_arabic_yaa_normalization(self):

        self.assertEqual(
            normalize_arabic("مصطفى"),
            "مصطفي"
        )

    def test_08_arabic_taa_marbuta(self):

        self.assertEqual(
            normalize_arabic("جامعة القاهرة"),
            "جامعه القاهره"
        )

    def test_09_arabic_tatweel(self):

        self.assertEqual(
            normalize_arabic("حـلوان"),
            "حلوان"
        )

    def test_10_english_case_and_suffix(self):

        self.assertEqual(
            normalize_english(
                "Capital University metro station"
            ),
            "capital university"
        )

        self.assertEqual(
            normalize_english("Giza station"),
            "giza"
        )

    def test_11_english_punctuation(self):

        self.assertEqual(
            normalize_english("El-Zahraa'"),
            "al zahraa"
        )

    def test_12_english_spelling(self):

        self.assertEqual(
            normalize_english("Road El-Farag"),
            "road al farag"
        )

        self.assertEqual(
            normalize_english("Rod al-Farag Corridor"),
            "road al farag corridor"
        )

        self.assertNotEqual(
            normalize_english("Road El-Farag"),
            normalize_english("Rod al-Farag Corridor")
        )


# ============================================================
# GROUP 2: OPENING DATES
# 8 TESTS
# ============================================================

class TestOpeningDates(unittest.TestCase):

    def test_13_year_precision(self):

        self.assertEqual(
            normalize_opening_date("1987"),
            ("1987", "year")
        )

    def test_14_month_precision(self):

        self.assertEqual(
            normalize_opening_date("Apr 1989"),
            ("1989-04", "month")
        )

    def test_15_day_precision(self):

        self.assertEqual(
            normalize_opening_date("1 Oct 1996"),
            ("1996-10-01", "day")
        )

    def test_16_full_month_name(self):

        self.assertEqual(
            normalize_opening_date("September 1998"),
            ("1998-09", "month")
        )

    def test_17_valid_leap_year(self):

        self.assertEqual(
            normalize_opening_date("29 Feb 2020"),
            ("2020-02-29", "day")
        )

    def test_18_invalid_calendar_date(self):

        date, precision = normalize_opening_date(
            "31 Feb 2020"
        )

        self.assertTrue(
            pd.isna(date)
        )

        self.assertEqual(
            precision,
            "invalid"
        )

    def test_19_missing_date(self):

        date, precision = normalize_opening_date(
            None
        )

        self.assertTrue(
            pd.isna(date)
        )

        self.assertEqual(
            precision,
            "missing"
        )

    def test_20_date_with_reference(self):

        self.assertEqual(
            normalize_opening_date("1987[a]"),
            ("1987", "year")
        )


# ============================================================
# GROUP 3: COORDINATE CONVERSION
# 7 TESTS
# ============================================================

class TestCoordinates(unittest.TestCase):

    def test_21_valid_coordinates(self):

        lat, lon, status = convert_coordinates(
            "29°50′56″N 31°20′3″E"
        )

        self.assertAlmostEqual(
            lat,
            29.848889,
            places=6
        )

        self.assertAlmostEqual(
            lon,
            31.334167,
            places=6
        )

        self.assertEqual(
            status,
            "Valid"
        )

    def test_22_missing_coordinates(self):

        lat, lon, status = convert_coordinates(
            None
        )

        self.assertIsNone(lat)
        self.assertIsNone(lon)

        self.assertEqual(
            status,
            "Missing"
        )

    def test_23_invalid_coordinate_format(self):

        lat, lon, status = convert_coordinates(
            "Invalid coordinates"
        )

        self.assertIsNone(lat)
        self.assertIsNone(lon)

        self.assertEqual(
            status,
            "Invalid format"
        )

    def test_24_invalid_dms_minutes(self):

        lat, lon, status = convert_coordinates(
            "29°75′56″N 31°20′3″E"
        )

        self.assertIsNone(lat)
        self.assertIsNone(lon)

        self.assertEqual(
            status,
            "Invalid DMS values"
        )

    def test_25_invalid_dms_seconds(self):

        lat, lon, status = convert_coordinates(
            "29°50′75″N 31°20′3″E"
        )

        self.assertIsNone(lat)
        self.assertIsNone(lon)

        self.assertEqual(
            status,
            "Invalid DMS values"
        )

    def test_26_negative_coordinates(self):

        lat, lon, status = convert_coordinates(
            "30°0′0″S 31°0′0″W"
        )

        self.assertEqual(lat, -30)
        self.assertEqual(lon, -31)

        self.assertEqual(
            status,
            "Valid"
        )

    def test_27_independent_dms_verification(self):

        value = "29°50′56″N 31°20′3″E"

        lat, lon, status = convert_coordinates(
            value
        )

        independent_lat, independent_lon = (
            independently_convert_dms(value)
        )

        self.assertEqual(
            status,
            "Valid"
        )

        self.assertAlmostEqual(
            lat,
            independent_lat,
            places=7
        )

        self.assertAlmostEqual(
            lon,
            independent_lon,
            places=7
        )


# ============================================================
# GROUP 4: STATION IDENTIFIERS
# 5 TESTS
# ============================================================

class TestStationKeys(unittest.TestCase):

    def setUp(self):

        self.station = {

            "station_name_en": "Sadat",

            "station_name_ar": "السادات",

            "latitude": 30.04444444,

            "longitude": 31.23555556,

            "coordinate_status": "Valid",

            "line_name": "Line 1",

            "source_row_id": "WIKI-T1-R019"

        }

    def test_28_deterministic_station_key(self):

        first = create_station_key(
            self.station
        )

        second = create_station_key(
            self.station
        )

        self.assertEqual(
            first,
            second
        )

        self.assertTrue(
            first.startswith("WIKI-ST-")
        )

    def test_29_shared_station_same_key(self):

        second = self.station.copy()

        second["line_name"] = "Line 2"

        second["source_row_id"] = (
            "WIKI-T2-R010"
        )

        self.assertEqual(
            create_station_key(self.station),
            create_station_key(second)
        )

    def test_30_different_coordinates_different_key(self):

        second = self.station.copy()

        second["latitude"] = 30.12345678

        self.assertNotEqual(
            create_station_key(self.station),
            create_station_key(second)
        )

    def test_31_different_names_different_key(self):

        second = self.station.copy()

        second["station_name_en"] = "Nasser"

        second["station_name_ar"] = "ناصر"

        self.assertNotEqual(
            create_station_key(self.station),
            create_station_key(second)
        )

    def test_32_unresolved_records_keep_separate_keys(self):

        first = self.station.copy()

        first["latitude"] = None

        first["coordinate_status"] = "Missing"

        second = first.copy()

        second["source_row_id"] = (
            "WIKI-T2-R010"
        )

        self.assertNotEqual(
            create_station_key(first),
            create_station_key(second)
        )


# ============================================================
# GROUP 5: HTML EXTRACTION
# 6 TESTS
# ============================================================

class TestHTMLExtraction(unittest.TestCase):

    def test_33_extract_three_lines(self):

        df = scraping.parse_station_tables(
            make_sample_html()
        )

        self.assertEqual(
            len(df),
            3
        )

        self.assertEqual(
            set(df["line_name"]),
            {
                "Line 1",
                "Line 2",
                "Line 3"
            }
        )

    def test_34_extraction_schema(self):

        df = scraping.parse_station_tables(
            make_sample_html()
        )

        expected = [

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

        self.assertEqual(
            list(df.columns),
            expected
        )

    def test_35_exclude_future_line(self):

        df = scraping.parse_station_tables(
            make_sample_html(
                include_line4=True
            )
        )

        self.assertNotIn(
            "Line 4",
            df["line_name"].tolist()
        )

        self.assertEqual(
            len(df),
            3
        )

    def test_36_unique_ids_and_station_order(self):

        rows = make_row(
            "Helwan",
            "حلوان"
        )

        rows += make_row(
            "Ain Helwan",
            "عين حلوان"
        )

        df = scraping.parse_station_tables(
            make_sample_html(
                line1_rows=rows
            )
        )

        line1 = df[
            df["line_name"] == "Line 1"
        ]

        self.assertEqual(
            line1["station_order"].tolist(),
            [1, 2]
        )

        self.assertTrue(
            df["source_row_id"].is_unique
        )

    def test_37_merged_cells_in_real_extractor(self):

        rows = """
        <tr>
            <td rowspan="2">Sadat</td>
            <td rowspan="2">السادات</td>
            <td>30°02′40″N 31°14′8″E</td>
            <td>1987</td>
        </tr>
        <tr>
            <td>30°02′40″N 31°14′8″E</td>
            <td>1996</td>
        </tr>
        <tr>
            <td colspan="2">Test</td>
            <td>30°02′40″N 31°14′8″E</td>
            <td>2000</td>
        </tr>
        """

        df = scraping.parse_station_tables(
            make_sample_html(
                line1_rows=rows
            )
        )

        line1 = df[
            df["line_name"] == "Line 1"
        ]

        self.assertEqual(
            len(line1),
            3
        )

        self.assertEqual(
            line1["station_name_en"].tolist(),
            ["Sadat", "Sadat", "Test"]
        )

        self.assertEqual(
            line1["station_name_ar"].tolist(),
            ["السادات", "السادات", "Test"]
        )

        self.assertEqual(
            line1["line_name"].tolist(),
            ["Line 1", "Line 1", "Line 1"]
        )

    def test_38_missing_required_line(self):

        with self.assertRaises(ValueError):

            scraping.parse_station_tables(
                make_sample_html(
                    include_line3=False
                )
            )


# ============================================================
# GROUP 6: MANIFEST, DOWNLOAD AND SCRAPING LOG
# 6 TESTS
# ============================================================

class TestScrapingAndManifest(unittest.TestCase):

    def setUp(self):

        self.temp_dir = tempfile.TemporaryDirectory()

        self.addCleanup(
            self.temp_dir.cleanup
        )

        self.root = Path(
            self.temp_dir.name
        )

        self.raw_file = (
            self.root / "wikipedia_raw.html"
        )

        self.manifest_file = (
            self.root / "MANIFEST.csv"
        )

        self.log_file = (
            self.root / "scrape_log.csv"
        )

        self.content = make_sample_html()

        self.patcher = patch.multiple(
            scraping,
            RAW_FILE=self.raw_file,
            MANIFEST_FILE=self.manifest_file,
            SCRAPE_LOG=self.log_file
        )

        self.patcher.start()

        self.addCleanup(
            self.patcher.stop
        )

    def create_cached_source(self):

        self.raw_file.write_bytes(
            self.content
        )

        scraping.create_manifest(
            content=self.content,
            retrieved_at="2026-12-04T12:00:00+00:00",
            rows=3
        )

    def make_response(
        self,
        content=b"",
        text="",
        status=200
    ):

        response = Mock()

        response.content = content

        response.text = text

        response.status_code = status

        if status >= 400:

            response.raise_for_status.side_effect = (
                requests.HTTPError(
                    f"HTTP {status}"
                )
            )

        return response

    def test_39_verified_cache_no_http_request(self):

        self.create_cached_source()

        original_manifest = (
            self.manifest_file.read_bytes()
        )

        with patch.object(
            scraping.requests,
            "get"
        ) as mocked_get:

            scraping.download_wikipedia()

            mocked_get.assert_not_called()

        self.assertEqual(
            self.raw_file.read_bytes(),
            self.content
        )

        self.assertEqual(
            self.manifest_file.read_bytes(),
            original_manifest
        )

        log = pd.read_csv(
            self.log_file
        )

        self.assertEqual(
            log.iloc[-1]["event"],
            "cache"
        )

        self.assertEqual(
            log.iloc[-1]["status"],
            "SUCCESS"
        )

    def test_40_missing_manifest_fails(self):

        self.raw_file.write_bytes(
            self.content
        )

        with self.assertRaises(FileNotFoundError):

            scraping.download_wikipedia()

        self.assertFalse(
            self.manifest_file.exists()
        )

    def test_41_modified_raw_hash_fails(self):

        self.create_cached_source()

        self.raw_file.write_bytes(
            self.content + b"modified"
        )

        with self.assertRaises(ValueError):

            scraping.download_wikipedia()

        log = pd.read_csv(
            self.log_file
        )

        self.assertEqual(
            log.iloc[-1]["status"],
            "FAILED"
        )

    def test_42_new_download_creates_manifest(self):

        robots = self.make_response(
            text="User-agent: *\nDisallow:"
        )

        page = self.make_response(
            content=self.content
        )

        with patch.dict(
            os.environ,
            {"SCRAPER_EMAIL": "student@example.com"}
        ):

            with patch.object(
                scraping.requests,
                "get",
                side_effect=[robots, page]
            ) as mocked_get:

                with patch.object(
                    scraping.time,
                    "sleep"
                ):

                    scraping.download_wikipedia()

        self.assertEqual(
            mocked_get.call_count,
            2
        )

        self.assertEqual(
            self.raw_file.read_bytes(),
            self.content
        )

        manifest = pd.read_csv(
            self.manifest_file
        )

        expected_hash = hashlib.sha256(
            self.content
        ).hexdigest()

        self.assertEqual(
            manifest.iloc[0]["sha256"],
            expected_hash
        )

        self.assertEqual(
            manifest.iloc[0]["rows"],
            3
        )

        self.assertTrue(
            pd.notna(
                pd.to_datetime(
                    manifest.iloc[0]["retrieved_at_utc"],
                    utc=True
                )
            )
        )

        log = pd.read_csv(
            self.log_file
        )

        self.assertEqual(
            log.iloc[-1]["status"],
            "SUCCESS"
        )

        self.assertEqual(
            log.iloc[-1]["http_status"],
            200
        )

    def test_43_failed_http_request_logged(self):

        robots = self.make_response(
            text="User-agent: *\nDisallow:"
        )

        failed_page = self.make_response(
            status=503
        )

        with patch.dict(
            os.environ,
            {"SCRAPER_EMAIL": "student@example.com"}
        ):

            with patch.object(
                scraping.requests,
                "get",
                side_effect=[
                    robots,
                    failed_page
                ]
            ):

                with patch.object(
                    scraping.time,
                    "sleep"
                ):

                    with self.assertRaises(
                        requests.HTTPError
                    ):

                        scraping.download_wikipedia()

        self.assertFalse(
            self.raw_file.exists()
        )

        self.assertFalse(
            self.manifest_file.exists()
        )

        log = pd.read_csv(
            self.log_file
        )

        self.assertEqual(
            log.iloc[-1]["status"],
            "FAILED"
        )

        self.assertEqual(
            log.iloc[-1]["http_status"],
            503
        )

    def test_44_robots_denied_stops_download(self):

        robots = self.make_response(
            text="User-agent: *\nDisallow: /"
        )

        with patch.dict(
            os.environ,
            {"SCRAPER_EMAIL": "student@example.com"}
        ):

            with patch.object(
                scraping.requests,
                "get",
                return_value=robots
            ) as mocked_get:

                with self.assertRaises(
                    PermissionError
                ):

                    scraping.download_wikipedia()

        self.assertEqual(
            mocked_get.call_count,
            1
        )

        self.assertFalse(
            self.raw_file.exists()
        )

        self.assertFalse(
            self.manifest_file.exists()
        )


# ============================================================
# GROUP 7: VALIDATION AND PIPELINE INTEGRATION
# 5 TESTS
# ============================================================

class TestPipelineIntegration(unittest.TestCase):

    @classmethod
    def setUpClass(cls):

        cls.temp_dir = (
            tempfile.TemporaryDirectory()
        )

        cls.addClassCleanup(
            cls.temp_dir.cleanup
        )

        cls.project = Path(
            cls.temp_dir.name
        )

        shutil.copytree(
            BASE_DIR / "src",
            cls.project / "src",
            ignore=shutil.ignore_patterns(
                "__pycache__",
                "*.pyc"
            )
        )

        shutil.copy2(
            BASE_DIR / "config.yaml",
            cls.project / "config.yaml"
        )

        shutil.copytree(
            BASE_DIR / "data" / "raw",
            cls.project / "data" / "raw"
        )

        # No interim CSV or reports are copied.
        # The pipeline must regenerate them.

        cls.raw_file = (
            cls.project
            / "data/raw/wikipedia/wikipedia_raw.html"
        )

        cls.original_raw = (
            cls.raw_file.read_bytes()
        )

        cls.first_run = subprocess.run(

            [
                sys.executable,
                "-m",
                "src.wikipedia.wikipedia_pipeline"
            ],

            cwd=cls.project,

            capture_output=True,

            text=True,

            encoding="utf-8",

            errors="replace",

            env={
                **os.environ,
                "PYTHONIOENCODING": "utf-8"
            },

            timeout=60

        )

        if cls.first_run.returncode != 0:

            raise RuntimeError(
                cls.first_run.stdout
                + cls.first_run.stderr
            )

        cls.cleaned_file = (
            cls.project
            / "data/interim/wikipedia/wikipedia_cleaned.csv"
        )

        cls.original_cleaned = (
            cls.cleaned_file.read_bytes()
        )

        cls.report_file = (
            cls.project
            / "reports/wikipedia/wikipedia_validation_report.csv"
        )

    def run_script(self, script):

        return subprocess.run(

            [
                sys.executable,
                "-m",
                script
            ],

            cwd=self.project,

            capture_output=True,

            text=True,

            encoding="utf-8",

            errors="replace",

            env={
                **os.environ,
                "PYTHONIOENCODING": "utf-8"
            },

            timeout=60

        )

    def validate_modified_data(
        self,
        column,
        value,
        expected_failed_check
    ):

        self.addCleanup(
            self.cleaned_file.write_bytes,
            self.original_cleaned
        )

        df = pd.read_csv(
            self.cleaned_file,
            dtype={
                "opening_date": "string"
            }
        )

        df.loc[0, column] = value

        df.to_csv(
            self.cleaned_file,
            index=False,
            encoding="utf-8-sig"
        )

        result = self.run_script(
            "src.wikipedia.validate_wikipedia"
        )

        self.assertNotEqual(
            result.returncode,
            0
        )

        report = pd.read_csv(
            self.report_file
        )

        failed_checks = report.loc[
            report["status"] == "FAILED",
            "check"
        ].tolist()

        self.assertIn(
            expected_failed_check,
            failed_checks
        )

    def test_45_pipeline_from_raw_succeeds(self):

        self.assertEqual(
            self.first_run.returncode,
            0
        )

        df = pd.read_csv(
            self.cleaned_file
        )

        self.assertEqual(
            df.shape,
            (89, 18)
        )

        self.assertEqual(
            df["station_key"].nunique(),
            84
        )

        self.assertEqual(
            self.raw_file.read_bytes(),
            self.original_raw
        )

        report = pd.read_csv(
            self.report_file
        )

        self.assertEqual(
            len(report),
            21
        )

        self.assertTrue(
            report["status"].eq("PASSED").all()
        )

    def test_46_validation_detects_modified_name(self):

        self.validate_modified_data(

            column="station_name_en",

            value="Incorrect Station Name",

            expected_failed_check=(
                "Cleaned names match source names"
            )

        )

    def test_47_validation_detects_modified_date(self):

        self.validate_modified_data(

            column="opening_date",

            value="1900",

            expected_failed_check=(
                "Valid opening dates and precision"
            )

        )

    def test_48_validation_detects_invalid_coordinates(self):

        self.validate_modified_data(

            column="latitude",

            value=0.0,

            expected_failed_check=(
                "Coordinates within Greater Cairo bounding box"
            )

        )

    def test_49_pipeline_rejects_modified_raw(self):

        self.addCleanup(
            self.raw_file.write_bytes,
            self.original_raw
        )

        self.raw_file.write_bytes(
            self.original_raw + b"\nmodified"
        )

        result = self.run_script(
            "src.wikipedia.wikipedia_pipeline"
        )

        self.assertNotEqual(
            result.returncode,
            0
        )

        output = (
            result.stdout
            + result.stderr
        )

        self.assertIn(
            "Raw HTML integrity check failed",
            output
        )


    # --------------------------------------------------------
    # Shared team conventions (same module in the OSM part)
    # --------------------------------------------------------

    def test_50_shared_arabic_normalization(self):

        from src import cairo_conventions as cc

        self.assertEqual(
            cc.normalize_arabic("محطة مترو ألف مسكن"),
            cc.normalize_arabic("ألف مسكن")
        )

        self.assertEqual(
            cc.normalize_arabic("الطريق الدائري"),
            cc.normalize_arabic("الطريق الدايري")
        )

        # prefix only: a word inside the name is kept
        self.assertEqual(
            cc.normalize_arabic("جامعة مترو"),
            "جامعه مترو"
        )

        self.assertEqual(
            normalize_arabic("محطة مترو ألف مسكن"),
            "الف مسكن"
        )

    def test_51_line_mapping_and_match_key(self):

        from src import cairo_conventions as cc

        self.assertEqual(
            cc.line_from_osm_line_id("subway:ref:3"),
            "Line 3"
        )

        self.assertEqual(
            cc.line_from_name("Line 3"),
            "Line 3"
        )

        self.assertIsNone(
            cc.line_from_osm_line_id("monorail:name:minimetro")
        )

        self.assertEqual(
            cc.make_match_key("Line 3", "ناصر"),
            "Line 3|ناصر"
        )

        self.assertIsNone(
            cc.make_match_key("Line 3", None)
        )

    def test_52_config_bbox_is_team_bbox(self):

        from src import cairo_conventions as cc
        from src.wikipedia.settings import CONFIG

        self.assertEqual(
            CONFIG["validation"]["cairo_bbox"],
            cc.TEAM_BBOX
        )

    def test_53_shared_view_columns(self):

        from src import cairo_conventions as cc

        view = pd.read_csv(
            BASE_DIR / "data/interim/wikipedia/wikipedia_shared_view.csv",
            encoding="utf-8-sig"
        )

        self.assertEqual(
            list(view.columns[:len(cc.SHARED_COLUMNS)]),
            cc.SHARED_COLUMNS
        )

        self.assertEqual(len(view), 89)

        self.assertTrue(
            view["match_key"].notna().all()
        )


# ============================================================
# RUN TESTS
# ============================================================

if __name__ == "__main__":

    unittest.main(
        verbosity=2
    )
