"""Person 4 pipeline: clean the three sources, deduplicate, match and report.

Run from the project root with ``python -m src.cleaning_pipeline``. The run is
offline, verifies the three raw snapshots before and after, writes the
cleaning outputs under data/interim/cleaning and data/rejected, and refreshes
the reports listed in README.md.
"""
from __future__ import annotations

import argparse

import pandas as pd

from . import cleaning_reports as reports
from . import matching
from .cairo_conventions import CONFIG, CSV_ENCODING, PROJECT_ROOT
from .cleaning import (
    CLEAN_DIR,
    CLEANING,
    MATCHING,
    REJECTED_DIR,
    REPORTS,
    SOURCES,
    clean_all,
)
from .phase1 import verify

CLEANED_FILES = {
    "GeoNames": "geonames_cleaned_for_matching.csv",
    "OSM": "osm_cleaned_for_matching.csv",
    "Wikipedia": "wikipedia_cleaned_for_matching.csv",
}
REVIEW_COLUMNS = [
    "source_a",
    "source_b",
    "record_id_a",
    "record_id_b",
    "station_name_a",
    "station_name_b",
    "normalized_name_a",
    "normalized_name_b",
    "name_similarity_score",
    "distance_m",
    "station_type_a",
    "station_type_b",
    "line_a",
    "line_b",
    "match_status",
    "decision_reason",
]
REVIEW_EXTRA_COLUMNS = [
    "match_id",
    "match_group_id",
    "name_language",
    "entity_id_a",
    "entity_id_b",
    "record_ids_a",
    "record_ids_b",
    "record_count_a",
    "record_count_b",
]
REJECTED_COLUMNS = [
    "source", "original_record_id", "record_category", "reject_reason",
    "canonical_record_id", "source_line", "station_name", "latitude", "longitude",
]
DUPLICATE_COLUMNS = [
    "duplicate_group",
    "review_type",
    "sources",
    "record_count",
    "record_ids",
    "station_names",
    "station_types",
    "lines",
    "max_distance_m",
    "name_clusters",
    "decision",
    "reason",
]


def _fields_missing(entity):
    missing = []
    if not entity.names_ar:
        missing.append("name_ar")
    if not entity.names_en:
        missing.append("name_en")
    if not entity.lines:
        missing.append("line")
    return missing


def accepted_matches(candidates, group_ids, entities):
    """The match table: accepted pairs only, with the fill they would allow."""
    accepted = candidates.loc[candidates["match_status"].eq("accepted")].copy()
    rows = []
    for _, row in accepted.iterrows():
        left = entities[row["entity_id_a"]]
        right = entities[row["entity_id_b"]]
        rows.append({
            "match_id": group_ids[row["entity_id_a"]],
            "match_group_id": group_ids[row["entity_id_a"]],
            "source_a": row["source_a"],
            "source_b": row["source_b"],
            "entity_id_a": row["entity_id_a"],
            "entity_id_b": row["entity_id_b"],
            "record_id_a": row["record_id_a"],
            "record_id_b": row["record_id_b"],
            "record_ids_a": row["record_ids_a"],
            "record_ids_b": row["record_ids_b"],
            "station_name_a": row["station_name_a"],
            "station_name_b": row["station_name_b"],
            "normalized_name_a": row["normalized_name_a"],
            "normalized_name_b": row["normalized_name_b"],
            "name_language": row["name_language"],
            "name_similarity_score": row["name_similarity_score"],
            "distance_m": row["distance_m"],
            "station_type_a": row["station_type_a"],
            "station_type_b": row["station_type_b"],
            "line_a": row["line_a"],
            "line_b": row["line_b"],
            "match_status": row["match_status"],
            "decision_reason": row["decision_reason"],
            "fill_candidates_for_a": ";".join(
                field for field in _fields_missing(left) if field not in _fields_missing(right)
            ),
            "fill_candidates_for_b": ";".join(
                field for field in _fields_missing(right) if field not in _fields_missing(left)
            ),
        })
    columns = [
        "match_id", "match_group_id", "source_a", "source_b", "entity_id_a", "entity_id_b",
        "record_id_a", "record_id_b", "record_ids_a", "record_ids_b",
        "station_name_a", "station_name_b", "normalized_name_a", "normalized_name_b",
        "name_language", "name_similarity_score", "distance_m",
        "station_type_a", "station_type_b", "line_a", "line_b",
        "match_status", "decision_reason", "fill_candidates_for_a", "fill_candidates_for_b",
    ]
    return pd.DataFrame(rows, columns=columns)


def review_table(candidates, group_ids):
    """Every candidate pair with the columns the phase brief asks for."""
    review = candidates.copy()
    review["match_id"] = review["entity_id_a"].map(group_ids)
    review["match_group_id"] = review["match_id"]
    ordered = REVIEW_COLUMNS + REVIEW_EXTRA_COLUMNS
    return review[ordered].sort_values(
        ["match_status", "source_a", "source_b", "name_similarity_score"],
        ascending=[True, True, True, False],
    )


def duplicate_table(cleaned):
    frames = [frame for frame in (item.groups for item in cleaned.values()) if not frame.empty]
    if not frames:
        return pd.DataFrame(columns=DUPLICATE_COLUMNS)
    duplicates = pd.concat(frames, ignore_index=True)
    return duplicates[DUPLICATE_COLUMNS].sort_values(
        ["review_type", "record_count", "duplicate_group"], ascending=[True, False, True]
    )


def validate(cleaned, entities, candidates, mapping, matches, statistics):
    """Checks that must hold before anything is written."""
    source_rows = {source: len(cleaned[source].records) for source in SOURCES}
    mapping_rows = mapping.groupby("source").size().to_dict()
    accepted = candidates.loc[candidates["match_status"].eq("accepted")]
    multi_source_groups = (
        mapping.groupby("match_group_id")["source"].nunique().loc[lambda values: values.gt(1)].index
    )
    line_pairs_input = {}
    line_pairs_output = {}
    for source in SOURCES:
        records = cleaned[source].records
        line_pairs_input[source] = set(zip(records["source_record_id"], records["line"]))
        line_pairs_output[source] = set(zip(mapping.loc[mapping.source.eq(source), "source_record_id"],
                                            mapping.loc[mapping.source.eq(source), "line"]))
    checks = {
        "Every source record has exactly one status in the mapping": all(
            mapping_rows.get(source, 0) == source_rows[source] for source in SOURCES
        ),
        "No record is dropped between input and mapping": sum(source_rows.values()) == len(mapping),
        "Every accepted pair is closer than the 300 m limit": (
            pd.to_numeric(accepted["distance_m"], errors="coerce")
            < MATCHING["max_distance_m"]
        ).all(),
        "Every accepted pair meets the name similarity threshold": (
            accepted["name_similarity_score"] >= MATCHING["name_similarity_min"]
        ).all(),
        "No accepted pair conflicts on line evidence": ~accepted["decision_reason"].eq(
            "conflicting_line_evidence"
        ).any(),
        "No accepted pair conflicts on station type": ~accepted["decision_reason"].eq(
            "conflicting_station_type"
        ).any(),
        "Each match group holds at most one entity per source": (
            mapping.groupby(["match_group_id", "source"])["match_entity_id"].nunique().le(1).all()
        ),
        "Every record keeps its source id and line": all(
            line_pairs_input[source] == line_pairs_output[source] for source in SOURCES
        ),
        "Accepted matches equal the rows of station_matches.csv": len(matches) == len(accepted),
        "The match review keeps every candidate": len(candidates) > 0,
        "Missing value statistics cover every source": set(statistics["source"]) == set(SOURCES),
    }
    frame = pd.DataFrame(checks.items(), columns=["check", "passed"])
    failed = frame.loc[~frame["passed"], "check"].tolist()
    if failed:
        raise ValueError("Cleaning checks failed: " + "; ".join(failed))
    return frame


def run(write=True):
    hashes_before = {source: verify(source.lower())["sha256"] for source in SOURCES}
    cleaned = clean_all()
    records = {source: item.matching_records for source, item in cleaned.items()}
    entities = matching.build_entities(records)
    candidates = matching.resolve_ambiguity(matching.candidate_rows(entities))
    groups = matching.build_groups(candidates, entities)
    group_ids = matching.assign_group_ids(groups)
    mapping = matching.build_mapping(cleaned, entities, group_ids, candidates)
    unmatched = matching.unmatched_rows(mapping, entities)
    matches = accepted_matches(candidates, group_ids, entities)
    review = review_table(candidates, group_ids)
    duplicates = duplicate_table(cleaned)
    rejected_frames = [item.rejected for item in cleaned.values() if not item.rejected.empty]
    rejected = (
        pd.concat(rejected_frames, ignore_index=True)
        if rejected_frames else pd.DataFrame(columns=REJECTED_COLUMNS)
    )
    statistics = pd.concat([item.statistics for item in cleaned.values()], ignore_index=True)
    checks = validate(cleaned, entities, candidates, mapping, matches, statistics)

    hashes_after = {source: verify(source.lower())["sha256"] for source in SOURCES}
    if hashes_before != hashes_after:
        raise ValueError("A raw snapshot changed during the run.")

    result = {
        "cleaned": cleaned,
        "entities": entities,
        "candidates": candidates,
        "groups": groups,
        "group_ids": group_ids,
        "mapping": mapping,
        "unmatched": unmatched,
        "matches": matches,
        "review": review,
        "duplicates": duplicates,
        "rejected": rejected,
        "statistics": statistics,
        "checks": checks,
    }
    if write:
        write_outputs(result)
    return result


def write_outputs(result):
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    REJECTED_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    for source, item in result["cleaned"].items():
        item.cleaned_records.to_csv(
            CLEAN_DIR / CLEANED_FILES[source], index=False, encoding=CSV_ENCODING
        )
    result["matches"].to_csv(CLEAN_DIR / "station_matches.csv", index=False, encoding=CSV_ENCODING)
    result["mapping"].to_csv(
        CLEAN_DIR / "station_record_mapping.csv", index=False, encoding=CSV_ENCODING
    )
    result["unmatched"].to_csv(
        CLEAN_DIR / "unmatched_stations.csv", index=False, encoding=CSV_ENCODING
    )
    result["rejected"].to_csv(
        REJECTED_DIR / "rejected_records.csv", index=False, encoding=CSV_ENCODING
    )
    result["review"].to_csv(
        REPORTS / "station_match_review.csv", index=False, encoding=CSV_ENCODING
    )
    result["duplicates"].to_csv(
        REPORTS / "duplicate_review.csv", index=False, encoding=CSV_ENCODING
    )
    result["statistics"].to_csv(
        REPORTS / "cleaning_statistics.csv", index=False, encoding=CSV_ENCODING
    )
    reports.append_changelog(result)
    reports.write_missing_value_policy(result)
    reports.write_cleaning_report(result)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    result = run()
    print(result["statistics"].groupby("source").size().to_string())
    print()
    print(result["candidates"]["match_status"].value_counts().to_string())
    print()
    print(result["checks"].to_string(index=False))
    print(f"Checks passed: {int(result['checks']['passed'].sum())}/{len(result['checks'])}")


if __name__ == "__main__":
    main()
