"""Reproduce the three independent Phase 1 source handoffs."""
import argparse
import logging
import os
import subprocess
import sys
import time

import pandas as pd

from .cairo_conventions import CSV_ENCODING, CONFIG, PROJECT_ROOT
from .raw_integrity import verify_raw_file

COMMANDS = {
    "geonames": ("src.geonames.geonames_profiling", CONFIG["geonames"]["raw_file"]),
    "osm": ("src.osm.osm_collection", CONFIG["osm"]["raw_file"]),
    "wikipedia": ("src.wikipedia.wikipedia_pipeline", CONFIG["paths"]["raw_html"]),
}


def verify(source):
    _, raw_path = COMMANDS[source]
    return verify_raw_file(PROJECT_ROOT / raw_path)


def csv_table(path):
    return pd.read_csv(PROJECT_ROOT / path, encoding=CSV_ENCODING)


def write_phase_reports():
    geo = csv_table("data/interim/geonames/geonames_shared_view.csv")
    geo_exclusions = csv_table("data/rejected/geonames_filter_exclusions.csv")
    osm = csv_table("data/interim/osm/osm_shared_view.csv")
    stations = csv_table("data/interim/osm/osm_stations.csv")
    routes = csv_table("data/interim/osm/osm_routes.csv")
    links = csv_table("data/interim/osm/osm_station_routes.csv")
    flagged_routes = csv_table("data/rejected/osm_rejected.csv")
    unresolved_members = csv_table("data/rejected/osm_unresolved_members.csv")
    wiki = csv_table("data/interim/wikipedia/wikipedia_cleaned.csv")
    wiki_interchanges = csv_table("reports/wikipedia/wikipedia_shared_stations.csv")
    wiki_changes = csv_table("reports/wikipedia/wikipedia_cleaning_changelog.csv")

    report = f"""# Phase 1 data quality report

Counts were computed from the shipped snapshots and regenerated CSVs.

| Source | Raw units | Shared rows | Scope and record accounting |
| --- | ---: | ---: | --- |
| GeoNames | {int(verify('geonames')['rows']):,} rows | {len(geo):,} | {len(geo_exclusions):,} feature, governorate or coordinate exclusions |
| OSM | {int(verify('osm')['rows']):,} JSON elements | {len(osm):,} | {len(stations):,} candidate features and {len(routes):,} route relations preserved |
| Wikipedia | {int(verify('wikipedia')['rows']):,} station-line rows | {len(wiki):,} | Every station-line row retained |

## GeoNames

- Feature codes: {geo.feature_type.value_counts().sort_index().to_dict()}.
- Exclusion reasons: {geo_exclusions.reject_reason.value_counts().to_dict()}.
- Missing Arabic names: {geo.name_ar.isna().sum()}. Latin primary spellings with unverified language: {geo.name_en.notna().sum()}.
- See [Farah's profile](geonames/geonames_profiling_report.md) for missingness, duplicates and coordinate bounds.

## OpenStreetMap

- Candidate mode tags: {stations.station_type.value_counts().to_dict()}.
- Route types: {routes.route_type.value_counts().to_dict()}.
- Explicit feature-line pairs: {len(links)}. Features without an explicit line: {osm.loc[osm.line.isna(), 'source_record_id'].nunique():,}.
- Unresolved qualifying member references: {len(unresolved_members)}. Bus 990 has zero qualifying stop/platform members and is separately flagged in the route ledger ({len(flagged_routes)} row).
- See [Afnan's profile](osm/osm_profiling_report.md) for geographic and naming checks. Provisional physical groups describe data quality and coverage.

## Wikipedia

- Line counts: {wiki.line_name.value_counts().sort_index().to_dict()}.
- Valid coordinate pairs: {wiki.coordinate_status.eq('Valid').sum()}.
- Opening-date precision: {wiki.opening_date_precision.value_counts().to_dict()}.
- Source station keys: {wiki.station_key.nunique()}. Interchanges: {len(wiki_interchanges)}, represented by {wiki_interchanges.record_count.sum()} station-line rows.
- See [Ahmed's profile](wikipedia/wikipedia_profiling_report.md) for missingness and duplicate checks.
"""
    (PROJECT_ROOT / "reports/data_quality_report.md").write_text(report, encoding="utf-8")

    change_columns = ["source", "step", "column", "rule", "rows_affected", "before_example", "after_example"]
    changes = []
    for reason, rows in geo_exclusions.groupby("reject_reason"):
        example = rows.iloc[0]
        changes.append(["GeoNames", "scope filter", "geonameid", reason, len(rows),
                        f"raw line {example.raw_line}, ID {example.geonameid}", "retained in exclusion ledger"])
    changes.extend([
        ["GeoNames", "name extraction", "name_ar", "Use the first source spelling containing an Arabic letter",
         int(geo.name_ar.notna().sum()), "primary and alternate names", "Arabic-script candidate"],
        ["OSM", "handoff", "source_record_id", "Export candidates with original IDs and explicit lines",
         len(osm), "91 grouped metro entries in the supplied shared view", f"{len(osm)} source rows"],
        ["OSM", "route preservation", "route_id", "Keep routes lacking stop/platform memberships and record the coverage gap",
         len(flagged_routes), "bus relation 214280 excluded from route CSV", "relation_214280 in route CSV and flag ledger"],
    ])
    for (column, rule), rows in wiki_changes.groupby(["column", "rule"], sort=False):
        first = rows.iloc[0]
        changes.append(["Wikipedia", "initial processing", column, rule, len(rows), first["before"], first["after"]])
    pd.DataFrame(changes, columns=change_columns).to_csv(
        PROJECT_ROOT / "reports/cleaning_changelog.csv", index=False, encoding=CSV_ENCODING
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=COMMANDS)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()

    sources = [args.source] if args.source else list(COMMANDS)
    for source in sources:
        info = verify(source)
        print(f"PASS {info['file']}: {info['sha256']}", flush=True)
    if args.verify_only:
        return

    log_file = PROJECT_ROOT / "logs/pipeline.log"
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logging.Formatter.converter = time.gmtime
    logging.basicConfig(filename=log_file, encoding="utf-8", level=logging.INFO,
                        format="%(asctime)s UTC | %(levelname)s | %(message)s")
    for source in sources:
        logging.info("Starting %s from verified raw snapshot", source)
        module, _ = COMMANDS[source]
        result = subprocess.run(
            [sys.executable, "-m", module], cwd=PROJECT_ROOT,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        if result.returncode:
            logging.error("%s failed with exit code %s", source, result.returncode)
            raise SystemExit(result.returncode)
        verify(source)
        logging.info("Completed %s and reverified raw SHA-256", source)
    if not args.source:
        write_phase_reports()
        logging.info("Regenerated Phase 1 quality and changelog reports")


if __name__ == "__main__":
    main()
