"""Link the three frozen Cairo transport handoffs and retain source evidence."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import combinations, product
import hashlib
import json
import math
import re
import unicodedata

import pandas as pd

from .cairo_conventions import (
    CONFIG, CSV_ENCODING, PROJECT_ROOT, has_arabic_letter, in_team_bbox,
    normalize_arabic, normalize_english, shared_line_from_osm,
)
from .phase1 import verify

SOURCES = ("Wikipedia", "OSM", "GeoNames")
SETTINGS = CONFIG["integration"]
DATA = PROJECT_ROOT / "data/interim"
OUTPUT = DATA / "integration"
REPORTS = PROJECT_ROOT / "reports"
TARGET_MODES = {"subway", "monorail", "bus"}
PRIMARY_TAGS = {"station", "halt", "bus_station"}


@dataclass
class Entity:
    source: str
    key: str
    rows: list
    representative: dict
    aliases: dict
    modes: set
    lines: set

    @property
    def point(self):
        return self.representative["lat"], self.representative["lon"]


def read_csv(path, ids=()):
    return pd.read_csv(path, encoding=CSV_ENCODING, keep_default_na=False,
                       dtype={key: str for key in ids})


def distance(a, b):
    """Haversine distance in metres on a sphere with a 6,371 km radius."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 12_742_000 * math.asin(min(1, math.sqrt(h)))


def alias_key(value):
    if has_arabic_letter(value):
        return "ar", normalize_arabic(value)
    value = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))
    value = normalize_english(re.sub(r"\bmahattat\b", " ", value, flags=re.I)) or ""
    return "latin", value


def aliases(rows):
    names = {"ar": set(), "latin": set()}
    for row in rows:
        for text in row["aliases"]:
            lang, name = alias_key(text)
            if name and sum(letter.isalpha() for letter in name) >= 3:
                names[lang].add(name)
    return names


def representative_rank(row):
    return (not row["station_feature"], not (row["name_ar"] and row["name_en"]),
            not (row["name_ar"] or row["name_en"]), row["source_record_id"])


def entity(source, key, rows):
    rep = min(rows, key=representative_rank)
    return Entity(source, key, rows, rep, aliases(rows),
                  set().union(*(r["modes"] for r in rows)),
                  {r["line"] for r in rows if r["line"]})


def load_sources():
    groups = {}
    for source in SOURCES:
        folder = source.lower()
        groups[source] = read_csv(DATA / folder / f"{folder}_shared_view.csv",
                                  ("source_record_id", "opening_date")).to_dict("records")
    geo = read_csv(DATA / "geonames/geonames_cleaned.csv", ("Geographic ID",))
    geo_names = geo.set_index("Geographic ID")["Alternate Names"].to_dict()
    osm = read_csv(DATA / "osm/osm_stations.csv", ("station_id",)).set_index("station_id")
    details = osm.to_dict("index")
    for source, rows in groups.items():
        for row in rows:
            row.update(station_feature=True, construction=False)
            row["lat"], row["lon"] = (float(row[c]) if row[c] != "" else math.nan for c in ("lat", "lon"))
            row["aliases"] = [row["name_ar"], row["name_en"]]
            if source == "Wikipedia":
                row["modes"] = {"subway"}
            elif source == "GeoNames":
                row["aliases"] += [row["name_asciiname"], *geo_names[row["source_record_id"]].split(",")]
                code = row["feature_type"]
                modes = {"MTRO": "subway", "BUSTN": "bus", "BUSTP": "bus", "RSTN": "train", "RSTP": "rail_stop"}
                bus_hint = any(re.search(r"\b(bus|autostop|at[a-z]*bis|ut[a-z]*bis)\b|اتوب[ي]?س|أتوبيس",
                                         name, re.I) for name in row["aliases"])
                row["modes"] = {modes.get(code, "bus" if bus_hint else "terminal")}
            else:
                info = details[row["source_record_id"]]
                row["modes"] = set(row["station_type"].split(";"))
                row["group"] = info["physical_station_group"] or row["source_record_id"]
                tags = json.loads(info["tags"])
                row["wikidata"] = tags.get("wikidata", "")
                row["construction"] = str(info["is_under_construction"]).casefold() == "true"
                row["station_feature"] = any(info[k] in PRIMARY_TAGS for k in ("public_transport", "railway", "amenity"))
                for name in ("alt_name_ar", "alt_name_en", "alt_name", "official_name", "old_name"):
                    row["aliases"] += info[name].split(";")
    return groups


def source_entities(groups):
    wiki_rows, osm_rows = defaultdict(list), defaultdict(list)
    for row in groups["Wikipedia"]:
        wiki_rows[row["station_key"]].append(row)
    for row in groups["OSM"]:
        osm_rows[row["group"]].append(row)

    osm_entities = []
    for group in osm_rows.values():
        # Phase 1 groups are search blocks. Distinct station features anchor distinct bins.
        features = defaultdict(list)
        for row in group:
            features[row["source_record_id"]].append(row)
        anchors = []
        for raw_id, rows in sorted(features.items(), key=lambda pair: representative_rank(pair[1][0])):
            current = entity("OSM", raw_id, rows)
            a = current.representative
            eligible = [
                (distance(current.point, anchor.point), anchor)
                for anchor in anchors
                if (not a["station_feature"] or (
                    a["wikidata"] and a["wikidata"] == anchor.representative["wikidata"]
                ))
                and a["construction"] == anchor.representative["construction"]
                and current.modes == anchor.modes
                and any(current.aliases[lang] & anchor.aliases[lang] for lang in current.aliases)
                and (not current.lines or not anchor.lines or current.lines & anchor.lines)
                and fence(current.point) and fence(anchor.point)
            ]
            viable = [anchor for metres, anchor in eligible if metres <= (
                SETTINGS["osm_shared_id_radius_m"] if a["station_feature"] else SETTINGS["osm_group_radius_m"]
            )]
            if len(viable) == 1:
                viable[0].rows.extend(rows)
                viable[0].lines.update(current.lines)
            else:
                anchors.append(current)
        osm_entities.extend(entity("OSM", a.key, a.rows) for a in anchors)
    return {
        "Wikipedia": [entity("Wikipedia", key, rows) for key, rows in sorted(wiki_rows.items())],
        "OSM": osm_entities,
        "GeoNames": [entity("GeoNames", row["source_record_id"], [row]) for row in groups["GeoNames"]],
    }


def fence(point):
    return in_team_bbox(*point)


def name_score(a, b):
    best = (0., "", "", "")
    for lang in ("ar", "latin"):
        for x, y in product(sorted(a.aliases[lang]), sorted(b.aliases[lang])):
            score = SequenceMatcher(None, x, y, autojunk=False).ratio()
            if score > best[0]:
                best = score, lang, x, y
    return best


def compatibility(a, b):
    if a.lines and b.lines and not (a.lines & b.lines):
        return "conflicting_reported_lines"
    if any(e.source == "OSM" and e.representative["construction"] for e in (a, b)):
        return "construction_needs_confirmation"
    if a.modes & b.modes:
        return "compatible"
    if (a.modes | b.modes) & {"terminal", "rail_stop", "rail_unspecified", "unknown"}:
        return "mode_needs_confirmation"
    return "conflicting_modes"


def candidate_rows(entities):
    rows = []
    radius = SETTINGS["audit_distance_m"]
    for left, right in combinations(SOURCES, 2):
        for a in entities[left]:
            lat1, lon1 = a.point
            if not fence(a.point):
                continue
            for b in entities[right]:
                lat2, lon2 = b.point
                if (abs(lat1-lat2) > radius / 110_000 or abs(lon1-lon2) > radius / 94_000
                        or not fence(b.point)):
                    continue
                d = distance(a.point, b.point)
                if d >= radius:
                    continue
                score, lang, x, y = name_score(a, b)
                if d >= SETTINGS["max_distance_m"] and score < SETTINGS["review_name_score"]:
                    continue
                rule = compatibility(a, b)
                if d >= SETTINGS["max_distance_m"]:
                    decision, reason = "rejected", "distance_at_or_above_limit"
                elif rule.startswith("conflicting") and score >= SETTINGS["review_name_score"]:
                    decision, reason = "review", rule
                elif rule.startswith("conflicting") or score < SETTINGS["review_name_score"]:
                    decision, reason = "rejected", rule if rule.startswith("conflicting") else "low_name_similarity"
                elif rule in {"mode_needs_confirmation", "construction_needs_confirmation"}:
                    decision, reason = "review", rule
                elif score == 1. or (score >= SETTINGS["auto_name_score"] and d < SETTINGS["auto_fuzzy_max_distance_m"]):
                    decision, reason = "eligible", "high_name_similarity_and_distance"
                else:
                    decision, reason = "review", "similar_name_needs_review"
                rows.append({
                    "left_source": left, "right_source": right,
                    "left_entity_id": a.key, "right_entity_id": b.key,
                    "left_record_id": a.representative["source_record_id"],
                    "right_record_id": b.representative["source_record_id"],
                    "left_name": a.representative["name_ar"] or a.representative["name_en"],
                    "right_name": b.representative["name_ar"] or b.representative["name_en"],
                    "left_alias": x, "right_alias": y, "name_language": lang,
                    "left_modes": "|".join(sorted(a.modes)), "right_modes": "|".join(sorted(b.modes)),
                    "left_lines": "|".join(sorted(a.lines)), "right_lines": "|".join(sorted(b.lines)),
                    "left_lat": lat1, "left_lon": lon1, "right_lat": lat2, "right_lon": lon2,
                    "name_score": score, "distance_m": d, "compatibility": rule,
                    "decision": decision, "reason": reason,
                })
    return pd.DataFrame(rows)


def keys(row):
    return (row["left_source"], row["left_entity_id"]), (row["right_source"], row["right_entity_id"])


def apply_review_decisions(candidates):
    candidates["decision_origin"] = "rule"
    candidates["review_evidence"] = ""
    reviews = read_csv(REPORTS / "integration_review_decisions.csv", ("left_entity_id", "right_entity_id"))
    lookup_columns = ["left_source", "left_entity_id", "right_source", "right_entity_id"]
    lookup = {tuple(row): i for i, row in enumerate(candidates[lookup_columns].itertuples(index=False, name=None))}
    if reviews.duplicated(lookup_columns).any():
        raise ValueError("Duplicate recorded review decisions.")
    for _, review in reviews.iterrows():
        key = tuple(review[c] for c in lookup_columns)
        if key not in lookup:
            raise ValueError(f"Review decision does not match a current candidate: {key}")
        i = lookup[key]
        row = candidates.loc[i]
        if (review.decision not in {"accept", "reject"} or not review.evidence or
                (review.decision == "accept" and (
                    row.distance_m >= SETTINGS["max_distance_m"]
                    or row.name_score < SETTINGS["review_name_score"]
                    or row.compatibility not in {"compatible", "mode_needs_confirmation"}
                ))):
            raise ValueError(f"Review decision violates source evidence or matching limits: {key}")
        candidates.loc[i, ["decision", "reason", "decision_origin", "review_evidence"]] = (
            "manual_eligible" if review.decision == "accept" else "rejected",
            "recorded_evidence_review", "recorded_review", review.evidence,
        )


def resolve(candidates, entities):
    index = {(e.source, e.key): e for source in SOURCES for e in entities[source]}
    components = {key: {key} for key in index}
    contenders = defaultdict(list)
    for i, row in candidates.iterrows():
        if row.decision != "rejected" and row.compatibility == "compatible":
            a, b = keys(row)
            contenders[(a, b[0])].append(i)
            contenders[(b, a[0])].append(i)

    def rank(i):
        row = candidates.loc[i]
        return (-row.name_score, row.distance_m, i)

    for indexes in contenders.values():
        indexes.sort(key=rank)

    approved = list(candidates.index[candidates.decision.eq("manual_eligible")])
    reserved = set()
    for i in approved:
        a, b = keys(candidates.loc[i])
        slots = {(a, b[0]), (b, a[0])}
        if slots & reserved:
            raise ValueError("Recorded review decisions claim the same source-pair entity twice.")
        reserved.update(slots)
    for i in candidates.index[candidates["decision"] == "eligible"]:
        row = candidates.loc[i]
        a, b = keys(row)
        sides = (contenders[(a, b[0])], contenders[(b, a[0])])
        if (a, b[0]) not in reserved and (b, a[0]) not in reserved and all(group[0] == i and (len(group) == 1 or
               row.name_score - candidates.at[group[1], "name_score"] >= SETTINGS["ambiguity_margin"] - 1e-12)
               for group in sides):
            approved.append(i)
        else:
            candidates.loc[i, ["decision", "reason"]] = ("review", "competing_candidate")

    edges = {frozenset(keys(candidates.loc[i])) for i in approved}
    for i in sorted(approved, key=lambda i: (candidates.at[i, "decision_origin"] != "recorded_review", *rank(i))):
        a, b = keys(candidates.loc[i])
        left, right = components[a], components[b]
        union = left | right
        if len({k[0] for k in union}) != len(union) or any(
            frozenset((x, y)) not in edges for x, y in combinations(union, 2)
        ):
            candidates.loc[i, ["decision", "reason"]] = ("review", "cluster_requires_direct_evidence")
            continue
        for key in union:
            components[key] = union
        candidates.loc[i, "decision"] = "accepted"
    if candidates.loc[candidates.decision_origin.eq("recorded_review") & candidates.reason.eq(
        "cluster_requires_direct_evidence"), "decision"].eq("review").any():
        raise ValueError("Recorded acceptance conflicts with the complete-link cluster rule.")
    return index, components


def build_tables(candidates, index, components):
    selected = set()
    lookup = {}
    station_rows, crosswalk, evidence = [], [], []
    review_entities = {key for _, row in candidates.loc[candidates.decision.eq("review")].iterrows()
                       for key in keys(row)}
    for key in sorted(index, key=lambda k: (SOURCES.index(k[0]), k[1])):
        if key in selected:
            continue
        members = sorted(components[key], key=lambda k: (SOURCES.index(k[0]), k[1]))
        selected.update(members)
        ranked = [index[k] for k in members]
        preferred = ranked[0]
        station_id = "CAI-" + hashlib.sha256(f"{preferred.source}:{preferred.key}".encode()).hexdigest()[:16]
        modes = set().union(*(e.modes for e in ranked))
        if modes & TARGET_MODES:
            scope = "target_mode"
        elif modes & {"unknown", "terminal", "rail_stop", "rail_unspecified"}:
            scope = "scope_review"
        else:
            scope = "outside_target_modes"
        names = {}
        for lang in ("ar", "en"):
            col = f"name_{lang}"
            name = next(((r[col], e.source, r["source_record_id"]) for e in ranked
                         for r in sorted(e.rows, key=representative_rank) if r[col]), ("", "", ""))
            names.update({col: name[0], f"{col}_source": name[1], f"{col}_record_id": name[2]})
        station_rows.append({
            "station_id": station_id, **names, "lat": preferred.point[0], "lon": preferred.point[1],
            "coordinate_source": preferred.source,
            "coordinate_record_id": preferred.representative["source_record_id"],
            "mode_evidence": "|".join(sorted(modes)), "scope_status": scope,
            "sources": "|".join(e.source for e in ranked), "source_count": len(ranked),
            "construction_evidence": any(r["construction"] for e in ranked for r in e.rows),
            "match_status": "cross_source" if len(ranked) > 1 else "single_source",
            "has_pending_review": any(k in review_entities for k in members),
        })
        for e in ranked:
            lookup[(e.source, e.key)] = station_id
            for row in e.rows:
                trace = {"station_id": station_id, "source": e.source, "source_entity_id": e.key,
                         "source_record_id": row["source_record_id"], "source_line": row["line"]}
                crosswalk.append({**trace, "source_name_ar": row["name_ar"], "source_name_en": row["name_en"],
                                  "source_lat": row["lat"], "source_lon": row["lon"],
                                  "source_mode": "|".join(sorted(row["modes"])),
                                  "osm_phase1_group": row.get("group", ""),
                                  "source_has_pending_review": (e.source, e.key) in review_entities})
                if row["line"]:
                    evidence.append({**trace, "line_id": row["line"], "source_line_id": row.get("line_id", "") or row["line"],
                                     "opening_date": row.get("opening_date", ""),
                                     "opening_date_precision": row.get("opening_date_precision", "")})
    stations = pd.DataFrame(station_rows)
    trace = pd.DataFrame(crosswalk)
    line_evidence = pd.DataFrame(evidence)
    bridge = line_evidence.groupby(["station_id", "line_id"], as_index=False).agg(
        source_count=("source", "nunique"),
        sources=("source", lambda values: "|".join(sorted(set(values)))),
        evidence_rows=("source_record_id", "size"),
    )
    routes = read_csv(DATA / "osm/osm_routes.csv", ("route_id",))
    routes["integration_line_id"] = routes["line_id"].map(shared_line_from_osm)
    route_counts = routes.groupby("integration_line_id")["route_id"].nunique()
    line_ids = sorted(set(bridge.line_id) | set(route_counts.index))
    station_counts = bridge.groupby("line_id")["station_id"].nunique()
    lines = pd.DataFrame({"line_id": line_ids})
    lines["mode"] = lines["line_id"].map(lambda line: "subway" if re.fullmatch(r"Line \d+", line) else line.split(":")[0])
    lines["station_count"] = lines["line_id"].map(station_counts).fillna(0).astype(int)
    lines["osm_route_relation_count"] = lines["line_id"].map(route_counts).fillna(0).astype(int)
    lines["coverage_status"] = lines["station_count"].map(lambda n: "linked" if n >= 2 else "insufficient_source_links")

    for side in ("left", "right"):
        candidates[f"{side}_station_id"] = [
            lookup[(s, e)] for s, e in zip(candidates[f"{side}_source"], candidates[f"{side}_entity_id"])
        ]

    return {
        "stations": stations,
        "station_source_crosswalk": trace,
        "station_lines": bridge,
        "station_line_evidence": line_evidence,
        "lines": lines,
        "osm_route_line_crosswalk": routes[["route_id", "line_id", "integration_line_id", "route_type"]],
    }


def validate(source_rows, tables, candidates):
    stations = tables["stations"]
    trace = tables["station_source_crosswalk"]
    links = tables["station_lines"]
    evidence = tables["station_line_evidence"]
    lines = tables["lines"]
    accepted = candidates.loc[candidates.decision.eq("accepted")]
    automatic = accepted.loc[accepted.decision_origin.eq("rule")]
    manual = accepted.loc[accepted.decision_origin.eq("recorded_review")]
    input_keys = Counter((source, r["source_record_id"], r["line"]) for source in SOURCES for r in source_rows[source])
    output_keys = Counter(trace[["source", "source_record_id", "source_line"]].itertuples(index=False, name=None))
    expected_evidence = {(s, rec, line) for s, rec, line in input_keys if line}
    observed_evidence = set(evidence[["source", "source_record_id", "line_id"]].itertuples(index=False, name=None))
    coordinates = stations[["lat", "lon"]].itertuples(index=False, name=None)
    checks = {
        "All input station/line rows traceable exactly once": input_keys == output_keys,
        "Station IDs are unique": stations.station_id.is_unique,
        "Every trace row references a station": trace.station_id.isin(stations.station_id).all(),
        "Station source counts reconcile": trace.groupby("station_id").source.nunique().sort_index().equals(
            stations.set_index("station_id").source_count.sort_index()),
        "At most one entity per source per station": trace.groupby(["station_id", "source"]).source_entity_id.nunique().le(1).all(),
        "Each accepted link joins one station under 300 m": (
            accepted.left_station_id.eq(accepted.right_station_id) & accepted.distance_m.lt(300)).all(),
        "Accepted links meet name and compatibility rules": (
            automatic.name_score.ge(SETTINGS["auto_name_score"]) & automatic.compatibility.eq("compatible")).all(),
        "Recorded acceptances provide evidence and meet review limits": (
            manual.review_evidence.ne("") & manual.name_score.ge(SETTINGS["review_name_score"])
            & manual.compatibility.isin(["compatible", "mode_needs_confirmation"])).all(),
        "All reported source-line memberships retained": expected_evidence == observed_evidence,
        "No line evidence row duplicated": not evidence.duplicated(["source", "source_record_id", "line_id"]).any(),
        "Station-line composite key is unique": not links.duplicated(["station_id", "line_id"]).any(),
        "Bridge foreign keys are present": links.station_id.isin(stations.station_id).all() and links.line_id.isin(lines.line_id).all(),
        "Bridge is exactly the distinct source evidence": (
            set(links[["station_id", "line_id"]].itertuples(index=False, name=None))
            == set(evidence[["station_id", "line_id"]].itertuples(index=False, name=None))),
        "All representative coordinates in the team box": all(map(fence, coordinates)),
    }
    checks_frame = pd.DataFrame(checks.items(), columns=["check", "passed"])
    if not checks_frame.passed.all():
        raise ValueError("Integration checks failed: " + ", ".join(checks_frame.loc[~checks_frame.passed, "check"]))
    return checks_frame


def source_summary(groups, entities, tables):
    station_count = tables["stations"].set_index("station_id").source_count
    trace = tables["station_source_crosswalk"]
    result = []
    for source in SOURCES:
        ids = trace.loc[trace.source.eq(source), "station_id"].unique()
        matched = int(station_count.loc[ids].gt(1).sum())
        result.append({"source": source, "input_rows": len(groups[source]), "source_entities": len(entities[source]),
                       "crosswalk_rows": int(trace.source.eq(source).sum()), "matched_entities": matched,
                       "source_only_entities": len(ids)-matched})
    return pd.DataFrame(result)


def pair_summary(tables, candidates):
    index = tables["station_source_crosswalk"].groupby("source").station_id.agg(set).to_dict()
    rows = []
    for a, b in combinations(SOURCES, 2):
        subset = candidates.loc[candidates.left_source.eq(a) & candidates.right_source.eq(b)]
        totals = subset.decision.value_counts()
        rows.append({"left_source": a, "right_source": b, "left_entities": len(index[a]), "right_entities": len(index[b]),
                     "both": len(index[a] & index[b]), "left_only": len(index[a]-index[b]), "right_only": len(index[b]-index[a]),
                     "outer_rows": len(index[a] | index[b]), "candidates": len(subset),
                     "accepted_pairs": int(totals.get("accepted", 0)), "review_pairs": int(totals.get("review", 0)),
                     "rejected_pairs": int(totals.get("rejected", 0))})
    return pd.DataFrame(rows)


def markdown(frame):
    return "\n".join([
        "| " + " | ".join(frame.columns) + " |",
        "| " + " | ".join(["---"] * len(frame.columns)) + " |",
        *["| " + " | ".join(map(str, row)) + " |" for row in frame.itertuples(index=False, name=None)],
    ])


def write_report(tables, source_counts, pair_counts, checks, candidates):
    stations, lines = tables["stations"], tables["lines"]
    text = f"""# Cairo public transport integration

## Inputs and record accounting

The run verified the three frozen raw hashes and used the reviewed Phase 1 CSVs. Wikipedia rows are grouped by their source station key, preserving each original line membership. GeoNames uses its geographic ID. OSM original IDs remain in the crosswalk. Within an existing Phase 1 group, a secondary OSM feature joins a unique anchor only when an alias matches exactly, modes and construction status agree, observed lines are compatible, and distance is within {SETTINGS['osm_group_radius_m']} m. Distinct tagged station features retain separate anchors unless they share a Wikidata ID and agree on name, mode and construction status within the same source group and {SETTINGS['osm_shared_id_radius_m']} m.

{markdown(source_counts)}

## Matching and outer merge counts

Haversine distance is in metres. Acceptance requires strictly less than {SETTINGS['max_distance_m']} m, compatible mode and line evidence, and a mutual preferred candidate. Normalized Arabic aliases are compared with Arabic, and Latin aliases with Latin. Exact names may qualify throughout the 300 m window. Fuzzy names need at least {SETTINGS['auto_name_score']:.2f} and less than {SETTINGS['auto_fuzzy_max_distance_m']} m. The decisions in integration_review_decisions.csv record supporting evidence for reviewed cases. Close competitors within {SETTINGS['ambiguity_margin']:.2f} of the top score are reviewed. Three-source clusters require direct accepted evidence between every pair. Pairs with low similarity are rejected. High-similarity alternatives just beyond 300 m remain visible up to {SETTINGS['audit_distance_m']} m.

{markdown(pair_counts)}

Counts above use source entities. Input line rows remain individually traceable in the crosswalk. The candidate file records {len(candidates):,} decisions. Review rows are unresolved and their records remain represented individually unless independently linked through other accepted evidence.

## Station and line relationships

Stations to lines is many-to-many. The bridge is keyed by station_id and line_id, with {len(tables['station_lines']):,} links. The source evidence has {len(tables['station_line_evidence']):,} rows and preserves Wikipedia's opening dates and precision per source record. Names and coordinates carry source IDs. The station table has {len(stations):,} entities, including {stations.source_count.gt(1).sum():,} supported by multiple sources. Single-source rows include mapped stops and scope-review items. These counts describe integrated entities and source coverage.

{markdown(lines)}

A line with fewer than two evidenced stations is flagged. Bus 990 is retained with zero explicit station links in the saved OSM route. GeoNames supplies no line evidence. OSM captures multiple representations of stops, stations and platforms, so provisional source-only entities can still share a real-world facility. Candidate thresholds are configurable, and ambiguous records remain visible for review. Names and coordinates come from observed records. Fields without source evidence stay blank.

## Integration checks

{markdown(checks)}
"""
    (REPORTS / "integration_report.md").write_text(text, encoding="utf-8")


def run():
    if not 0 < SETTINGS["auto_fuzzy_max_distance_m"] <= SETTINGS["max_distance_m"] <= 300:
        raise ValueError("Matching distances must respect the project limit of 300 m.")
    for source in SOURCES:
        verify(source.lower())
    groups = load_sources()
    entities = source_entities(groups)
    candidates = candidate_rows(entities)
    apply_review_decisions(candidates)
    index, components = resolve(candidates, entities)
    tables = build_tables(candidates, index, components)
    checks = validate(groups, tables, candidates)
    source_counts = source_summary(groups, entities, tables)
    pair_counts = pair_summary(tables, candidates)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(OUTPUT / f"{name}.csv", index=False, encoding=CSV_ENCODING)
    candidates.to_csv(REPORTS / "station_match_review.csv", index=False, encoding=CSV_ENCODING, float_format="%.9f")
    source_counts.to_csv(REPORTS / "integration_source_counts.csv", index=False, encoding=CSV_ENCODING)
    pair_counts.to_csv(REPORTS / "integration_pair_counts.csv", index=False, encoding=CSV_ENCODING)
    checks.to_csv(REPORTS / "integration_checks.csv", index=False, encoding=CSV_ENCODING)
    write_report(tables, source_counts, pair_counts, checks, candidates)
    return tables, candidates, source_counts, pair_counts, checks


if __name__ == "__main__":
    tables, candidates, sources, pairs, checks = run()
    print(sources.to_string(index=False))
    print()
    print(pairs.to_string(index=False))
    print(f"Integration checks passed: {checks.passed.sum()}/{len(checks)}")
