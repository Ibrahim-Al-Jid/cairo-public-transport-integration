"""Person 4: data cleaning, standardisation and duplicate handling.

The module reads the three Phase 1 shared views under ``data/interim`` and writes
match-ready tables under ``data/interim/cleaning``. Raw snapshots and the three
source handoffs are read-only inputs. Every derived value keeps the record and
the field it came from, and no missing value is filled from another source here:
cross-source filling belongs to the integration phase, after a match is final.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field

import pandas as pd

from .cairo_conventions import (
    CONFIG,
    CSV_ENCODING,
    PROJECT_ROOT,
    has_arabic_letter,
    in_team_bbox,
    normalize_arabic,
    normalize_english,
)

SOURCES = ("GeoNames", "OSM", "Wikipedia")
CLEANING = CONFIG["cleaning"]
MATCHING = CONFIG["matching"]

DATA = PROJECT_ROOT / "data/interim"
CLEAN_DIR = DATA / "cleaning"
REJECTED_DIR = PROJECT_ROOT / "data/rejected"
REPORTS = PROJECT_ROOT / "reports"

SHARED_VIEW = {
    "GeoNames": DATA / "geonames/geonames_shared_view.csv",
    "OSM": DATA / "osm/osm_shared_view.csv",
    "Wikipedia": DATA / "wikipedia/wikipedia_shared_view.csv",
}
OSM_DETAIL = DATA / "osm/osm_stations.csv"
GEONAMES_DETAIL = DATA / "geonames/geonames_cleaned.csv"

# Feature codes the GeoNames handoff selected, mapped to the project's modes.
GEONAMES_MODES = {
    "MTRO": "subway",
    "RSTN": "train",
    "RSTP": "train",
    "BUSTN": "bus",
    "BUSTP": "bus",
    "TRANT": "transport_terminal",
}
# Modes that carry no usable evidence about the station type.
UNKNOWN_MODES = {"unknown", "rail_unspecified", "transport_terminal", ""}

CLEAN_COLUMNS = [
    "source",
    "source_record_id",
    "match_entity_id",
    "record_status",
    "name_ar",
    "name_en",
    "match_name_ar",
    "match_name_en",
    "match_name_ar_source",
    "match_name_en_source",
    "alias_names_ar",
    "alias_names_en",
    "name_ar_normalized",
    "name_en_normalized",
    "line",
    "lat",
    "lon",
    "match_key",
    "review_flag",
    "station_type",
    "transport_mode",
    "in_bbox",
    "has_coordinates",
    "missing_fields",
    "missing_field_count",
    "canonical_record_id",
    "source_detail",
]

# ---------------------------------------------------------------------------
# Name handling
# ---------------------------------------------------------------------------

# GeoNames labels railway stations "Mahattat ..." (محطة). The Latin rendering is
# stripped for matching only, in the same spirit as the shared normaliser
# dropping "station" and "metro" from English names.
_MAHATTAT = re.compile(
    r"\b(?:mahattat|mahatta|mahatat|mahattet|mahatet|mahattah|mahatet)\b",
    re.IGNORECASE,
)


def fold_latin(value):
    """Drop Latin combining marks so 'Maḩaţţat' and 'Mahattat' compare equal."""
    return "".join(
        char for char in unicodedata.normalize("NFKD", str(value))
        if not unicodedata.combining(char)
    )


def normalize_english_name(value):
    """Fold Latin diacritics, drop the transliterated 'mahattat', then use the
    shared English normaliser so the team keeps one spelling rule."""
    if value is None:
        return None
    text = _MAHATTAT.sub(" ", fold_latin(str(value)))
    return normalize_english(text)


def normalize_arabic_name(value):
    """Use the shared Arabic normaliser unchanged."""
    return normalize_arabic(value)


def _split_list(value, separator):
    if value is None:
        return []
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    return [part.strip() for part in text.split(separator) if part.strip()]


def _unique(values):
    seen, result = set(), []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _alias_columns(names_ar, names_en):
    arabic = _unique(name for name in names_ar if name and has_arabic_letter(name))
    latin = _unique(name for name in names_en if name and not has_arabic_letter(name))
    return ";".join(arabic), ";".join(latin)


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------


def read_csv(path, ids=()):
    """Read a handoff CSV as text so empty cells stay empty, never NaN."""
    return pd.read_csv(
        path,
        encoding=CSV_ENCODING,
        keep_default_na=False,
        dtype={key: str for key in ids} or str,
    )


def load_shared(source):
    return read_csv(SHARED_VIEW[source], ("source_record_id",))


def load_osm_detail():
    detail = read_csv(OSM_DETAIL, ("station_id", "osm_id"))
    return detail.set_index("station_id")


def load_geonames_alternates():
    detail = read_csv(GEONAMES_DETAIL, ("Geographic ID",))
    return detail.set_index("Geographic ID")


# ---------------------------------------------------------------------------
# Record preparation
# ---------------------------------------------------------------------------


def _osm_names(row, detail):
    """OSM names used for matching, with the field each one came from."""
    primary = (detail.get("station_name", "") if detail else "") or row.get("station_name", "")
    name_ar = row["name_ar"].strip()
    name_ar_source = "shared view name_ar" if name_ar else ""
    if not name_ar and has_arabic_letter(primary):
        name_ar = primary.strip()
        name_ar_source = "OSM primary name tag (Arabic script)"
    name_en = row["name_en"].strip()
    name_en_source = "shared view name_en" if name_en else ""
    if not name_en and primary.strip() and not has_arabic_letter(primary):
        name_en = primary.strip()
        name_en_source = "OSM primary name tag (Latin script)"
    aliases_ar, aliases_en = [], []
    if detail is not None:
        for column in ("name_ar_list", "alt_name_ar_list", "alt_name_ar", "alt_name", "old_name"):
            for value in _split_list(detail.get(column, ""), ";"):
                if has_arabic_letter(value):
                    aliases_ar.append(value)
        for column in ("name_en_list", "alt_name_en_list", "alt_name_en", "alt_name", "old_name"):
            for value in _split_list(detail.get(column, ""), ";"):
                if not has_arabic_letter(value):
                    aliases_en.append(value)
        for value in _split_list(detail.get("station_name", ""), ";"):
            (aliases_ar if has_arabic_letter(value) else aliases_en).append(value)
    aliases_ar.append(name_ar)
    aliases_en.append(name_en)
    return name_ar, name_en, name_ar_source, name_en_source, aliases_ar, aliases_en


def _geonames_names(row, alternates):
    name_ar = row["name_ar"].strip()
    name_ar_source = "shared view name_ar" if name_ar else ""
    name_en = row["name_en"].strip()
    name_en_source = "shared view name_en" if name_en else ""
    aliases_ar, aliases_en = [name_ar], [name_en, row["name_asciiname"]]
    for value in _split_list(alternates, ","):
        (aliases_ar if has_arabic_letter(value) else aliases_en).append(value)
    return name_ar, name_en, name_ar_source, name_en_source, aliases_ar, aliases_en


def _wikipedia_names(row):
    name_ar = row["name_ar"].strip()
    name_en = row["name_en"].strip()
    return (
        name_ar,
        name_en,
        "shared view name_ar" if name_ar else "",
        "shared view name_en" if name_en else "",
        [name_ar],
        [name_en],
    )


def prepare_records(source, frame, osm_detail=None, geonames_alternates=None):
    """Add match names, aliases, modes, coordinates and missing-value flags."""
    prepared = frame.copy()
    prepared["station_name"] = prepared.get("station_name", "")
    names = []
    for _, row in prepared.iterrows():
        if source == "OSM":
            detail = osm_detail.loc[row["source_record_id"]].to_dict() if osm_detail is not None else None
            names.append(_osm_names(row, detail))
        elif source == "GeoNames":
            alternates = (
                geonames_alternates.loc[row["source_record_id"], "Alternate Names"]
                if geonames_alternates is not None
                else ""
            )
            names.append(_geonames_names(row, alternates))
        else:
            names.append(_wikipedia_names(row))
    columns = [
        "match_name_ar",
        "match_name_en",
        "match_name_ar_source",
        "match_name_en_source",
        "alias_ar_list",
        "alias_en_list",
    ]
    prepared[columns] = pd.DataFrame(names, index=prepared.index)
    prepared["alias_names_ar"], prepared["alias_names_en"] = zip(
        *[
            _alias_columns(ar, en)
            for ar, en in zip(prepared["alias_ar_list"], prepared["alias_en_list"])
        ]
    )
    prepared["name_ar_normalized"] = [
        normalize_arabic_name(value) or "" for value in prepared["match_name_ar"]
    ]
    prepared["name_en_normalized"] = [
        normalize_english_name(value) or "" for value in prepared["match_name_en"]
    ]

    lat = pd.to_numeric(prepared["lat"], errors="coerce")
    lon = pd.to_numeric(prepared["lon"], errors="coerce")
    prepared["lat"] = lat.astype("Float64")
    prepared["lon"] = lon.astype("Float64")
    prepared["has_coordinates"] = lat.notna() & lon.notna()
    prepared["in_bbox"] = [
        in_team_bbox(a, b) for a, b in zip(lat, lon)
    ]

    if source == "OSM":
        prepared["station_type"] = prepared["station_type"].str.strip()
        for column in ("physical_station_group", "public_transport", "relevance_status"):
            if osm_detail is not None and column in osm_detail.columns:
                prepared[column] = (
                    osm_detail[column].reindex(prepared["source_record_id"]).fillna("").to_numpy()
                )
            else:
                prepared[column] = ""
    elif source == "GeoNames":
        prepared["station_type"] = prepared["feature_type"].str.strip()
    else:
        prepared["station_type"] = "subway"

    prepared["transport_mode"] = [
        _mode_from_type(source, value) for value in prepared["station_type"]
    ]
    prepared["match_key"] = [
        f"{line}|{name}" if line and name else ""
        for line, name in zip(prepared["line"], prepared["name_ar_normalized"])
    ]
    return prepared


def _mode_from_type(source, station_type):
    if source == "GeoNames":
        return GEONAMES_MODES.get(str(station_type).strip(), "unknown")
    if source == "Wikipedia":
        return "subway"
    modes = sorted({part.strip() for part in str(station_type).split(";") if part.strip()})
    return "|".join(modes) if modes else "unknown"


def missing_fields(row):
    """Columns with no value for this record, in a fixed order."""
    checks = {
        "name_ar": not str(row.get("match_name_ar", "")).strip(),
        "name_en": not str(row.get("match_name_en", "")).strip(),
        "name_ar_normalized": not str(row.get("name_ar_normalized", "")).strip(),
        "name_en_normalized": not str(row.get("name_en_normalized", "")).strip(),
        "line": not str(row.get("line", "")).strip(),
        "lat": not bool(row.get("has_coordinates", False)),
        "lon": not bool(row.get("has_coordinates", False)),
        "match_key": not str(row.get("match_key", "")).strip(),
        "station_type": not str(row.get("station_type", "")).strip(),
    }
    return ";".join(name for name, missing in checks.items() if missing)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def invalid_reason(row):
    """Return the reason a record cannot enter matching, or an empty string."""
    if not row["has_coordinates"]:
        return "coordinates_missing"
    if not row["in_bbox"]:
        return "coordinates_outside_team_bbox"
    if not str(row["transport_mode"]).strip():
        return "station_type_missing"
    return ""


# ---------------------------------------------------------------------------
# Duplicate handling
# ---------------------------------------------------------------------------


def exact_duplicate_key(row):
    """Two records are exact duplicates when the same source repeats a name at
    the same point on the same line. Interchange rows (same point, different
    line) are station-line variants, not duplicates."""
    name = row["name_ar_normalized"] or row["name_en_normalized"] or ""
    if not name:
        return ""
    lat = round(float(row["lat"]), 7) if row["has_coordinates"] else ""
    lon = round(float(row["lon"]), 7) if row["has_coordinates"] else ""
    return f"{name}|{lat}|{lon}|{row['line']}|{row['transport_mode']}"


def mark_exact_duplicates(frame):
    """Flag exact duplicates, keeping the lowest source id as the canonical row."""
    frame = frame.copy()
    frame["canonical_record_id"] = ""
    frame["duplicate_reason"] = ""
    frame["record_status"] = "kept"
    keys = [exact_duplicate_key(row) for _, row in frame.iterrows()]
    frame["_exact_key"] = keys
    for key, group in frame.loc[frame["_exact_key"].ne("")].groupby("_exact_key"):
        if len(group) < 2:
            continue
        canonical = sorted(group["source_record_id"])[0]
        for index, record in group.iterrows():
            if record["source_record_id"] != canonical:
                frame.at[index, "record_status"] = "duplicate_of_canonical"
                frame.at[index, "canonical_record_id"] = canonical
                frame.at[index, "duplicate_reason"] = "exact_duplicate_of_canonical_record"
    return frame.drop(columns=["_exact_key"])


def _similar_names(first, second, threshold):
    from .matching import name_similarity_score

    return bool(first and second and name_similarity_score(first, second) >= threshold)


def _row_clusters(group, threshold):
    """Cluster the records of one provisional group by name, per language.

    Arabic and Latin names are compared with names in the same language, so a
    bilingual record does not split away from its own station. The columns are
    read once as lists: row-by-row frame access is slow on a wide frame.
    """
    indexes = list(group.index)
    arabic = [str(value).strip() for value in group["name_ar_normalized"].tolist()]
    latin = [str(value).strip() for value in group["name_en_normalized"].tolist()]
    parent = {index: index for index in indexes}

    def find(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for position in range(len(indexes)):
        for other in range(position + 1, len(indexes)):
            same_name = _similar_names(arabic[position], arabic[other], threshold) or _similar_names(
                latin[position], latin[other], threshold
            )
            if same_name:
                parent[find(indexes[other])] = find(indexes[position])
    clusters = {}
    for index in indexes:
        clusters.setdefault(find(index), []).append(index)
    return list(clusters.values())


def review_osm_groups(frame, threshold):
    """Review the provisional OSM groups. A group stays one station when its
    members agree on a name and sit within the group radius; otherwise it is
    split into name clusters and the decision is recorded."""
    from .matching import haversine_m

    frame = frame.copy()
    decisions = []
    entity_ids = {}
    latitudes = pd.to_numeric(frame["lat"], errors="coerce").tolist()
    longitudes = pd.to_numeric(frame["lon"], errors="coerce").tolist()
    record_ids = frame["source_record_id"].tolist()
    station_names = frame["station_name"].tolist()
    station_types = frame["station_type"].tolist()
    lines = frame["line"].tolist()
    for group_id, group in frame.groupby("physical_station_group", sort=True):
        positions = [frame.index.get_loc(index) for index in group.index]
        points = [
            (latitudes[position], longitudes[position])
            for position in positions
            if latitudes[position] == latitudes[position] and longitudes[position] == longitudes[position]
        ]
        max_distance = 0.0
        for i, first in enumerate(points):
            for second in points[i + 1:]:
                max_distance = max(max_distance, haversine_m(*first, *second))
        clusters = _row_clusters(group, threshold)
        labels = _assign_group_members(group, clusters)
        cluster_count = len(set(labels.values()))
        within_radius = max_distance <= CLEANING["osm_group_max_radius_m"]
        if len(group) == 1:
            decision, reason = "single_record", "one source record"
        elif cluster_count <= 1 and within_radius:
            decision, reason = "group_confirmed", "one name cluster inside the group radius"
        elif cluster_count > 1:
            decision = "split_name_conflict"
            reason = f"{cluster_count} name clusters inside one provisional group"
        else:
            decision = "split_radius"
            reason = f"members {max_distance:.0f} m apart"
        if decision in {"single_record", "group_confirmed"}:
            entity_ids.update({index: group_id for index in group.index})
        else:
            for index, label in labels.items():
                entity_ids[index] = f"{group_id}#{label}"
        decisions.append({
            "duplicate_group": group_id,
            "review_type": "osm_physical_group",
            "sources": "OSM",
            "record_count": len(group),
            "record_ids": ";".join(record_ids[position] for position in positions),
            "station_names": ";".join(sorted({station_names[position] for position in positions if station_names[position]})),
            "station_types": "|".join(sorted({station_types[position] for position in positions})),
            "lines": "|".join(sorted({lines[position] for position in positions if lines[position]})),
            "max_distance_m": round(max_distance, 3),
            "name_clusters": cluster_count,
            "decision": decision,
            "reason": reason,
        })
    frame["match_entity_id"] = pd.Series(entity_ids)
    return frame, pd.DataFrame(decisions)


def _assign_group_members(group, clusters):
    """Label each record with its name cluster; unnamed records join the nearest
    named cluster, or stay together when the group has no names at all."""
    from .matching import haversine_m

    arabic = [str(value).strip() for value in group["name_ar_normalized"].tolist()]
    latin = [str(value).strip() for value in group["name_en_normalized"].tolist()]
    position_of = {index: position for position, index in enumerate(group.index)}
    named = [
        cluster for cluster in clusters
        if any(arabic[position_of[index]] or latin[position_of[index]] for index in cluster)
    ]
    if not named:
        return {index: 1 for index in group.index}
    labels = {index: position for position, cluster in enumerate(named, start=1) for index in cluster}
    latitudes = pd.to_numeric(group["lat"], errors="coerce").tolist()
    longitudes = pd.to_numeric(group["lon"], errors="coerce").tolist()
    anchors = [
        ((latitudes[position_of[index]], longitudes[position_of[index]]), labels[index])
        for index in labels
        if latitudes[position_of[index]] == latitudes[position_of[index]]
        and longitudes[position_of[index]] == longitudes[position_of[index]]
    ]
    for index in group.index:
        if index in labels:
            continue
        position = position_of[index]
        if anchors and latitudes[position] == latitudes[position] and longitudes[position] == longitudes[position]:
            point = (latitudes[position], longitudes[position])
            _, nearest = min(anchors, key=lambda item: haversine_m(*point, *item[0]))
            labels[index] = nearest
        else:
            labels[index] = 1
    return labels


def mark_group_representations(frame):
    """Records that share a match entity with another record of the same source
    are representations of one station. One record carries the station; the
    others are recorded as duplicates of it, with their own source ids kept."""
    frame = frame.copy()
    record_ids = frame["source_record_id"].tolist()
    arabic = [str(value).strip() for value in frame["match_name_ar"].tolist()]
    latin = [str(value).strip() for value in frame["match_name_en"].tolist()]
    lines = [str(value).strip() for value in frame["line"].tolist()]
    position_of = {index: position for position, index in enumerate(frame.index)}
    status = frame["record_status"].tolist()
    canonical = frame["canonical_record_id"].tolist()
    reason = frame["duplicate_reason"].tolist()
    for _, group in frame.groupby("match_entity_id", sort=True):
        positions = [position_of[index] for index in group.index]
        if len(positions) < 2:
            continue
        ranked = sorted(positions, key=lambda position: (
            not bool(arabic[position] or latin[position]),
            not bool(lines[position]),
            record_ids[position],
        ))
        for position in ranked[1:]:
            if status[position] == "duplicate_of_canonical":
                continue
            status[position] = "duplicate_of_canonical"
            canonical[position] = record_ids[ranked[0]]
            reason[position] = "another_representation_of_the_same_station"
    frame["record_status"] = status
    frame["canonical_record_id"] = canonical
    frame["duplicate_reason"] = reason
    return frame


# ---------------------------------------------------------------------------
# Missing value statistics
# ---------------------------------------------------------------------------


def missing_statistics(source, before, after, columns):
    """Count and percentage of missing values per column, before and after."""
    rows = []
    for column in columns:
        before_series = before[column] if column in before.columns else None
        after_series = after[column] if column in after.columns else None
        before_missing = _missing_count(before_series)
        after_missing = _missing_count(after_series)
        rows.append({
            "source": source,
            "column": column,
            "rows_before": len(before),
            "missing_before": before_missing if before_series is not None else "",
            "pct_missing_before": (
                round(100 * before_missing / len(before), 2)
                if before_series is not None and len(before) else ""
            ),
            "rows_after": len(after),
            "missing_after": after_missing if after_series is not None else "",
            "pct_missing_after": (
                round(100 * after_missing / len(after), 2)
                if after_series is not None and len(after) else ""
            ),
            "note": "" if before_series is not None else "derived column, no source equivalent",
        })
    return pd.DataFrame(rows)


def _missing_count(series):
    if series is None:
        return ""
    return int(sum(not str(value).strip() or str(value).lower() == "nan" for value in series))


# ---------------------------------------------------------------------------
# Per-source cleaning
# ---------------------------------------------------------------------------


@dataclass
class CleanedSource:
    source: str
    records: pd.DataFrame
    rejected: pd.DataFrame
    groups: pd.DataFrame
    statistics: pd.DataFrame
    steps: list = field(default_factory=list)

    @property
    def matching_records(self):
        """Every valid record; the matcher groups them into match entities."""
        return self.records.loc[self.records["record_status"].ne("excluded_invalid")].copy()

    @property
    def cleaned_records(self):
        """The match-ready table: one canonical row per station, plus the
        Wikipedia rows that carry a separate line membership."""
        return self.records.loc[
            self.records["record_status"].isin(["kept", "station_line_variant"])
        ].copy()


def clean_source(source, osm_detail=None, geonames_alternates=None):
    raw = load_shared(source)
    prepared = prepare_records(source, raw, osm_detail, geonames_alternates)
    prepared["missing_fields"] = [missing_fields(row) for _, row in prepared.iterrows()]
    prepared["missing_field_count"] = prepared["missing_fields"].map(
        lambda value: len([part for part in value.split(";") if part])
    )
    prepared["invalid_reason"] = [invalid_reason(row) for _, row in prepared.iterrows()]

    rejected_rows = []
    for index, row in prepared.loc[prepared["invalid_reason"].ne("")].iterrows():
        rejected_rows.append({
            "source": source,
            "original_record_id": row["source_record_id"],
            "record_category": "invalid_record",
            "reject_reason": row["invalid_reason"],
            "canonical_record_id": "",
            "source_line": row["line"],
            "station_name": row["match_name_ar"] or row["match_name_en"],
            "latitude": row["lat"],
            "longitude": row["lon"],
        })
    prepared.loc[prepared["invalid_reason"].ne(""), "record_status"] = "excluded_invalid"

    groups = pd.DataFrame()
    if source == "OSM":
        prepared, groups = review_osm_groups(prepared, CLEANING["name_similarity_min"])
    else:
        key = "station_key" if source == "Wikipedia" else "source_record_id"
        prepared["match_entity_id"] = prepared[key].map(lambda value: f"{source}:{value}")

    valid = prepared.loc[prepared["record_status"].ne("excluded_invalid")].copy()
    valid = mark_exact_duplicates(valid)
    prepared.loc[valid.index, ["record_status", "canonical_record_id", "duplicate_reason"]] = valid[
        ["record_status", "canonical_record_id", "duplicate_reason"]
    ].values

    if source == "OSM":
        prepared = mark_group_representations(prepared)

    if source == "Wikipedia":
        # Interchange rows share a station key and point on several lines; they
        # are station-line variants of one station, not duplicates.
        for entity, group in prepared.groupby("match_entity_id"):
            if len(group) < 2:
                continue
            canonical = sorted(group["source_record_id"])[0]
            for index, row in group.iterrows():
                if row["source_record_id"] != canonical and row["record_status"] == "kept":
                    prepared.at[index, "record_status"] = "station_line_variant"
                    prepared.at[index, "canonical_record_id"] = canonical
            groups = pd.concat([groups, pd.DataFrame([{
                "duplicate_group": entity,
                "review_type": "wikipedia_station_key",
                "sources": "Wikipedia",
                "record_count": len(group),
                "record_ids": ";".join(group["source_record_id"]),
                "station_names": ";".join(sorted(set(group["name_en"]))),
                "station_types": "subway",
                "lines": "|".join(sorted(set(group["line"]))),
                "max_distance_m": 0.0,
                "name_clusters": 1,
                "decision": "station_line_variants_kept",
                "reason": "same station and point on several lines; one station, one row per line",
            }])], ignore_index=True)

    duplicates = prepared.loc[prepared["record_status"].eq("duplicate_of_canonical")]
    for _, row in duplicates.iterrows():
        rejected_rows.append({
            "source": source,
            "original_record_id": row["source_record_id"],
            "record_category": "duplicate_record",
            "reject_reason": row["duplicate_reason"] or "duplicate_of_canonical_record",
            "canonical_record_id": row["canonical_record_id"],
            "source_line": row["line"],
            "station_name": row["match_name_ar"] or row["match_name_en"],
            "latitude": row["lat"],
            "longitude": row["lon"],
        })

    rejected = pd.DataFrame(rejected_rows, columns=[
        "source", "original_record_id", "record_category", "reject_reason",
        "canonical_record_id", "source_line", "station_name", "latitude", "longitude",
    ])

    detail_columns = {
        "OSM": ["physical_station_group", "public_transport", "relevance_status"],
        "Wikipedia": ["station_key", "opening_date", "coordinate_status"],
        "GeoNames": ["feature_type", "name_asciiname", "admin1_code"],
    }[source]
    prepared["source_detail"] = prepared[detail_columns].astype(str).agg("|".join, axis=1)

    records = prepared[[*CLEAN_COLUMNS, "invalid_reason", "duplicate_reason"]].copy()
    for column in ("alias_names_ar", "alias_names_en"):
        records[column] = records[column].fillna("")
    statistics = missing_statistics(source, raw, records, CLEAN_COLUMNS)
    steps = _source_steps(source, raw, records, groups)
    return CleanedSource(source, records, rejected, groups, statistics, steps)


def _source_steps(source, raw, records, groups):
    """Changelog rows for the steps this module performed, counted from data."""
    steps = []
    if source == "GeoNames":
        folded = int(sum(
            (row["match_name_en"] and row["name_en_normalized"]
             and row["name_en_normalized"] != normalize_english(row["match_name_en"]))
            for _, row in records.iterrows()
        ))
        steps.append({
            "source": source, "step": "person 4 name standardisation",
            "column": "name_en_normalized",
            "rule": "fold Latin diacritics and drop the transliterated 'mahattat' before the shared English normaliser",
            "rows_affected": folded,
            "before_example": "Maḩaţţat Wardān",
            "after_example": "wardan",
        })
    if source == "OSM":
        derived = int(records["match_name_ar_source"].eq("OSM primary name tag (Arabic script)").sum())
        steps.append({
            "source": source, "step": "person 4 name completion",
            "column": "match_name_ar",
            "rule": "use the primary name tag when it is Arabic script and no name:ar tag was supplied; original name_ar is unchanged",
            "rows_affected": derived,
            "before_example": "node_314636753 name_ar empty, primary name العبور",
            "after_example": "match_name_ar العبور, source recorded per row",
        })
        confirmed = int(groups["decision"].eq("group_confirmed").sum())
        split = int(groups["decision"].str.startswith("split").sum())
        steps.append({
            "source": source, "step": "person 4 duplicate review",
            "column": "physical_station_group",
            "rule": "confirm provisional groups that agree on one name inside the group radius; split the rest into name clusters",
            "rows_affected": confirmed + split,
            "before_example": f"{len(groups)} provisional groups",
            "after_example": f"{confirmed} confirmed, {split} split",
        })
    steps.append({
        "source": source, "step": "person 4 record status",
        "column": "record_status",
        "rule": "every source record keeps a status: matched, kept_unmatched, duplicate_of_canonical, station_line_variant or excluded_invalid",
        "rows_affected": len(records),
        "before_example": "",
        "after_example": str(records["record_status"].value_counts().to_dict()),
    })
    return steps


def clean_all():
    osm_detail = load_osm_detail()
    geonames_alternates = load_geonames_alternates()
    return {
        "GeoNames": clean_source("GeoNames", geonames_alternates=geonames_alternates),
        "OSM": clean_source("OSM", osm_detail=osm_detail),
        "Wikipedia": clean_source("Wikipedia"),
    }
