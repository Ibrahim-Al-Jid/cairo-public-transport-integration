import pandas as pd

from src.integration import OUTPUT, REPORTS, SOURCES, SETTINGS, candidate_rows, entity, run


def one_row(source, record_id, longitude, name, mode):
    return entity(source, record_id, [{
        "source_record_id": record_id, "lat": 30.045, "lon": longitude,
        "name_ar": "", "name_en": name, "station_feature": True, "construction": False,
        "aliases": [name], "modes": {mode}, "line": "",
    }])


def test_exact_name_still_requires_mode_and_distance():
    wiki = one_row("Wikipedia", "w", 31.23, "Al Test", "subway")
    bus = one_row("OSM", "bus", 31.2301, "Al Test", "bus")
    far = one_row("OSM", "distant", 31.2335, "Al Test", "subway")
    candidates = candidate_rows({"Wikipedia": [wiki], "OSM": [bus, far], "GeoNames": []})
    indexed = candidates.set_index("right_entity_id")
    assert indexed.at["bus", "decision"] == "review"
    assert indexed.at["bus", "reason"] == "conflicting_modes"
    assert indexed.at["distant", "reason"] == "distance_at_or_above_limit"
    assert indexed.at["distant", "decision"] == "rejected"


def test_integration_trace_and_interchanges():
    tables, candidates, summaries, pairs, checks = run()
    assert checks.passed.all()
    assert summaries.crosswalk_rows.sum() == summaries.input_rows.sum()
    assert set(summaries.source) == set(SOURCES)
    assert (pairs.both + pairs.left_only + pairs.right_only).equals(pairs.outer_rows)
    accepted = candidates.loc[candidates.decision.eq("accepted")]
    assert accepted.distance_m.lt(SETTINGS["max_distance_m"]).all()
    assert accepted.left_station_id.eq(accepted.right_station_id).all()
    trace = tables["station_source_crosswalk"]
    sadat_rows = trace.loc[trace.source_entity_id.eq("WIKI-ST-a323369e334df400")]
    assert sadat_rows.station_id.nunique() == 1
    links = tables["station_lines"]
    assert set(links.loc[links.station_id.eq(sadat_rows.station_id.iloc[0]), "line_id"]) == {"Line 1", "Line 2"}
    bus = tables["lines"].set_index("line_id").loc["bus:ref:990"]
    assert bus.station_count == 0 and bus.coverage_status == "insufficient_source_links"
    assert not pd.read_csv(OUTPUT / "station_line_evidence.csv").empty
    assert (REPORTS / "integration/station_match_review_phase1.csv").read_bytes().startswith(b"\xef\xbb\xbf")
