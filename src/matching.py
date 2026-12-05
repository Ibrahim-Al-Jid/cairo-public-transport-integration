"""Person 4: name similarity and geographic distance matching.

The rules follow the phase brief: a pair is a candidate only when the names are
similar enough, and it is accepted only when the names and the distance agree
and the mode and line evidence do not contradict each other. Nothing is
accepted on proximity alone or on a name alone. Thresholds come from
config.yaml under ``matching``.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from itertools import combinations

import pandas as pd
from rapidfuzz import fuzz

from .cairo_conventions import CONFIG
from .cleaning import CLEANING, MATCHING, SOURCES, UNKNOWN_MODES

EARTH_RADIUS_M = 6_371_000.0

# Station types that describe the same kind of place. GeoNames tags Cairo metro
# stations as RSTN (railway station) while OSM tags them as subway, so rail
# types are compared as one family; bus, monorail and ferry stay separate.
MODE_FAMILY = {
    "subway": "rail",
    "train": "rail",
    "light_rail": "rail",
    "tram": "rail",
    "monorail": "monorail",
    "bus": "bus",
    "ferry": "ferry",
}
MATCH_STATUSES = ("accepted", "needs_review", "rejected")
STATUS_BY_DECISION = {
    "accepted": "accepted",
    "needs_review": "needs_review",
    "rejected": "rejected",
}


def haversine_m(lat1, lon1, lat2, lon2):
    """Great-circle distance in metres between two WGS84 points."""
    first, second = math.radians(lat1), math.radians(lat2)
    delta_lat = second - first
    delta_lon = math.radians(lon2 - lon1)
    h = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(first) * math.cos(second) * math.sin(delta_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def name_similarity_score(left, right):
    """RapidFuzz ratio on two already normalised names, as a 0-1 score."""
    if not left or not right:
        return 0.0
    return fuzz.ratio(left, right) / 100.0


def _usable(name):
    return len(str(name).replace(" ", "")) >= 3


# ---------------------------------------------------------------------------
# Entities
# ---------------------------------------------------------------------------


@dataclass
class Entity:
    entity_id: str
    source: str
    record_ids: list
    display_name_ar: str
    display_name_en: str
    names_ar: list
    names_en: list
    modes: set
    lines: set
    lat: float | None
    lon: float | None
    station_type: str
    coordinate_method: str = "record"
    record_count: int = 1

    @property
    def has_coordinates(self):
        return self.lat is not None and self.lon is not None

    @property
    def known_modes(self):
        return {mode for mode in self.modes if mode not in UNKNOWN_MODES}

    @property
    def representative_record_id(self):
        return sorted(self.record_ids)[0]


def build_entities(records_by_source):
    """One entity per match group: a Wikipedia station, a GeoNames record, or a
    reviewed OSM physical group."""
    entities = {}
    for source in SOURCES:
        frame = records_by_source[source]
        for entity_id, group in frame.groupby("match_entity_id", sort=True):
            names_ar, names_en = set(), set()
            for _, row in group.iterrows():
                for name in [row["match_name_ar"], *str(row["alias_names_ar"]).split(";")]:
                    normalized = _normalize_name(source, name, arabic=True)
                    if normalized and _usable(normalized):
                        names_ar.add(normalized)
                for name in [row["match_name_en"], *str(row["alias_names_en"]).split(";")]:
                    normalized = _normalize_name(source, name, arabic=False)
                    if normalized and _usable(normalized):
                        names_en.add(normalized)
            points = [
                (float(row["lat"]), float(row["lon"]))
                for _, row in group.iterrows() if row["has_coordinates"]
            ]
            if points:
                lat = round(sum(point[0] for point in points) / len(points), 7)
                lon = round(sum(point[1] for point in points) / len(points), 7)
                method = "record" if len(points) == 1 else f"mean_of_{len(points)}_records"
            else:
                lat = lon = None
                method = "missing"
            display_ar = next((value for value in group["match_name_ar"] if value), "")
            display_en = next((value for value in group["match_name_en"] if value), "")
            modes = {mode for value in group["transport_mode"] for mode in str(value).split("|") if mode}
            lines = {line for line in group["line"] if line}
            entities[entity_id] = Entity(
                entity_id=entity_id,
                source=source,
                record_ids=list(group["source_record_id"]),
                display_name_ar=display_ar,
                display_name_en=display_en,
                names_ar=sorted(names_ar),
                names_en=sorted(names_en),
                modes=modes,
                lines=lines,
                lat=lat,
                lon=lon,
                station_type="|".join(sorted(set(group["station_type"]))),
                coordinate_method=method,
                record_count=len(group),
            )
    return entities


def _normalize_name(source, value, arabic):
    from .cleaning import normalize_arabic_name, normalize_english_name

    if not value:
        return ""
    return normalize_arabic_name(value) if arabic else normalize_english_name(value) or ""


def best_name_match(left, right):
    """Highest similarity across the Arabic pair and the Latin pair."""
    best = (0.0, "", "", "")
    for language, names_left, names_right in (
        ("ar", left.names_ar, right.names_ar),
        ("latin", left.names_en, right.names_en),
    ):
        for first in names_left:
            for second in names_right:
                score = name_similarity_score(first, second)
                if score > best[0]:
                    best = (score, language, first, second)
    return best


# ---------------------------------------------------------------------------
# Decision rules
# ---------------------------------------------------------------------------


def line_conflict(left, right):
    return bool(left.lines and right.lines and not (left.lines & right.lines))


def mode_conflict(left, right):
    left_families = {MODE_FAMILY.get(mode, mode) for mode in left.known_modes}
    right_families = {MODE_FAMILY.get(mode, mode) for mode in right.known_modes}
    return bool(left_families and right_families and not (left_families & right_families))


def decide(distance_m, score, left, right):
    """Return (match_status, decision_reason) for one candidate pair."""
    if distance_m is None:
        return "needs_review", "missing_coordinates_distance_not_assumed"
    if distance_m >= MATCHING["max_distance_m"]:
        return "rejected", f"distance_at_or_above_{MATCHING['max_distance_m']}m"
    if score < MATCHING["name_similarity_min"]:
        return "rejected", "low_name_similarity"
    if line_conflict(left, right):
        return "needs_review", "conflicting_line_evidence"
    if mode_conflict(left, right):
        return "needs_review", "conflicting_station_type"
    if score >= MATCHING["exact_name_similarity"]:
        return "accepted", "exact_normalized_name_within_distance"
    if (score >= MATCHING["auto_accept_name_similarity"]
            and distance_m <= MATCHING["auto_accept_max_distance_m"]):
        return "accepted", "high_name_similarity_within_distance_limit"
    return "needs_review", "similar_name_requires_manual_review"


# ---------------------------------------------------------------------------
# Candidate generation
# ---------------------------------------------------------------------------


def _within_window(lat1, lon1, lat2, lon2, radius):
    """Cheap degree window before the exact haversine calculation."""
    return (
        abs(lat1 - lat2) <= radius / 110_000
        and abs(lon1 - lon2) <= radius / 94_000
    )


def candidate_rows(entities):
    """All name-similar pairs inside the candidate radius, plus name-only pairs
    for records without coordinates."""
    rows = []
    radius = MATCHING["candidate_radius_m"]
    for source_a, source_b in combinations(SOURCES, 2):
        left = [e for e in entities.values() if e.source == source_a]
        right = [e for e in entities.values() if e.source == source_b]
        for a in left:
            for b in right:
                if a.has_coordinates and b.has_coordinates:
                    if not _within_window(a.lat, a.lon, b.lat, b.lon, radius):
                        continue
                    distance = haversine_m(a.lat, a.lon, b.lat, b.lon)
                    if distance >= radius:
                        continue
                elif (a.names_ar and b.names_ar) or (a.names_en and b.names_en):
                    distance = None
                else:
                    continue
                score, language, name_a, name_b = best_name_match(a, b)
                # Inside the acceptance window every pair is recorded, so that a
                # pair rejected for a weak name is documented rather than hidden.
                # Beyond it only name-similar pairs are worth reviewing.
                if distance is not None and distance >= MATCHING["max_distance_m"]:
                    if score < MATCHING["name_similarity_min"]:
                        continue
                if distance is None and score < MATCHING["exact_name_similarity"]:
                    continue
                status, reason = decide(distance, score, a, b)
                rows.append({
                    "entity_id_a": a.entity_id,
                    "entity_id_b": b.entity_id,
                    "source_a": source_a,
                    "source_b": source_b,
                    "record_id_a": a.representative_record_id,
                    "record_id_b": b.representative_record_id,
                    "record_ids_a": ";".join(sorted(a.record_ids)),
                    "record_ids_b": ";".join(sorted(b.record_ids)),
                    "station_name_a": a.display_name_ar or a.display_name_en,
                    "station_name_b": b.display_name_ar or b.display_name_en,
                    "normalized_name_a": name_a,
                    "normalized_name_b": name_b,
                    "name_language": language,
                    "name_similarity_score": round(score, 4),
                    "distance_m": "" if distance is None else round(distance, 3),
                    "station_type_a": a.station_type,
                    "station_type_b": b.station_type,
                    "line_a": "|".join(sorted(a.lines)),
                    "line_b": "|".join(sorted(b.lines)),
                    "record_count_a": a.record_count,
                    "record_count_b": b.record_count,
                    "match_status": status,
                    "decision_reason": reason,
                })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Ambiguity, grouping and mapping
# ---------------------------------------------------------------------------


def resolve_ambiguity(candidates):
    """Keep only mutual best candidates as accepted.

    When a station has several plausible candidates in the same other source,
    the best-supported one stays accepted and the others go to the manual
    review queue with the reason that names the competition.
    """
    candidates = candidates.copy()
    accepted = candidates["match_status"].eq("accepted")
    pairs = candidates.loc[accepted]
    if pairs.empty:
        return candidates

    def rank(row):
        return (-row["name_similarity_score"], float(row["distance_m"]))

    best_for_right, best_for_left = {}, {}
    for _, row in pairs.iterrows():
        right_key = (row["entity_id_b"], row["source_a"])
        left_key = (row["entity_id_a"], row["source_b"])
        best_for_right[right_key] = min(best_for_right.get(right_key, rank(row)), rank(row))
        best_for_left[left_key] = min(best_for_left.get(left_key, rank(row)), rank(row))
    competition_left = pairs.groupby(["entity_id_a", "source_b"]).size()
    competition_right = pairs.groupby(["entity_id_b", "source_a"]).size()

    for index, row in pairs.iterrows():
        mutual = (
            rank(row) == best_for_right[(row["entity_id_b"], row["source_a"])]
            and rank(row) == best_for_left[(row["entity_id_a"], row["source_b"])]
        )
        if mutual:
            continue
        crowded = (
            competition_left.get((row["entity_id_a"], row["source_b"]), 1) > 1
            or competition_right.get((row["entity_id_b"], row["source_a"]), 1) > 1
        )
        candidates.at[index, "match_status"] = "needs_review"
        candidates.at[index, "decision_reason"] = (
            "multiple_candidates_same_source" if crowded else "competing_candidate"
        )
    return candidates


def build_groups(candidates, entities):
    """Merge accepted pairs into groups. A group is only formed when every pair
    of entities inside it has its own accepted evidence, so a chain of weak
    links can never merge two different stations."""
    accepted = candidates.loc[candidates["match_status"].eq("accepted")].copy()
    accepted["_rank"] = list(zip(-accepted["name_similarity_score"], accepted["distance_m"].astype(float)))
    edges = {frozenset((row.entity_id_a, row.entity_id_b)) for row in accepted.itertuples()}
    cluster_of = {entity_id: {entity_id} for entity_id in entities}
    for row in accepted.sort_values("_rank").itertuples():
        left = cluster_of[row.entity_id_a]
        right = cluster_of[row.entity_id_b]
        if left is right:
            continue
        if any(frozenset((a, b)) not in edges for a in left for b in right):
            candidates.loc[
                (candidates["entity_id_a"].eq(row.entity_id_a) & candidates["entity_id_b"].eq(row.entity_id_b))
                | (candidates["entity_id_a"].eq(row.entity_id_b) & candidates["entity_id_b"].eq(row.entity_id_a)),
                ["match_status", "decision_reason"],
            ] = ("needs_review", "cluster_requires_direct_evidence")
            continue
        merged = left | right
        for entity_id in merged:
            cluster_of[entity_id] = merged

    groups = {}
    seen = set()
    order = sorted(entities, key=lambda key: (SOURCES.index(entities[key].source), key))
    for entity_id in order:
        cluster = cluster_of[entity_id]
        if entity_id in seen:
            continue
        members = sorted(cluster, key=lambda key: (SOURCES.index(entities[key].source), key))
        seen.update(members)
        groups[entity_id] = members
    return groups


def assign_group_ids(groups):
    identifiers = {}
    for position, (anchor, members) in enumerate(groups.items(), start=1):
        identifier = f"MATCH-{position:04d}"
        for member in members:
            identifiers[member] = identifier
    return identifiers


def build_mapping(cleaned, entities, group_ids, candidates):
    """One row per original record with its final status and match group."""
    group_sources = {}
    for entity_id, group_id in group_ids.items():
        group_sources.setdefault(group_id, set()).add(entities[entity_id].source)
    matched_entities = {
        entity_id for entity_id, group_id in group_ids.items()
        if len(group_sources[group_id]) > 1
    }
    pending = set(
        candidates.loc[candidates["match_status"].eq("needs_review"), "entity_id_a"]
    ) | set(candidates.loc[candidates["match_status"].eq("needs_review"), "entity_id_b"])
    rejected_only = set(candidates.loc[candidates["match_status"].eq("rejected"), "entity_id_a"]) | set(
        candidates.loc[candidates["match_status"].eq("rejected"), "entity_id_b"]
    )
    rows = []
    for source in SOURCES:
        frame = cleaned[source].records
        for _, row in frame.iterrows():
            entity_id = row["match_entity_id"]
            status = row["record_status"]
            if status == "excluded_invalid":
                match_status = "excluded"
                group_id = ""
            elif status in {"duplicate_of_canonical", "station_line_variant"}:
                match_status = status
                group_id = group_ids.get(entity_id, "")
            elif entity_id in matched_entities:
                match_status = "cross_source_match"
                group_id = group_ids[entity_id]
            else:
                match_status = "single_source"
                group_id = group_ids.get(entity_id, "")
            rows.append({
                "source": source,
                "source_record_id": row["source_record_id"],
                "match_entity_id": entity_id,
                "match_group_id": group_id,
                "record_status": status,
                "match_status": match_status,
                "canonical_record_id": row["canonical_record_id"],
                "station_name_ar": row["match_name_ar"],
                "station_name_en": row["match_name_en"],
                "line": row["line"],
                "station_type": row["station_type"],
                "transport_mode": row["transport_mode"],
                "latitude": row["lat"],
                "longitude": row["lon"],
                "needs_manual_review": entity_id in pending,
            })
    return pd.DataFrame(rows)


def unmatched_rows(mapping, entities):
    """Valid records with no cross-source match, with the reason they have none."""
    rows = []
    for _, row in mapping.loc[mapping["match_status"].eq("single_source")].iterrows():
        entity = entities.get(row["match_entity_id"])
        if entity is None:
            continue
        if not entity.names_ar and not entity.names_en:
            reason = "no_name_to_match"
        elif not entity.has_coordinates:
            reason = "missing_coordinates"
        elif row["needs_manual_review"]:
            reason = "candidate_pending_manual_review"
        else:
            reason = "no_candidate_within_radius_or_similarity"
        rows.append({
            "source": row["source"],
            "source_record_id": row["source_record_id"],
            "match_entity_id": row["match_entity_id"],
            "match_group_id": row["match_group_id"],
            "station_name_ar": row["station_name_ar"],
            "station_name_en": row["station_name_en"],
            "line": row["line"],
            "station_type": row["station_type"],
            "transport_mode": row["transport_mode"],
            "latitude": row["latitude"],
            "longitude": row["longitude"],
            "why_unmatched": reason,
            "note": "kept as a valid single-source station; an unmatched station is not an error",
        })
    return pd.DataFrame(rows)
