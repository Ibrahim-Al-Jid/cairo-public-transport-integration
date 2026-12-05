"""Verify snapshot row accounting, shared exports and Overpass retry behavior."""
import json
from collections import Counter
from unittest.mock import Mock

import pandas as pd
import requests

from src.cairo_conventions import CSV_ENCODING, PROJECT_ROOT, SHARED_COLUMNS
from src.osm import osm_collection
from src.raw_integrity import MANIFEST_FILE, read_manifest, verify_raw_file


def table(path, **kwargs):
    return pd.read_csv(PROJECT_ROOT / path, encoding=CSV_ENCODING, **kwargs)


def test_manifest_verifies_all_three_snapshots():
    rows = read_manifest()
    assert len(rows) == 3
    for row in rows:
        assert verify_raw_file(MANIFEST_FILE.parent / row["file"]) == row


def test_geonames_accounts_for_every_raw_row():
    raw = (MANIFEST_FILE.parent / "geonames/geonames_raw.txt").read_bytes()
    ids = [line.split(b"\t", 1)[0].decode() for line in raw.splitlines()]
    selected = table("data/interim/geonames/geonames_shared_view.csv", dtype={"source_record_id": str})
    excluded = table("data/rejected/geonames_filter_exclusions.csv", dtype={"geonameid": str})
    assert Counter(ids) == Counter(selected.source_record_id) + Counter(excluded.geonameid)
    assert excluded.reject_reason.notna().all()
    assert [ids[i - 1] for i in excluded.raw_line] == excluded.geonameid.tolist()


def test_osm_preserves_every_original_feature_and_route():
    data = json.loads((MANIFEST_FILE.parent / "osm/osm_raw_20261202.json").read_bytes())
    routes = table("data/interim/osm/osm_routes.csv")
    view = table("data/interim/osm/osm_shared_view.csv")
    original = {f"{e['type']}_{e['id']}" for e in data["elements"]}
    assert set(routes.route_id).isdisjoint(view.source_record_id)
    assert set(routes.route_id) | set(view.source_record_id) == original
    assert set(routes.route_type) == {"bus", "subway", "monorail"}
    assert {"bus", "subway", "monorail"} <= set(view.station_type)
    assert view.loc[view.line.isna(), "match_key"].isna().all()
    assert not view.duplicated(["source_record_id", "line"]).any()
    assert "relation_214280" in set(routes.route_id)
    assert "relation_214280" in set(table("data/rejected/osm_rejected.csv").route_id)


def test_views_share_columns_and_support_arabic():
    for source in ("geonames", "osm", "wikipedia"):
        path = f"data/interim/{source}/{source}_shared_view.csv"
        assert (PROJECT_ROOT / path).read_bytes().startswith(b"\xef\xbb\xbf")
        view = table(path, dtype={"source_record_id": "string", "lat": "Float64", "lon": "Float64"})
        assert view.columns.tolist()[:len(SHARED_COLUMNS)] == SHARED_COLUMNS
        assert view.name_ar.str.contains(r"[\u0621-\u064A]").any()
        assert view.source_record_id.notna().all()


def test_overpass_retries_429_and_timeout_then_succeeds(monkeypatch):
    rate_limit = Mock(status_code=429, headers={"Retry-After": "45"})
    rate_limit.raise_for_status.side_effect = requests.HTTPError(response=rate_limit)
    success = Mock(status_code=200)
    success.json.return_value = {"elements": [{"id": i} for i in range(10)]}
    post = Mock(side_effect=[rate_limit, requests.Timeout(), success])
    sleep = Mock()
    monkeypatch.setattr(osm_collection.requests, "post", post)
    monkeypatch.setattr(osm_collection.time, "sleep", sleep)
    monkeypatch.setattr(osm_collection, "log_event", Mock())
    osm_collection.fetch_new_snapshot("review@example.com", sample=True)
    assert post.call_count == 3
    assert [call.args[0] for call in sleep.call_args_list] == [45, 60]
    assert post.call_args.kwargs["timeout"] == 60
    assert "review@example.com" in post.call_args.kwargs["headers"]["User-Agent"]
