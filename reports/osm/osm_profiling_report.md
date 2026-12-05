# OSM Initial Profiling Report — Revised

- Raw snapshot: osm_raw_20261202.json (never modified)
- Estimated retrieval UTC: 2026-12-02T16:53:38Z
- OSM database timestamp: 2026-12-02T16:52:01Z
- SHA-256: `0ee4e4b3a747812ecf8cd376af571613cfbdfc45b9b3059ea54bd2d55e0ba2b6`
- Raw elements: 4088; station candidates: 4075; route relations parsed and exported: 13, represented in provisional line summaries: 12, flagged for absent links: 1; membership records: 283.
- Provisional physical groups (all modes): 2261; line groups: 5.
- Stop positions: 3286; records removed: 0.

Station candidates are not confirmed unique stations. The report uses the reviewed snapshot and final exported schemas, not a fresh API download. Percentages are on the relevant table denominator; missing derived groups/links and optional tags have different meanings from missing names. Coordinate ranges below are rounded to two decimals in the table; source CSV retains full precision.

## Raw element distribution

| Element Type | Count | Percentage |
| --- | --- | --- |
| node | 3700 | 90.51 |
| way | 371 | 9.08 |
| relation | 17 | 0.42 |

## Transport classifications and provisional physical groups (Groups_Before_Fix = v1 method: same normalized_station_name within 300 m, platform and stop words kept, no attach step)

| station_type | OSM_Records | Groups_Before_Fix | Physical_Groups | Records_Minus_Groups |
| --- | --- | --- | --- | --- |
| bus | 3377 | 2166 | 1944 | 1433 |
| subway | 305 | 144 | 105 | 200 |
| train | 185 | 164 | 95 | 90 |
| monorail | 123 | 85 | 39 | 84 |
| ferry | 29 | 26 | 26 | 3 |
| rail_unspecified | 23 | 23 | 23 | 0 |
| unknown | 21 | 17 | 17 | 4 |
| light_rail | 9 | 9 | 9 | 0 |
| subway;train | 1 | 1 | 1 | 0 |
| train;light_rail | 1 | 1 | 1 | 0 |
| tram | 1 | 1 | 1 | 0 |

## Route relation distribution (all parsed relations)

| Route Type | Count | Percentage |
| --- | --- | --- |
| subway | 8 | 61.54 |
| monorail | 4 | 30.77 |
| bus | 1 | 7.69 |

## Line coverage (Groups_Before_Fix = v1 method: same normalized_station_name within 300 m, platform and stop words kept, no attach step)

| line_id | route_type | Route_Relations | Linked_OSM_Records | Physical_Groups | Groups_Before_Fix |
| --- | --- | --- | --- | --- | --- |
| monorail:name:minimetro | monorail | 2 | 4 | 4 | 4 |
| monorail:name:خط مونوريل شرق النيل | monorail | 2 | 44 | 22 | 22 |
| subway:ref:1 | subway | 2 | 77 | 37 | 41 |
| subway:ref:2 | subway | 2 | 40 | 20 | 20 |
| subway:ref:3 | subway | 4 | 68 | 34 | 37 |

## Rejected route relations

| route_id | route_type | route_ref | members_count | reject_reason |
| --- | --- | --- | --- | --- |
| relation_214280 | bus | 990 | 8 | Route relation 214280 has no member with a stop or platform role, so no station candidate is linked to it (8 member ways only). It fails the project rule that every line has at least two stations. |

## Subway physical groups breakdown

| Subway physical groups | Groups |
| --- | --- |
| Linked to a metro line (not under construction) | 85 |
| Under construction | 16 |
| Not linked to a line, not under construction (loose platforms) | 4 |
| Total | 105 |

## Sensitivity of physical group counts to the attach radius (chosen: 100 m)

| Attach radius (m) | All modes | subway | monorail | train | bus |
| --- | --- | --- | --- | --- | --- |
| no attach (new cleaned name key, 300 m) | 2615 | 129 | 81 | 164 | 2163 |
| 50 | 2360 | 114 | 39 | 107 | 2022 |
| 100 | 2261 | 105 | 39 | 95 | 1944 |
| 150 | 2195 | 102 | 39 | 86 | 1890 |
| 200 | 2154 | 102 | 39 | 85 | 1850 |

## Physical groups that hold more than one station feature

| Mode | Station features in group | Groups |
| --- | --- | --- |
| bus | 2 | 2 |
| ferry | 2 | 1 |
| ferry | 3 | 1 |
| monorail | 2 | 1 |
| subway | 2 | 3 |
| train | 2 | 2 |
| unknown | 2 | 1 |
| Total |  | 11 |

## Direct linking

| Metric | Count |
| --- | --- |
| Station–Route Memberships | 283 |
| Unique Linked Stations | 233 |
| Unmatched Route Members | 0 |

## Link table row counts

| Link table stage | Rows |
| --- | --- |
| Membership records (one per OSM record per route relation / direction) | 283 |
| Distinct station-line pairs (OSM record + line) | 233 |
| Distinct physical-station-line pairs | 117 |

## Linking coverage

| Linking Status | Count | Percentage |
| --- | --- | --- |
| Linked to Routes | 233 | 5.72 |
| Without Route Links | 3842 | 94.28 |

## Enhanced source attributes

| Attribute | Available Records |
| --- | --- |
| alt_name | 114 |
| alt_name_ar | 28 |
| alt_name_en | 32 |
| official_name | 0 |
| old_name | 8 |
| int_name | 171 |
| gtfs_stop_id | 3172 |
| has_multiple_names (True) | 11 |

## Station missing values — final CSV

| Column | Missing Count | Missing Percentage |
| --- | --- | --- |
| official_name | 4075 | 100.00 |
| old_name | 4067 | 99.80 |
| alt_name_ar_list | 4047 | 99.31 |
| alt_name_ar | 4047 | 99.31 |
| alt_name_en | 4043 | 99.21 |
| alt_name_en_list | 4043 | 99.21 |
| operator | 4031 | 98.92 |
| ref | 4002 | 98.21 |
| alt_name_list | 3961 | 97.20 |
| alt_name | 3961 | 97.20 |
| network | 3941 | 96.71 |
| int_name | 3904 | 95.80 |
| linked_route_refs | 3890 | 95.46 |
| line_route | 3842 | 94.28 |
| route_ids | 3842 | 94.28 |
| linked_line_ids | 3842 | 94.28 |
| linked_route_types | 3842 | 94.28 |
| amenity | 3803 | 93.33 |
| highway | 3781 | 92.79 |
| name_ar | 3655 | 89.69 |
| name_ar_list | 3655 | 89.69 |
| name_en | 3514 | 86.23 |
| name_en_list | 3514 | 86.23 |
| name_ar_normalized_source | 3429 | 84.15 |
| name_ar_normalized | 3429 | 84.15 |
| railway | 3423 | 84.00 |
| duplicate_group | 1297 | 31.83 |
| gtfs_stop_id | 903 | 22.16 |
| station_name | 339 | 8.32 |
| station_name_list | 339 | 8.32 |
| station_name_core | 339 | 8.32 |
| normalized_station_name | 339 | 8.32 |
| public_transport | 66 | 1.62 |
| station_id | 0 | 0.00 |
| tags | 0 | 0.00 |
| latitude | 0 | 0.00 |
| longitude | 0 | 0.00 |
| station_type | 0 | 0.00 |
| osm_type | 0 | 0.00 |
| osm_id | 0 | 0.00 |
| has_multiple_names | 0 | 0.00 |
| potential_spatial_duplicate | 0 | 0.00 |
| physical_group_basis | 0 | 0.00 |
| physical_station_group | 0 | 0.00 |
| relevance_status | 0 | 0.00 |
| relevance_reason | 0 | 0.00 |
| is_under_construction | 0 | 0.00 |
| needs_name_review | 0 | 0.00 |
| potential_duplicate_name | 0 | 0.00 |
| outside_bbox | 0 | 0.00 |

## Route missing values (kept routes)

| Column | Missing Count | Missing Percentage |
| --- | --- | --- |
| operator | 12 | 100.00 |
| route_ref | 4 | 33.33 |
| name_ar | 4 | 33.33 |
| network | 2 | 16.67 |
| to | 2 | 16.67 |
| from | 2 | 16.67 |
| name_en | 2 | 16.67 |
| route_type | 0 | 0.00 |
| route_id | 0 | 0.00 |
| osm_id | 0 | 0.00 |
| route_name | 0 | 0.00 |
| members_count | 0 | 0.00 |
| members | 0 | 0.00 |
| tags | 0 | 0.00 |
| line_id | 0 | 0.00 |

## Duplicate checks (all participating rows)

| Duplicate Check | Count | Percentage |
| --- | --- | --- |
| Duplicate OSM IDs | 0 | 0.00 |
| Repeated Station Names | 2788 | 68.42 |
| Repeated Coordinates | 0 | 0.00 |
| Repeated Names and Coordinates | 0 | 0.00 |

## Spatial duplicate groups (strictly below 300 m)

| Metric | Count |
| --- | --- |
| Total Station Candidates | 4075 |
| Repeated Original Names | 2788 |
| Exact Duplicate Coordinates | 0 |
| Spatial Duplicate Groups (name-only key, before fix) | 1294 |
| Spatial Duplicate Groups | 1292 |
| Records in Spatial Groups | 2778 |
| Records Outside Spatial Groups | 1297 |
| Largest Group Size | 7 |
| Records Removed | 0 |

## Coordinate checks

| Validation Check | Count |
| --- | --- |
| Total Station Candidates | 4075 |
| Missing Coordinates | 0 |
| Invalid Coordinates | 0 |
| Inside Bounding Box | 4075 |
| Outside Bounding Box | 0 |

## Coordinate ranges

| Coordinate | Minimum | Maximum |
| --- | --- | --- |
| Latitude | 29.78 | 30.35 |
| Longitude | 30.87 | 31.99 |

## OSM tag frequencies — all keys

| OSM Tag | Count | Coverage Percentage |
| --- | --- | --- |
| public_transport | 4009 | 98.38 |
| name | 3736 | 91.68 |
| bus | 3321 | 81.50 |
| gtfs:stop_id | 3172 | 77.84 |
| railway | 652 | 16.00 |
| name:en | 561 | 13.77 |
| name:ar | 420 | 10.31 |
| subway | 305 | 7.48 |
| highway | 294 | 7.21 |
| amenity | 272 | 6.67 |
| name:fr | 264 | 6.48 |
| name:de | 211 | 5.18 |
| train | 187 | 4.59 |
| int_name | 171 | 4.20 |
| network | 134 | 3.29 |
| station | 133 | 3.26 |
| monorail | 123 | 3.02 |
| alt_name | 114 | 2.80 |
| gtfs_id | 113 | 2.77 |
| name:fa | 104 | 2.55 |
| informal | 91 | 2.23 |
| name:ml | 85 | 2.09 |
| ref | 73 | 1.79 |
| construction | 59 | 1.45 |
| building | 55 | 1.35 |
| parking | 55 | 1.35 |
| wikidata | 49 | 1.20 |
| operator | 44 | 1.08 |
| traffic_signals | 36 | 0.88 |
| alt_name:en | 32 | 0.79 |
| shelter | 32 | 0.79 |
| ferry | 29 | 0.71 |
| alt_name:ar | 28 | 0.69 |
| area | 27 | 0.66 |
| layer | 26 | 0.64 |
| name:zh | 18 | 0.44 |
| description | 17 | 0.42 |
| wheelchair | 16 | 0.39 |
| wikipedia | 15 | 0.37 |
| start_date | 15 | 0.37 |
| name:ar1 | 14 | 0.34 |
| shelter_type | 13 | 0.32 |
| addr:city | 12 | 0.29 |
| traffic_signals:direction | 12 | 0.29 |
| internet_access | 11 | 0.27 |
| bench | 10 | 0.25 |
| light_rail | 10 | 0.25 |
| addr:street | 9 | 0.22 |
| bin | 9 | 0.22 |
| departures_board | 9 | 0.22 |
| old_name | 8 | 0.20 |
| lit | 8 | 0.20 |
| wikimedia_commons | 6 | 0.15 |
| note | 5 | 0.12 |
| direction | 5 | 0.12 |
| source | 5 | 0.12 |
| old_name:ar | 5 | 0.12 |
| old_name:en | 5 | 0.12 |
| website | 5 | 0.12 |
| type | 5 | 0.12 |
| fixme | 4 | 0.10 |
| name:es | 4 | 0.10 |
| name:ru | 4 | 0.10 |
| operator:en | 4 | 0.10 |
| addr:place | 4 | 0.10 |
| electrified | 3 | 0.07 |
| addr:province:en | 3 | 0.07 |
| opening_hours | 3 | 0.07 |
| crossing | 3 | 0.07 |
| local_ref | 3 | 0.07 |
| opening_date | 3 | 0.07 |
| check_date | 3 | 0.07 |
| level | 3 | 0.07 |
| tactile_paving | 3 | 0.07 |
| capacity | 3 | 0.07 |
| intercity | 3 | 0.07 |
| junction | 2 | 0.05 |
| addr:city:en | 2 | 0.05 |
| addr:province | 2 | 0.05 |
| traffic_calming | 2 | 0.05 |
| crossing:markings | 2 | 0.05 |
| access | 2 | 0.05 |
| cargo | 2 | 0.05 |
| ele | 2 | 0.05 |
| phone | 2 | 0.05 |
| vehicle | 2 | 0.05 |
| bridge | 2 | 0.05 |
| short_name | 2 | 0.05 |
| short_name:en | 2 | 0.05 |
| addr:housename | 2 | 0.05 |
| supervised | 2 | 0.05 |
| elevator | 1 | 0.02 |
| tram | 1 | 0.02 |
| police | 1 | 0.02 |
| name:ko | 1 | 0.02 |
| city | 1 | 0.02 |
| addr:country | 1 | 0.02 |
| maxspeed | 1 | 0.02 |
| reg | 1 | 0.02 |
| email | 1 | 0.02 |
| addr:district:en | 1 | 0.02 |
| addr:street:en | 1 | 0.02 |
| addr:subdistrict:en | 1 | 0.02 |
| operator:ar | 1 | 0.02 |
| changing_table | 1 | 0.02 |
| toilets:wheelchair | 1 | 0.02 |
| name:hu | 1 | 0.02 |
| redundant | 1 | 0.02 |
| construction:railway | 1 | 0.02 |
| contact:facebook | 1 | 0.02 |
| building:levels | 1 | 0.02 |
| nohousenumber | 1 | 0.02 |
| roof:levels | 1 | 0.02 |
| addr:postcode | 1 | 0.02 |
| fee | 1 | 0.02 |
| name:arz | 1 | 0.02 |
| surface | 1 | 0.02 |
| operator:type | 1 | 0.02 |
| terminal | 1 | 0.02 |
| intercity_routes | 1 | 0.02 |
| formal | 1 | 0.02 |
| roof:shape | 1 | 0.02 |

## Selected tag values

| Tag | Value | Count |
| --- | --- | --- |
| public_transport | stop_position | 3286 |
| public_transport | station | 458 |
| public_transport | platform | 253 |
| public_transport | halt | 11 |
| public_transport | platform;station | 1 |
| railway | stop | 274 |
| railway | station | 206 |
| railway | platform | 140 |
| railway | construction | 16 |
| railway | halt | 15 |
| railway | tram_stop | 1 |
| highway | motorway_junction | 138 |
| highway | bus_stop | 100 |
| highway | traffic_signals | 40 |
| highway | platform | 11 |
| highway | platform;bus_stop | 4 |
| highway | speed_camera | 1 |
| amenity | bus_station | 242 |
| amenity | ferry_terminal | 29 |
| amenity | parking | 1 |
| station | subway | 102 |
| station | monorail | 20 |
| station | light_rail | 8 |
| station | bus | 2 |
| station | train | 1 |

## Relevance

| Relevance Status | Count | Percentage |
| --- | --- | --- |
| Target Transport | 3617 | 88.76 |
| Needs Review | 233 | 5.72 |
| Potentially Out of Scope | 225 | 5.52 |

## Quality flags

| Quality Issue | Count |
| --- | --- |
| Construction Records | 16 |
| Records Without Station Names | 339 |
| Unnamed Target Transport Records (moved to Needs Review) | 173 |
| Records Requiring Review (all reasons) | 233 |

## Exports

| File | Rows | Columns |
| --- | --- | --- |
| osm_stations.csv | 4075 | 50 |
| osm_routes.csv | 13 | 15 |
| osm_station_routes.csv | 233 | 9 |
| osm_physical_station_lines.csv | 117 | 9 |
| osm_line_summary.csv | 5 | 5 |
| osm_duplicate_review.csv | 2778 | 7 |
| osm_rejected.csv | 1 | 16 |
| osm_unresolved_members.csv | 0 | 4 |
| osm_shared_view.csv | 4075 | 18 |

## Final validation

| Check | Result |
| --- | --- |
| Raw checksum matches reviewed snapshot | Passed |
| Raw elements accounted for | Passed |
| Unique station IDs | Passed |
| Unique route IDs | Passed |
| Valid station links | Passed |
| Valid route links | Passed |
| All line IDs linked | Passed |
| Link table has one row per station record and line | Passed |
| Every retained line has at least two physical stations | Passed |
| Flagged lines are absent from provisional summaries | Passed |
| Every Target Transport record has a name | Passed |
| All candidates assigned physical group | Passed |
| osm_stations.csv round-trip shape | Passed |
| osm_routes.csv round-trip shape | Passed |
| osm_station_routes.csv round-trip shape | Passed |
| osm_physical_station_lines.csv round-trip shape | Passed |
| osm_line_summary.csv round-trip shape | Passed |
| osm_duplicate_review.csv round-trip shape | Passed |
| osm_rejected.csv round-trip shape | Passed |
| osm_unresolved_members.csv round-trip shape | Passed |
| osm_shared_view.csv round-trip shape | Passed |

## Interpretation and next-stage handover

- Arabic and English names are often missing; use source-aware cross-source matching, retaining originals and provenance. Use alternative name lists and GTFS identifiers as evidence, not assumed equivalences.
- Exact repeated names are not confirmed duplicates. The 300 m grouping is a deterministic preliminary screen, not an official station inventory. No records are removed.
- Physical groups now merge platforms, stop positions and differently written names of one place into one group, but they are still a provisional count: a real station with no station feature may be split, and nearby bus stops may be merged. Review ambiguous cases and unnamed records; use name_ar_normalized and distance for cross-source candidates.
- Route variants are preserved; line counts are coverage estimates, not official totals. Bus 990 is present in the route export, with an entry in osm_rejected.csv documenting the lack of linked stops. A station group can occur on more than one line.
- Coordinates are checked against the approximate team bounding box, not exact administrative boundaries; non-node centers are approximate.
- Construction and unknown modes require review; out-of-scope classifications and missing names remain in the data. MiniMetro needs scope review.
- Keep OSM IDs, raw checksum, and membership tables during cleaning and matching. name_ar_normalized is provided for matching; final integration and verified physical station counts remain downstream work.

© OpenStreetMap contributors — ODbL. https://www.openstreetmap.org/copyright
