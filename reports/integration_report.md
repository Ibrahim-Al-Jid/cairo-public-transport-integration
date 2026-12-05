# Cairo public transport integration

## Inputs and record accounting

The run verified the three frozen raw hashes and used the reviewed Phase 1 CSVs. Wikipedia rows are grouped by their source station key, preserving each original line membership. GeoNames uses its geographic ID. OSM original IDs remain in the crosswalk. Within an existing Phase 1 group, a secondary OSM feature joins a unique anchor only when an alias matches exactly, modes and construction status agree, observed lines are compatible, and distance is within 120 m. Distinct tagged station features retain separate anchors unless they share a Wikidata ID and agree on name, mode and construction status within the same source group and 160 m.

| source | input_rows | source_entities | crosswalk_rows | matched_entities | source_only_entities |
| --- | --- | --- | --- | --- | --- |
| Wikipedia | 89 | 84 | 89 | 79 | 5 |
| OSM | 4075 | 2676 | 4075 | 79 | 2597 |
| GeoNames | 69 | 69 | 69 | 32 | 37 |

## Matching and outer merge counts

Haversine distance is in metres. Acceptance requires strictly less than 300 m, compatible mode and line evidence, and a mutual preferred candidate. Normalized Arabic aliases are compared with Arabic, and Latin aliases with Latin. Exact names may qualify throughout the 300 m window. Fuzzy names need at least 0.94 and less than 180 m. The decisions in integration_review_decisions.csv record supporting evidence for reviewed cases. Close competitors within 0.06 of the top score are reviewed. Three-source clusters require direct accepted evidence between every pair. Pairs with low similarity are rejected. High-similarity alternatives just beyond 300 m remain visible up to 450 m.

| left_source | right_source | left_entities | right_entities | both | left_only | right_only | outer_rows | candidates | accepted_pairs | review_pairs | rejected_pairs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Wikipedia | OSM | 84 | 2676 | 75 | 9 | 2601 | 2685 | 377 | 75 | 40 | 262 |
| Wikipedia | GeoNames | 84 | 69 | 28 | 56 | 41 | 125 | 37 | 28 | 5 | 4 |
| OSM | GeoNames | 2676 | 69 | 28 | 2648 | 41 | 2717 | 245 | 28 | 27 | 190 |

Counts above use source entities. Input line rows remain individually traceable in the crosswalk. The candidate file records 659 decisions. Review rows are unresolved and their records remain represented individually unless independently linked through other accepted evidence.

## Station and line relationships

Stations to lines is many-to-many. The bridge is keyed by station_id and line_id, with 139 links. The source evidence has 322 rows and preserves Wikipedia's opening dates and precision per source record. Names and coordinates carry source IDs. The station table has 2,722 entities, including 83 supported by multiple sources. Single-source rows include mapped stops and scope-review items. These counts describe integrated entities and source coverage.

| line_id | mode | station_count | osm_route_relation_count | coverage_status |
| --- | --- | --- | --- | --- |
| Line 1 | subway | 48 | 2 | linked |
| Line 2 | subway | 24 | 2 | linked |
| Line 3 | subway | 41 | 4 | linked |
| bus:ref:990 | bus | 0 | 1 | insufficient_source_links |
| monorail:name:minimetro | monorail | 4 | 2 | linked |
| monorail:name:خط مونوريل شرق النيل | monorail | 22 | 2 | linked |

A line with fewer than two evidenced stations is flagged. Bus 990 is retained with zero explicit station links in the saved OSM route. GeoNames supplies no line evidence. OSM captures multiple representations of stops, stations and platforms, so provisional source-only entities can still share a real-world facility. Candidate thresholds are configurable, and ambiguous records remain visible for review. Names and coordinates come from observed records. Fields without source evidence stay blank.

## Integration checks

| check | passed |
| --- | --- |
| All input station/line rows traceable exactly once | True |
| Station IDs are unique | True |
| Every trace row references a station | True |
| Station source counts reconcile | True |
| At most one entity per source per station | True |
| Each accepted link joins one station under 300 m | True |
| Accepted links meet name and compatibility rules | True |
| Recorded acceptances provide evidence and meet review limits | True |
| All reported source-line memberships retained | True |
| No line evidence row duplicated | True |
| Station-line composite key is unique | True |
| Bridge foreign keys are present | True |
| Bridge is exactly the distinct source evidence | True |
| All representative coordinates in the team box | True |
