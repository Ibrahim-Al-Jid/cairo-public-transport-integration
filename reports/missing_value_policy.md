# Missing value policy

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

| source | records | records with any missing field | pct | mean missing fields per record |
| --- | --- | --- | --- | --- |
| GeoNames | 69 | 69 | 100.0% | 2.64 |
| OSM | 4075 | 3862 | 94.8% | 3.78 |
| Wikipedia | 89 | 0 | 0.0% | 0.00 |

## Per column

| Column | What missing means | Handling | Filled from another source? |
| --- | --- | --- | --- |
| name_ar | No Arabic spelling was supplied by the source. | Kept empty. Arabic is never transliterated back from a Latin name, because that would invent a spelling. | Only from a confirmed cross-source match, in the integration phase. |
| name_en | No English or Latin spelling was supplied by the source. | Kept empty. The OSM primary name tag is used when it is Latin script, and the field it came from is recorded. | Only from a confirmed cross-source match, in the integration phase. |
| name_ar_normalized / name_en_normalized | No name to normalize. | Empty when the source name is empty; the original columns are never overwritten. | Never. |
| line | The source record carries no line membership. | Kept empty and flagged. A blank line means missing source evidence, not 'no line'. | Only from a confirmed cross-source match, and only when the match itself carries the line. |
| lat / lon | The source record has no coordinate. | Kept empty, excluded from distance matching, and listed for manual review. No distance is assumed. | Never. A coordinate is a measurement, not a value to be filled. |
| station_type / transport_mode | The source type is not one the project maps. | Kept as 'unknown' and flagged rather than dropped, so the record stays visible. | Only from a confirmed cross-source match. |
| match_key | Arabic name or line is missing. | Empty by definition: the key is line plus normalized Arabic name. | Never. |
| review_flag | The source had nothing to flag. | Carried over unchanged from the Phase 1 handoff. | Never. |
| alias_names_ar / alias_names_en | The source supplied no alternate name. | Empty. Alternates are used for name similarity only and never replace the primary name. | Never. |
| opening_date (Wikipedia) | The article gave no date. | Kept empty with its precision column; no date is derived. | Only from a confirmed cross-source match. |

## How the numbers are produced

`reports/cleaning_statistics.csv` reports, for every column and every source, the
count and percentage of missing values before cleaning (the Phase 1 shared view)
and after cleaning (the match-ready table). Columns that only exist after cleaning
carry an empty "before" value and a note saying so.
