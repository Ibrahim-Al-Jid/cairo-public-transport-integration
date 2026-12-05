"""The Phase 4 pipeline end to end: outputs, checks and raw integrity."""
import pandas as pd
import pytest

from src.cairo_conventions import CSV_ENCODING, PROJECT_ROOT
from src.cleaning import CLEAN_DIR, MATCHING, REPORTS, SOURCES
from src.cleaning_pipeline import CLEANED_FILES, REVIEW_COLUMNS, run
from src.phase1 import verify

REQUIRED_REVIEW_COLUMNS = [
    "source_a", "source_b", "record_id_a", "record_id_b", "station_name_a",
    "station_name_b", "normalized_name_a", "normalized_name_b",
    "name_similarity_score", "distance_m", "station_type_a", "station_type_b",
    "line_a", "line_b", "match_status", "decision_reason",
]


@pytest.fixture(scope="module")
def result():
    return run(write=False)


def test_every_check_passes(result):
    assert result["checks"]["passed"].all()


def test_review_file_has_the_columns_the_brief_asks_for(result):
    assert list(result["review"].columns)[: len(REVIEW_COLUMNS)] == REVIEW_COLUMNS
    assert set(REQUIRED_REVIEW_COLUMNS) <= set(result["review"].columns)
    assert set(result["review"]["match_status"]) <= {"accepted", "needs_review", "rejected"}


def test_accepted_matches_respect_the_distance_limit(result):
    accepted = result["matches"]
    assert not accepted.empty
    assert pd.to_numeric(accepted["distance_m"]).lt(MATCHING["max_distance_m"]).all()
    assert (accepted["name_similarity_score"] >= MATCHING["name_similarity_min"]).all()


def test_every_record_has_a_status_and_a_group(result):
    mapping = result["mapping"]
    assert len(mapping) == sum(len(item.records) for item in result["cleaned"].values())
    assert mapping["match_entity_id"].ne("").all()
    assert mapping["match_group_id"].ne("").all()
    assert set(mapping["source"]) == set(SOURCES)


def test_source_ids_and_lines_survive_the_phase(result):
    for source in SOURCES:
        records = result["cleaned"][source].records
        assert records["source_record_id"].is_unique
        assert records["line"].notna().all()


def test_raw_snapshots_are_untouched_by_a_run(result):
    for source in SOURCES:
        assert verify(source.lower())["sha256"]


def test_the_committed_outputs_exist_with_the_expected_files():
    for name in CLEANED_FILES.values():
        assert (CLEAN_DIR / name).exists()
    for name in ("station_matches.csv", "station_record_mapping.csv", "unmatched_stations.csv"):
        assert (CLEAN_DIR / name).exists()
    for name in ("rejected_records.csv",):
        assert (PROJECT_ROOT / "data/rejected" / name).exists()
    for name in ("station_match_review.csv", "duplicate_review.csv", "cleaning_statistics.csv",
                 "cleaning_changelog.csv", "cleaning_report.md", "missing_value_policy.md"):
        assert (REPORTS / name).exists()


def test_the_changelog_keeps_the_phase_one_rows():
    changelog = pd.read_csv(REPORTS / "cleaning_changelog.csv", encoding=CSV_ENCODING,
                            keep_default_na=False)
    assert (changelog["step"] == "initial processing").sum() >= 5
    assert changelog["step"].str.startswith("person 4").any()
    assert changelog["reject_reason" if "reject_reason" in changelog.columns else "rule"].notna().all()
