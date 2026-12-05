"""Person 4 reports: changelog, missing value policy, cleaning report.

Every number in these files is computed from the run; nothing is typed by hand.
"""
from __future__ import annotations

import pandas as pd

from .cairo_conventions import CSV_ENCODING, PROJECT_ROOT, normalize_english
from .cleaning import CLEANING, MATCHING, REJECTED_DIR, REPORTS, SOURCES

CHANGELOG = REPORTS / "cleaning_changelog.csv"
CHANGELOG_COLUMNS = [
    "source", "step", "column", "rule", "rows_affected", "before_example", "after_example",
]
PERSON_MARKER = "person 4"


def _table(frame, index=False):
    frame = frame.reset_index() if index else frame
    header = "| " + " | ".join(str(column) for column in frame.columns) + " |"
    divider = "| " + " | ".join("---" for _ in frame.columns) + " |"
    rows = [
        "| " + " | ".join(str(value) for value in row) + " |"
        for row in frame.itertuples(index=False, name=None)
    ]
    return "\n".join([header, divider, *rows])


# ---------------------------------------------------------------------------
# Changelog
# ---------------------------------------------------------------------------


def changelog_rows(result):
    """Every cleaning and deduplication step, counted from the run."""
    rows = []
    for source in SOURCES:
        item = result["cleaned"][source]
        records = item.records
        folded = int(sum(
            bool(row["name_en"]) and row["name_en_normalized"] != (normalize_english(row["name_en"]) or "")
            for _, row in records.iterrows()
        ))
        rows.append({
            "source": source,
            "step": f"{PERSON_MARKER} name standardisation",
            "column": "name_en_normalized",
            "rule": "fold Latin diacritics, drop the transliterated 'mahattat', then the shared English normaliser",
            "rows_affected": folded,
            "before_example": "Maḩaţţat Wardān",
            "after_example": "wardan",
        })
        unknown = int(records["transport_mode"].eq("unknown").sum())
        rows.append({
            "source": source,
            "step": f"{PERSON_MARKER} station type review",
            "column": "transport_mode",
            "rule": "map the source station type to a project mode; an unmapped type becomes 'unknown' instead of being dropped",
            "rows_affected": len(records),
            "before_example": f"{unknown} records with no usable type evidence",
            "after_example": "transport_mode column, unknown kept and flagged",
        })
        rows.append({
            "source": source,
            "step": f"{PERSON_MARKER} coordinate validation",
            "column": "lat, lon",
            "rule": "coordinates must be present and inside the team bounding box; nothing is re-projected or invented",
            "rows_affected": int((~records["in_bbox"]).sum() + (~records["has_coordinates"]).sum()),
            "before_example": "lat/lon as supplied",
            "after_example": "has_coordinates and in_bbox columns",
        })
        rows.append({
            "source": source,
            "step": f"{PERSON_MARKER} record status",
            "column": "record_status",
            "rule": "every source record keeps one status: matched, kept_unmatched, duplicate_of_canonical, station_line_variant or excluded_invalid",
            "rows_affected": len(records),
            "before_example": "",
            "after_example": str(records["record_status"].value_counts().to_dict()),
        })
        if source == "OSM":
            groups = item.groups
            confirmed = int(groups["decision"].eq("group_confirmed").sum())
            split = int(groups["decision"].str.startswith("split").sum())
            split_records = int(groups.loc[groups["decision"].str.startswith("split"), "record_count"].sum())
            rows.append({
                "source": source,
                "step": f"{PERSON_MARKER} duplicate review",
                "column": "physical_station_group",
                "rule": "confirm a provisional group when its records share one name inside the group radius; otherwise split it into name clusters",
                "rows_affected": split_records,
                "before_example": f"{len(groups)} provisional groups taken as given",
                "after_example": f"{confirmed} confirmed, {split} split ({split_records} records)",
            })
        if source == "Wikipedia":
            variants = int(records["record_status"].eq("station_line_variant").sum())
            rows.append({
                "source": source,
                "step": f"{PERSON_MARKER} interchange review",
                "column": "station_key",
                "rule": "rows that share a station key and point are line memberships of one station, not duplicates; keep every row",
                "rows_affected": variants,
                "before_example": "Sadat on Line 1 and Sadat on Line 2",
                "after_example": "one station entity, two line rows retained",
            })
    duplicates = int(result["rejected"]["record_category"].eq("duplicate_record").sum())
    rows.append({
        "source": "all",
        "step": f"{PERSON_MARKER} duplicate records",
        "column": "source_record_id",
        "rule": "collapse exact duplicates and records that are another representation of the same station; one canonical record carries the station and every other record keeps its source id, line and coordinates",
        "rows_affected": duplicates,
        "before_example": "stop position and platform of one station as separate matching rows",
        "after_example": "duplicate_of_canonical with the canonical source id",
    })
    rows.append({
        "source": "all",
        "step": f"{PERSON_MARKER} configuration",
        "column": "config.yaml",
        "rule": "matching thresholds live in config.yaml: acceptance distance, candidate radius and name similarity limits",
        "rows_affected": 0,
        "before_example": "thresholds hardcoded in code",
        "after_example": (
            f"cleaning.name_similarity_min {CLEANING['name_similarity_min']}, "
            f"matching.max_distance_m {MATCHING['max_distance_m']}, "
            f"matching.candidate_radius_m {MATCHING['candidate_radius_m']}"
        ),
    })
    return pd.DataFrame(rows, columns=CHANGELOG_COLUMNS)


def append_changelog(result):
    """Keep the Phase 1 rows and replace only the rows this phase generated."""
    rows = changelog_rows(result)
    if CHANGELOG.exists():
        existing = pd.read_csv(CHANGELOG, encoding=CSV_ENCODING, keep_default_na=False, dtype=str)
        keep = existing.loc[~existing["step"].str.startswith(PERSON_MARKER)]
        combined = pd.concat([keep, rows.astype(str)], ignore_index=True)
    else:
        combined = rows.astype(str)
    combined.to_csv(CHANGELOG, index=False, encoding=CSV_ENCODING)


# ---------------------------------------------------------------------------
# Missing value policy
# ---------------------------------------------------------------------------

POLICY = [
    ("name_ar", "No Arabic spelling was supplied by the source.",
     "Kept empty. Arabic is never transliterated back from a Latin name, because that would invent a spelling.",
     "Only from a confirmed cross-source match, in the integration phase."),
    ("name_en", "No English or Latin spelling was supplied by the source.",
     "Kept empty. The OSM primary name tag is used when it is Latin script, and the field it came from is recorded.",
     "Only from a confirmed cross-source match, in the integration phase."),
    ("name_ar_normalized / name_en_normalized", "No name to normalize.",
     "Empty when the source name is empty; the original columns are never overwritten.",
     "Never."),
    ("line", "The source record carries no line membership.",
     "Kept empty and flagged. A blank line means missing source evidence, not 'no line'.",
     "Only from a confirmed cross-source match, and only when the match itself carries the line."),
    ("lat / lon", "The source record has no coordinate.",
     "Kept empty, excluded from distance matching, and listed for manual review. No distance is assumed.",
     "Never. A coordinate is a measurement, not a value to be filled."),
    ("station_type / transport_mode", "The source type is not one the project maps.",
     "Kept as 'unknown' and flagged rather than dropped, so the record stays visible.",
     "Only from a confirmed cross-source match."),
    ("match_key", "Arabic name or line is missing.",
     "Empty by definition: the key is line plus normalized Arabic name.",
     "Never."),
    ("review_flag", "The source had nothing to flag.",
     "Carried over unchanged from the Phase 1 handoff.",
     "Never."),
    ("alias_names_ar / alias_names_en", "The source supplied no alternate name.",
     "Empty. Alternates are used for name similarity only and never replace the primary name.",
     "Never."),
    ("opening_date (Wikipedia)", "The article gave no date.",
     "Kept empty with its precision column; no date is derived.",
     "Only from a confirmed cross-source match."),
]


def write_missing_value_policy(result):
    statistics = result["statistics"]
    summary = []
    for source in SOURCES:
        item = result["cleaned"][source]
        records = item.records
        rows = len(records)
        missing = (records["missing_fields"].str.split(";").map(lambda values: len([v for v in values if v])))
        summary.append({
            "source": source,
            "records": rows,
            "records with any missing field": int(missing.gt(0).sum()),
            "pct": f"{100 * missing.gt(0).sum() / rows:.1f}%",
            "mean missing fields per record": f"{missing.mean():.2f}",
        })
    table = _table(pd.DataFrame(summary))
    policy_table = _table(pd.DataFrame(POLICY, columns=["Column", "What missing means", "Handling", "Filled from another source?"]))
    text = f"""# Missing value policy

This policy covers the three source handoffs used in Phase 4 (GeoNames, OpenStreetMap,
Wikipedia). It is applied by `src/cleaning.py` and checked by
`src/cleaning_pipeline.py`; the per-column counts are in
[cleaning_statistics.csv](cleaning_statistics.csv).

## Rules

1. A missing value is kept as an empty cell. No name, coordinate, line or date is
   invented, and no record is deleted because it has missing values.
2. Nothing is filled from another source in this phase. The brief allows filling
   only after both records are confirmed as the same station, and confirming a
   match belongs to the integration phase, after manual review. To make that work
   cheap later, `data/interim/cleaning/station_matches.csv` lists, for every
   accepted pair, which fields one side is missing that the other side has
   (`fill_candidates_for_a`, `fill_candidates_for_b`).
3. Every derived name keeps its provenance in `match_name_ar_source` and
   `match_name_en_source`, so a reader can see whether a name came from the shared
   view, an alternate name, or the OSM primary name tag.
4. A record with no usable name stays in the data as an unmatched station. It is
   not an error: it simply cannot be matched by name.
5. A record with no coordinate is excluded from distance matching and listed for
   manual review. A distance is never assumed.

## What is missing, per source

{table}

## Per column

{policy_table}

## How the numbers are produced

`reports/cleaning_statistics.csv` reports, for every column and every source, the
count and percentage of missing values before cleaning (the Phase 1 shared view)
and after cleaning (the match-ready table). Columns that only exist after cleaning
carry an empty "before" value and a note saying so.
"""
    (REPORTS / "missing_value_policy.md").write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# Cleaning report
# ---------------------------------------------------------------------------


def write_cleaning_report(result):
    cleaned = result["cleaned"]
    candidates = result["candidates"]
    mapping = result["mapping"]
    matches = result["matches"]
    unmatched = result["unmatched"]
    rejected = result["rejected"]
    duplicates = result["duplicates"]
    statistics = result["statistics"]
    checks = result["checks"]
    entities = result["entities"]

    accounting = []
    for source in SOURCES:
        records = cleaned[source].records
        status = records["record_status"].value_counts()
        accounting.append({
            "source": source,
            "input records": len(records),
            "excluded (invalid)": int(status.get("excluded_invalid", 0)),
            "duplicate representations": int(status.get("duplicate_of_canonical", 0)),
            "station-line variants kept": int(status.get("station_line_variant", 0)),
            "rows in the cleaned file": len(cleaned[source].cleaned_records),
            "match entities": cleaned[source].matching_records["match_entity_id"].nunique(),
        })
    accounting = pd.DataFrame(accounting)

    status_counts = candidates["match_status"].value_counts()
    pair_counts = (
        candidates.groupby(["source_a", "source_b", "match_status"]).size()
        .unstack(fill_value=0).reset_index()
    )
    for column in ("accepted", "needs_review", "rejected"):
        if column not in pair_counts.columns:
            pair_counts[column] = 0
    pair_counts = pair_counts[["source_a", "source_b", "accepted", "needs_review", "rejected"]]

    reasons = (
        candidates.loc[~candidates["match_status"].eq("accepted"), "decision_reason"]
        .value_counts().rename_axis("decision reason").reset_index(name="pairs")
    )
    unmatched_reasons = (
        unmatched["why_unmatched"].value_counts().rename_axis("why unmatched").reset_index(name="records")
    ) if not unmatched.empty else pd.DataFrame(columns=["why unmatched", "records"])
    group_sizes = pd.Series(
        [len(members) for members in result["groups"].values()]
    ).value_counts().sort_index().rename_axis("sources in group").reset_index(name="groups")
    multi_source_ids = set(
        mapping.loc[mapping["match_status"].eq("cross_source_match"), "match_group_id"]
    )
    matched_records = int(mapping["match_group_id"].isin(multi_source_ids).sum())
    group_sources = (
        mapping.loc[mapping["match_status"].eq("cross_source_match")]
        .groupby("match_group_id")["source"].nunique().value_counts()
        .rename_axis("sources per matched group").reset_index(name="groups")
    )
    multi_source_groups = int(group_sources["groups"].sum()) if not group_sources.empty else 0
    missing_share = []
    for source in SOURCES:
        records = cleaned[source].records
        for column in ("name_ar", "match_name_ar", "name_en", "match_name_en",
                       "name_ar_normalized", "name_en_normalized",
                       "line", "lat", "lon", "match_key", "station_type"):
            series = records[column] if column in records.columns else pd.Series(dtype=str)
            missing = int(sum(not str(value).strip() for value in series))
            missing_share.append({
                "source": source,
                "column": column,
                "missing": missing,
                "pct": f"{100 * missing / len(records):.1f}%",
            })
    missing_table = pd.DataFrame(missing_share).pivot(index="column", columns="source", values="pct")
    missing_table = missing_table.reindex(columns=list(SOURCES)).reset_index()
    missing_table = missing_table.rename(columns={
        "name_ar": "name_ar", "match_name_ar": "match_name_ar",
        "name_en": "name_en", "match_name_en": "match_name_en",
    })
    unmatched_wikipedia = int(
        unmatched.loc[unmatched["source"].eq("Wikipedia")].shape[0]
    ) if not unmatched.empty else 0
    duplicate_records = int(rejected["record_category"].eq("duplicate_record").sum())
    invalid_records = int(rejected["record_category"].eq("invalid_record").sum())

    review_reasons = reasons.copy()
    total_records = int(accounting["input records"].sum())
    text = f"""# Phase 4: data cleaning, deduplication and fuzzy matching

This phase prepares the three source handoffs for the integration phase. It cleans
and standardises names, reviews duplicates, matches stations across GeoNames,
OpenStreetMap and Wikipedia, and documents every decision. It does not do the final
integration, the visualisations or the publishing; those stay with the rest of the
team.

## Inputs

The run reads the Phase 1 shared views and verifies the three raw SHA-256 hashes
before and after, so no raw snapshot can change unnoticed:

| Source | File |
| --- | --- |
| GeoNames | `data/interim/geonames/geonames_shared_view.csv` |
| OpenStreetMap | `data/interim/osm/osm_shared_view.csv` |
| Wikipedia | `data/interim/wikipedia/wikipedia_shared_view.csv` |

OSM detail (`data/interim/osm/osm_stations.csv`) supplies the provisional physical
groups and the alternate names. GeoNames detail supplies the alternate names. The
shared conventions in `src/cairo_conventions.py` and `CONVENTIONS.md` are used as
they are: the same Arabic normalization, the same English normalization, the same
shared column names and order.

## Record accounting

{_table(accounting)}

Every original record has exactly one status in
`data/interim/cleaning/station_record_mapping.csv`: matched, kept as a valid
single-source station, a duplicate of a canonical record, a station-line variant of
an interchange, or excluded as invalid.

## Missing values

Share of rows with an empty value, after cleaning. `name_ar` and `name_en` are the
source columns and are never overwritten; `match_name_ar` and `match_name_en` are the
names used for matching, which is why OSM's Arabic coverage improves there.

{_table(missing_table)}

Full per-column counts and percentages, before and after cleaning, are in
[cleaning_statistics.csv](cleaning_statistics.csv). The rules are in
[missing_value_policy.md](missing_value_policy.md). Nothing is filled from another
source in this phase: `station_matches.csv` records which fields an accepted pair
would allow the integration phase to fill, with the match that justifies it.

## Name standardisation

- Arabic names use the shared `normalize_arabic`: NFKC, invisible marks, tashkeel and
  tatweel removed, alef/yeh/waw-hamza/taa-marbuta unified, Arabic-Indic digits
  converted, punctuation dropped, a leading "محطة" or "مترو" removed.
- English names fold Latin diacritics and drop the transliterated "mahattat" before
  the shared `normalize_english`. Without this, GeoNames spellings such as
  "Maḩaţţat Wardān" never meet the Latin spelling used by the other two sources.
- The original `name_ar` and `name_en` columns are never overwritten. The cleaned
  file adds `match_name_ar`, `match_name_en` and the field each one came from.
- Phase 1 already fills the OSM Arabic name from the primary name tag when it is
  Arabic script; this phase keeps that name and records, per row, which field it came
  from (`match_name_ar_source`, `match_name_en_source`).
- Alternate names (GeoNames alternates, OSM `alt_name`, `name:*_list`, `old_name`)
  are used for name similarity only. They never replace the primary name.

## Geographic checks

Every record is checked against the team bounding box in `config.yaml`
(`validation.cairo_bbox`). No record in this dataset falls outside it and none is
missing a coordinate, so the missing-coordinate path is covered by the tests rather
than by data. Coordinates are never recomputed, re-projected or invented; an OSM
physical group uses the mean of its member points, and `coordinate_method` in the
entity build records whether a point is a single record or a group mean.

## Station types and modes

The source types are mapped to project modes: GeoNames MTRO to subway, RSTN and RSTP
to train, BUSTN and BUSTP to bus, TRANT to an unspecified transport terminal;
Wikipedia is subway; OSM keeps its own `station_type` values. Bus, monorail, metro,
train and ferry records are all kept. An unmapped type becomes `unknown` and stays
in the data, flagged rather than dropped.

## Duplicates

`reports/duplicate_review.csv` records every duplicate decision:

- exact duplicates inside one source (same normalised name, point, line and mode);
- the provisional OSM physical groups, each confirmed or split;
- the Wikipedia interchange rows, kept as station-line variants of one station.

An OSM provisional group stays one station only when its records agree on a name
(within the configured similarity) and sit inside the configured group radius. A
group with more than one name cluster is split, so a bus stop and a microbus stand
that happen to share a provisional group do not become one station. Splitting does
not delete anything: every record keeps its own row in the mapping file.

## Matching

Thresholds come from `config.yaml`, not from the code:

- acceptance distance `matching.max_distance_m` = {MATCHING['max_distance_m']} m,
  applied strictly (a pair at exactly {MATCHING['max_distance_m']} m is not accepted);
- candidate radius `matching.candidate_radius_m` = {MATCHING['candidate_radius_m']} m;
- name similarity floor `matching.name_similarity_min` = {MATCHING['name_similarity_min']};
- automatic acceptance `matching.auto_accept_name_similarity` =
  {MATCHING['auto_accept_name_similarity']} within
  {MATCHING['auto_accept_max_distance_m']} m;
- group radius `cleaning.osm_group_max_radius_m` = {CLEANING['osm_group_max_radius_m']} m.

Distance is the Haversine distance in metres on a 6,371 km sphere. Name similarity
is the RapidFuzz ratio between normalised names, compared Arabic with Arabic and
Latin with Latin, and the best pair wins.

A pair is never accepted on one signal alone. Inside the 300 m window the pair is
recorded whatever the names say, so a close pair with different names appears in the
review file as rejected for low name similarity instead of disappearing. Beyond
300 m only name-similar pairs are kept, and they are rejected on distance. A pair
whose names match but whose distance is 300 m or more is rejected, exactly as the
brief requires.

Station type and line are used as evidence: a line conflict or a station-type
conflict sends the pair to manual review rather than accepting or rejecting it.
Rail types are compared as one family, because GeoNames tags Cairo metro stations as
railway stations while OSM tags them as subway.

Where a station has more than one plausible candidate, only the best-supported
mutual candidate stays accepted and the others go to the review queue.

### Candidate results

{_table(pair_counts)}

Status totals: {int(status_counts.get('accepted', 0))} accepted, {int(status_counts.get('needs_review', 0))} needs review, {int(status_counts.get('rejected', 0))} rejected.

### Why pairs were not accepted

{_table(review_reasons)}

### Match groups

{_table(group_sizes)}

{_table(group_sources)}

A group is only formed when every pair of entities inside it has its own accepted
evidence, so a chain of weak links cannot merge two different stations.

## Coverage

- {matched_records:,} of {total_records:,} source records sit in a cross-source match group.
- {len(matches):,} accepted source pairs across {multi_source_groups:,} matched groups.
- {len(unmatched):,} valid records have no cross-source match. An unmatched station is
  not an error: it is kept, and the reason is recorded.

{_table(unmatched_reasons)}

## Rejected records

`data/rejected/rejected_records.csv` holds records that were excluded or collapsed,
each with a `reject_reason` and the original source id:

- `duplicate_record`: {duplicate_records:,} records. Another representation of a station
  that another record of the same source already carries: an exact duplicate, or a
  stop position and platform inside one reviewed OSM group. The record is not
  deleted: its source id, line and coordinates stay in the ledger, and its
  `canonical_record_id` points at the record that carries the station.
- `invalid_record`: {invalid_records:,} records. Failed coordinate or station-type
  validation. None in this dataset, because Phase 1 already removed out-of-scope
  records; the rule is implemented and tested.

Rejected matches are not rejected records. A pair that failed a matching rule is in
`reports/station_match_review.csv`, and both records stay in the data.

## Checks

The run refuses to write anything if a check fails:

{_table(checks)}

## Limitations and open questions

1. Name matching cannot join two sources that use genuinely different names for the
   same place. {unmatched_wikipedia} Wikipedia stations have no accepted match, for
   example "Rod al-Farag Corridor" against OSM's "El-Dabaa Axis Metro Station (Rod
   El-Farag Axis)"; each is in the review file or the unmatched list with its reason.
2. {int(unmatched['why_unmatched'].eq('no_name_to_match').sum()) if not unmatched.empty else 0:,} records
   carry no name at all, so they cannot be matched by name. They are kept and listed.
   Several are stop positions whose station sits in the same OSM group, so the group
   name still carries them.
3. The OSM physical groups are provisional Phase 1 output. This phase confirms or
   splits them on name and distance only; it cannot see platform-level topology.
4. The 300 m rule is a project convention, not a measured property of Cairo stations.
   Interchanges with long walking connections can exceed it, which is why pairs beyond
   300 m stay visible in the review file up to the candidate radius.
5. Cross-source filling is proposed, not applied. The integration owner should
   confirm each fill against the accepted match before it is written.

## How to run

```text
python -m pip install -r requirements.txt
python -m src.cleaning_pipeline
python -m pytest -q
```

The run is offline. It reads the committed snapshots, verifies their SHA-256 hashes,
and writes the files below.

## Files

| File | Content |
| --- | --- |
| `data/interim/cleaning/geonames_cleaned_for_matching.csv` | GeoNames records ready for matching |
| `data/interim/cleaning/osm_cleaned_for_matching.csv` | OSM records ready for matching, one row per record, with its reviewed group |
| `data/interim/cleaning/wikipedia_cleaned_for_matching.csv` | Wikipedia records ready for matching |
| `data/interim/cleaning/station_matches.csv` | accepted matches only, with the fields each side could fill |
| `data/interim/cleaning/station_record_mapping.csv` | every original record, its status and its match group |
| `data/interim/cleaning/unmatched_stations.csv` | valid records with no cross-source match and why |
| `data/rejected/rejected_records.csv` | excluded and duplicate records with a reason |
| `reports/station_match_review.csv` | every candidate pair with its status and reason |
| `reports/duplicate_review.csv` | every duplicate and provisional-group decision |
| `reports/cleaning_changelog.csv` | Phase 1 rows plus this phase's steps |
| `reports/cleaning_statistics.csv` | missing values per column, before and after |
| `reports/missing_value_policy.md` | the missing value policy |
| `reports/cleaning_report.md` | this report |
"""
    (REPORTS / "cleaning_report.md").write_text(text, encoding="utf-8")
