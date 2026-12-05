"""Collect and profile the GeoNames Egypt extract for Cairo station matching."""

import argparse
import csv
import hashlib
import io
import os
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

from ..cairo_conventions import (
    CONFIG, PROJECT_ROOT, SHARED_COLUMNS, TEAM_BBOX, has_arabic_letter,
    in_team_bbox, normalize_arabic, normalize_english, standardize_shared_view,
)


SOURCE = CONFIG["geonames"]
URL = SOURCE["url"]
RAW_FILE = PROJECT_ROOT / SOURCE["raw_file"]
# Field order from the archive's readme.txt. Spaces in field names become underscores.
SCHEMA = [
    "geonameid", "name", "asciiname", "alternatenames", "latitude", "longitude",
    "feature_class", "feature_code", "country_code", "cc2", "admin1_code",
    "admin2_code", "admin3_code", "admin4_code", "population", "elevation",
    "dem", "timezone", "modification_date",
]
OUTPUT_FIELDS = {
    "name": "Name", "alternatenames": "Alternate Names", "latitude": "Latitude",
    "longitude": "Longitude", "feature_code": "Feature Type", "geonameid": "Geographic ID",
}
STATION_CODES = set(SOURCE["feature_codes"])
GOVERNORATES = {"11": "Cairo", "08": "Giza", "12": "Qalyubia"}
# Team box (cairo_conventions.TEAM_BBOX), same in the OSM and Wikipedia parts.
# Before alignment this part used lat 29.80-30.25 / lon 30.85-31.85.
LAT_RANGE = (TEAM_BBOX["lat_min"], TEAM_BBOX["lat_max"])
LON_RANGE = (TEAM_BBOX["lon_min"], TEAM_BBOX["lon_max"])
DEM_NO_DATA = {"-9999", "-32768"}


def get_raw(folder, archive_path, download):
    """Read the frozen file or extract EG.txt byte-for-byte without replacing it."""
    raw_path = folder / "geonames_raw.txt"
    if archive_path is None and not download:
        return raw_path.read_bytes()
    if download:
        with urllib.request.urlopen(URL, timeout=90) as response:
            archive_path = io.BytesIO(response.read())
    with zipfile.ZipFile(archive_path) as archive:
        data = archive.read("EG.txt")  # ZipFile checks the member CRC.
    # Publish a complete file only if the name is still free, including concurrent runs.
    with tempfile.TemporaryDirectory(dir=folder) as temp_dir:
        staged = Path(temp_dir) / "EG.txt"
        staged.write_bytes(data)
        try:
            if os.name == "nt":
                staged.rename(raw_path)  # On Windows rename fails if the target exists.
            else:
                os.link(staged, raw_path)
        except FileExistsError:
            if raw_path.read_bytes() != data:
                raise SystemExit("A different raw snapshot exists. Choose a fresh --folder.")
    return data


def read_egypt(data):
    for number, line in enumerate(io.BytesIO(data), start=1):
        if line.count(b"\t") != len(SCHEMA) - 1:
            raise ValueError(f"Raw line {number} does not have 19 tab-separated fields.")
    table = pd.read_csv(
        io.BytesIO(data), sep="\t", header=None, names=SCHEMA, dtype="string",
        encoding="utf-8", na_filter=False, quoting=csv.QUOTE_NONE, skip_blank_lines=False,
    )
    if table.empty or not table["country_code"].eq("EG").all():
        raise ValueError("Expected a nonempty Egypt country extract.")
    return table


def filter_stations(raw):
    stations = raw[raw["feature_class"].eq("S") & raw["feature_code"].isin(STATION_CODES)]
    regional = stations[stations["admin1_code"].isin(SOURCE["admin1_codes"])]
    lat = pd.to_numeric(regional["latitude"], errors="coerce")
    lon = pd.to_numeric(regional["longitude"], errors="coerce")
    selected = regional[lat.between(*LAT_RANGE) & lon.between(*LON_RANGE)]
    return stations, regional, selected


def typed_column(values, field):
    """Make a profiling view, keeping the original strings available for export."""
    blanks = values.str.strip().eq("")
    sentinel = values.isin(DEM_NO_DATA) if field == "dem" else pd.Series(False, index=values.index)
    missing = blanks | sentinel
    typed = values.mask(missing)
    if field in {"latitude", "longitude"}:
        typed = pd.to_numeric(typed, errors="coerce").astype("Float64")
    elif field in {"geonameid", "population", "elevation", "dem"}:
        numbers = pd.to_numeric(typed, errors="coerce")
        typed = numbers.where(numbers.mod(1).eq(0)).astype("Int64")
    elif field == "modification_date":
        typed = pd.to_datetime(typed, format="%Y-%m-%d", errors="coerce")
    return typed, blanks, sentinel


def profile(frame, dataset, labels):
    rows = []

    def add(section, field, metric, value):
        rows.append((dataset, section, field, metric, value))

    for field in frame:
        values = frame[field]
        typed, blank, sentinel = typed_column(values, field)
        missing = blank | sentinel
        label = labels.get(field, field)
        add("column", label, "analysis_dtype", str(typed.dtype))
        add("column", label, "blank_values", int(blank.sum()))
        add("column", label, "no_data_sentinels", int(sentinel.sum()))
        add("column", label, "missing_values", int(missing.sum()))
        add("column", label, "missing_percent", f"{100 * missing.mean():.2f}" if len(frame) else "")
        add("column", label, "unparseable_nonmissing", int((~missing & typed.isna()).sum()))
        add("column", label, "distinct_valid_values", typed.nunique())

    coordinates = frame[["latitude", "longitude"]].apply(pd.to_numeric, errors="coerce")
    lat, lon = coordinates["latitude"], coordinates["longitude"]
    present = frame[["latitude", "longitude"]].apply(lambda col: col.str.strip().ne("")).all(axis=1)
    valid = (lat.between(-90, 90) & lon.between(-180, 180)).fillna(False)
    metrics = {
        "rows": len(frame), "columns": len(frame.columns),
        "duplicate_rows_extra": frame.duplicated().sum(),
        "duplicate_ids_extra": frame["geonameid"].duplicated().sum(),
        "duplicate_names_extra": frame["name"].duplicated().sum(),
        "coordinate_pairs_present": present.sum(),
        "coordinate_pairs_valid": valid.sum(),
        "present_pairs_unparseable_or_out_of_range": (present & ~valid).sum(),
        "duplicate_valid_coordinate_pairs_extra": coordinates[valid].duplicated().sum(),
        "latitude_south_of_equator": (lat < 0).sum(),
        "alternate_names_with_arabic_letters": frame["alternatenames"].map(has_arabic_letter).sum(),
        "distinct_feature_codes": frame["feature_code"].nunique(),
    }
    for metric, value in metrics.items():
        add("dataset", "", metric, int(value))
    for field in coordinates:
        valid_values = coordinates.loc[valid, field]
        if not valid_values.empty:
            add("coordinates", labels.get(field, field), "minimum", valid_values.min())
            add("coordinates", labels.get(field, field), "maximum", valid_values.max())
    for field in ("feature_class", "feature_code"):
        if field in frame:
            for code, count in frame[field].value_counts().sort_index().items():
                add(field, code, "rows", int(count))
    return rows


def first_arabic(name, alternates):
    """First name written in Arabic script: Name itself, else the first alternate name. Nothing is translated."""
    for text in [name] + str(alternates).split(","):
        text = str(text).strip()
        if text and has_arabic_letter(text):
            return text
    return None


def build_shared_view(cleaned, selected):
    """Shared integration view (same columns as the OSM and Wikipedia parts). GeoNames has no metro line,
    so line and match_key stay empty and every row is flagged: match these rows by name and distance only."""
    rows = []
    for record, original in zip(cleaned.to_dict("records"), selected.to_dict("records")):
        name, alternates = record["Name"], record["Alternate Names"]
        name_ar = first_arabic(name, alternates)
        # GeoNames does not provide language codes in EG.txt. A Latin primary
        # spelling is a useful name candidate, but is not necessarily English.
        name_en = str(name) if str(name).strip() and not has_arabic_letter(str(name)) else None
        lat, lon = float(record["Latitude"]), float(record["Longitude"])
        flags = ["no metro line in GeoNames: match by name and distance only"]
        if name_ar is None:
            flags.append("no Arabic name in Name or Alternate Names")
        if not in_team_bbox(lat, lon):
            flags.append("outside team bbox")
        rows.append({"source": "GeoNames", "source_record_id": record["Geographic ID"], "name_ar": name_ar,
                     "name_en": name_en, "name_ar_normalized": normalize_arabic(name_ar),
                     "name_en_normalized": normalize_english(name_en), "line": None, "lat": lat, "lon": lon,
                     "match_key": None, "review_flag": "; ".join(flags), "feature_type": record["Feature Type"], "name_asciiname": original["asciiname"],
                     "admin1_code": original["admin1_code"],
                     "name_en_evidence": "source primary Latin spelling (language unverified)" if name_en else None})
    view = pd.DataFrame(rows, columns=SHARED_COLUMNS + ["feature_type", "name_asciiname", "admin1_code", "name_en_evidence"])
    assert list(view.columns[:len(SHARED_COLUMNS)]) == SHARED_COLUMNS
    return standardize_shared_view(view)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--folder", type=Path,
                     help="Optional separate workspace for collection or standalone processing.")
    source = cli.add_mutually_exclusive_group()
    source.add_argument("--archive", type=Path, help="Extract an existing official EG.zip.")
    source.add_argument("--download", action="store_true", help="Fetch the current official EG.zip.")
    args = cli.parse_args()
    if (args.archive or args.download) and args.folder is None:
        cli.error("Collection requires a separate --folder to protect the reviewed snapshot.")
    folder = args.folder or RAW_FILE.parent
    folder.mkdir(parents=True, exist_ok=True)
    if args.folder is None:
        from ..raw_integrity import verify_raw_file
        verify_raw_file(RAW_FILE)
    data = get_raw(folder, args.archive, args.download)
    interim = args.folder or PROJECT_ROOT / "data/interim/geonames"
    reports = args.folder or PROJECT_ROOT / "reports/geonames"
    rejected_dir = args.folder or PROJECT_ROOT / "data/rejected"
    for destination in (interim, reports, rejected_dir):
        destination.mkdir(parents=True, exist_ok=True)
    raw = read_egypt(data)
    stations, regional, selected = filter_stations(raw)
    subset = selected[list(OUTPUT_FIELDS)]
    cleaned = subset.rename(columns=OUTPUT_FIELDS)
    statistics = profile(raw, "raw_egypt", {}) + profile(subset, "filtered_cairo", OUTPUT_FIELDS)
    for stage, count in [
        ("egypt_rows", len(raw)), ("eligible_station_codes", len(stations)),
        ("eligible_governorates", len(regional)), ("inside_coordinate_window", len(selected)),
    ]:
        statistics.append(("selection", "filter", stage, "rows_remaining", count))
    for code in sorted(STATION_CODES):
        statistics.append(("selection", "eligible_code", code, "retained_rows",
                           int(selected["feature_code"].eq(code).sum())))
    for code, name in GOVERNORATES.items():
        statistics.append(("selection", "governorate", name, "retained_rows",
                           int(selected["admin1_code"].eq(code).sum())))
    profile_table = pd.DataFrame(statistics, columns=["dataset", "section", "field", "metric", "value"])

    decisions = pd.Series("feature_class_or_code_out_of_scope", index=raw.index, dtype="string")
    decisions.loc[stations.index] = "governorate_out_of_scope"
    decisions.loc[regional.index] = "coordinates_outside_bbox_or_invalid"
    decisions.loc[selected.index] = pd.NA
    excluded = raw.loc[decisions.notna(), ["geonameid", "feature_class", "feature_code", "admin1_code", "latitude", "longitude"]].copy()
    excluded.insert(0, "raw_line", excluded.index + 1)
    excluded["reject_reason"] = decisions.loc[excluded.index]
    shared = build_shared_view(cleaned, selected)
    for destination, table in [
        (interim / "geonames_cleaned.csv", cleaned),
        (reports / "geonames_profile.csv", profile_table),
        (interim / "geonames_shared_view.csv", shared),
        (rejected_dir / "geonames_filter_exclusions.csv", excluded),
    ]:
        with tempfile.TemporaryDirectory(dir=destination.parent) as stage:
            path = Path(stage) / destination.name
            table.to_csv(path, index=False, encoding="utf-8-sig", lineterminator="\n")
            path.replace(destination)
    raw_metrics = profile_table[(profile_table["dataset"] == "raw_egypt") & (profile_table["section"] == "dataset")].set_index("metric")["value"]
    selected_metrics = profile_table[(profile_table["dataset"] == "filtered_cairo") & (profile_table["section"] == "dataset")].set_index("metric")["value"]
    report = [
        "# GeoNames profiling — Farah", "",
        f"Raw Egypt extract has {len(raw):,} rows and {len(raw.columns)} fields. The selection retains {len(selected)} rows.",
        f"Screening used class S, {len(stations)} matching feature codes, {len(regional)} records in the configured governorates and the shared inclusive coordinate window.",
        "", "## Retained feature codes", "",
        "| Code | Rows |", "| --- | ---: |",
        *[f"| {code} | {selected['feature_code'].eq(code).sum()} |" for code in sorted(STATION_CODES)],
        "", "## Quality checks", "",
        "| Metric | Egypt | Selected |", "| --- | ---: | ---: |",
        *[f"| {name.replace('_', ' ')} | {value} | {selected_metrics[name]} |" for name, value in raw_metrics.items()],
        "",
        f"Selected latitude spans {shared.lat.min()} to {shared.lat.max()} and longitude spans {shared.lon.min()} to {shared.lon.max()}.",
        f"Arabic names are available for {shared.name_ar.notna().sum()} records. Latin primary spellings are available for {shared.name_en.notna().sum()} records. The language of those Latin spellings is unverified.",
        f"The exclusion ledger accounts for {len(excluded):,} rows by one-based raw line and GeoNames ID. Exclusion records include normal scope filtering.",
        "Repeated names with distinct IDs remain in the selection. The source does not supply line memberships.",
        "", "See geonames_profile.csv for per-column missingness, parse errors, and feature-code and governorate counts.",
    ]
    (reports / "geonames_profiling_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Egypt: {len(raw):,} rows. Cairo selection: {len(cleaned)} rows.")
    print(f"Raw SHA-256: {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
