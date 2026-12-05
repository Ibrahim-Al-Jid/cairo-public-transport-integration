# OSM Source Documentation — Revised

## Source and provenance
- Source: OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
- Endpoint: https://overpass-api.de/api/interpreter
- Raw file: osm_raw_20261202.json; elements: 4088.
- Retrieval time (estimated from original modification time): 2026-12-02T16:53:38Z.
- OSM database timestamp (not retrieval time): 2026-12-02T16:52:01Z.
- SHA-256: `0ee4e4b3a747812ecf8cd376af571613cfbdfc45b9b3059ea54bd2d55e0ba2b6`.
- data/raw/MANIFEST.csv records these details for the raw file. osm_derived_manifest.csv inventories the derived CSVs. Original response bytes are unchanged.

## Query and scope
The bounding box is an approximation of Greater Cairo, not administrative boundaries.

    [out:json][timeout:180][bbox:29.75,30.85,30.35,32.00];
    
    (
      nwr["railway"~"^(station|halt)$"];
      nwr["station"~"^(subway|monorail)$"];
      nwr["highway"="bus_stop"];
      nwr["amenity"="bus_station"];
    
      nwr["public_transport"="station"];
      nwr["public_transport"="platform"];
      nwr["public_transport"="stop_position"];
    
      relation["type"="route"]["route"~"^(subway|monorail|bus)$"];
    );
    
    out body center;

| Query clause | Purpose |
|---|---|
| [out:json] | Return JSON for Python processing. |
| [timeout:180] | Request a server-side execution time limit; client timeout is 210 seconds for full requests. |
| bbox (south, west, north, east) | Restrict geographic selection to the stated approximate rectangle. |
| Parenthesized union | Combine results of all selectors without treating them as separate downloads. |
| railway=station/halt | Capture railway station and halt features for scope review. |
| station=subway/monorail | Select explicit target rail classifications. |
| highway=bus_stop / amenity=bus_station | Capture bus stop and station features. |
| public_transport=station | Include public transport station features. |
| public_transport=platform | Include boarding/alighting platforms. |
| public_transport=stop_position | Include vehicle stopping positions; useful for route membership and matching, not independent physical stations. |
| relation type=route, route=subway/monorail/bus | Capture target route relations and their members. |
| out body center | Return IDs, tags, members, node coordinates and bounding-box centers for non-node features. |

There are 3286 stop positions. They are intentionally retained as station candidates, not counted as confirmed unique stations.

## Source evaluation
- Reliability: community-maintained geodata; identifiers and coordinates support traceability, but completeness and operational status are not independently verified.
- Readability: JSON has nested tags/members; CSV flattens selected attributes and retains original JSON strings for audit.
- Cleanliness: missing multilingual names, repeated physical representations, incomplete links and construction features require review.
- Longevity: continuously maintained public project with historical snapshots; public Overpass instances have availability and usage constraints. Keep dated raw data and checksum for reproducibility.

## Derived fields and transformation rules
- station_id and route_id: OSM type plus numeric identifier; no replacement of original IDs.
- station_type: explicit station or mode=yes tags, bus_stop/bus_station as bus evidence; otherwise rail_unspecified for station/halt or unknown. Multiple modes retained.
- Coordinates: node coordinates or supplied bounding-box center; not necessarily precise station positions.
- alt_name, language variants, official_name, old_name, int_name and gtfs_stop_id: original tag values. *_list fields split six primary/alternate name fields on semicolons and serialize as JSON arrays; has_multiple_names flags any such field with more than one value. No invented translations.
- Empty station route_ref removed only from the structured table; route ref remains in routes; original tags remain unchanged.
- route_ids, line_route, linked_route_refs/types: aggregate distinct non-null values from explicit stop/platform roles (including entry/exit variants) matched by type and ID. Missing membership is not evidence of no service.
- normalized_station_name: Unicode NFKC, casefold and whitespace collapse only; the original name is never altered (station_name keeps the source text).
- station_name_core: grouping key built from station_name. Steps: NFKC, remove invisible direction marks, diacritics and tatweel, unify Arabic letter forms (alef, yaa, taa marbuta), casefold, drop punctuation, drop the direction clause of Arabic platform names (رصيف اتجاه ... ب...), then remove feature-type words (رصيف, محطة, محطه, مترو, مونوريل, مبنى, موقف, platform, stop, station, metro, subway, monorail, building, railway). If nothing remains, the plain normalised name is used. It exists to stop one place being counted once per platform or stop position.
- name_ar_normalized: Arabic matching key for the next stage. Source: name:ar; if that tag is empty and the name tag contains Arabic script, the name tag (column name_ar_normalized_source says which). Shared team function (cairo_conventions.normalize_arabic, identical in the Wikipedia part): NFKC, invisible marks, diacritics and tatweel removed; alef variants to ا, ى and ئ to ي, ؤ to و, ة to ه; Arabic-Indic digits to 0-9; Latin letters casefolded; punctuation removed; spaces collapsed; then a leading محطة and/or مترو removed (prefix only). The article ال is kept. Other feature-type words are kept. Empty when the record has no Arabic name. Nothing is translated or invented.
- duplicate_group: greedy deterministic grouping within station_name_core, ordered by station_id; every pair within a group has Haversine distance strictly below 300 m. Singleton/unmatched records have no duplicate group. Not confirmed duplicates.
- potential_spatial_duplicate: duplicate_group present; potential_duplicate_name: original non-null name repeated; exact-coordinate flag omitted from export because all false in this snapshot (test retained in report).
- Two different "before" numbers: Groups_Before_Fix (2637 groups, subway 144) is the v1 method (grouping by normalized_station_name, platform and stop words kept, no attach step). The first row of the sensitivity table (2615, subway 129) is the new cleaned name key (station_name_core) without the attach step. The gap between them comes from the name cleaning; the gap between that row and the 100 m row comes from the attach step.
- physical_station_group: records are first merged when they share a duplicate group (same core name, mode string and construction flag). Then every record that is not itself a station feature (platform, stop_position, or a name that differs from the station's) is attached to the nearest station feature (public_transport=station, railway=station/halt or amenity=bus_station) with the same mode string and construction flag within 100 m, nearest pairs first. A merge is skipped if it would join two groups that each already contain a station feature, so the attach step never fuses two groups that each hold a station feature. The first step (same core name within 300 m) does not check this, so 11 groups still hold more than one station feature (table "Physical groups that hold more than one station feature" in the report). physical_group_basis says how each record was grouped. All candidates get a group. Still a provisional count, not an official station inventory.
- relevance_status: railway=construction first becomes Needs Review; target mode intersection becomes Target Transport; unknown/rail_unspecified becomes Needs Review; otherwise Potentially Out of Scope. After that, any Target Transport record with no name tag is set to Needs Review, because it cannot be matched by name. relevance_reason gives the stated reason for every row.
- is_under_construction: railway=construction; needs_name_review: missing primary name. Neither implies automatic deletion.
- outside_bbox: globally valid coordinates outside the team bounding box (lat 29.70 to 30.35, lon 30.85 to 32.00, cairo_conventions.TEAM_BBOX). The raw file was fetched with the query box in overpass_query.txt (lat 29.75 to 30.35, lon 30.85 to 32.00), so the strip lat 29.70 to 29.75 was not queried.
- line_id: mode + route ref, otherwise normalized route name, otherwise route ID; provisional grouping (MiniMetro needs scope review). linked_line_ids aggregates explicit linked line IDs.
- osm_station_routes.csv: one row per station record and line. The two directions (and route variants) of a line are collapsed into one row; direction lists every route direction, route_ids and member_roles list the relations and roles that were merged, membership_records is how many membership records the row replaces. direction is the route relation's from → to tags, or its English/original name when those tags are missing.
- osm_physical_station_lines.csv: one row per physical station group and line (physical_station_name is the most frequent source name in the group; name_ar_normalized likewise).
- Counts per line: distinct linked OSM IDs and distinct physical groups; not official station counts.
- Bus 990 (relation 214280) is preserved in osm_routes.csv and flagged in osm_rejected.csv. Its eight members are ways without stop or platform roles. The provisional line summary cannot count stations for this route.
- No station records removed or merged in the CSV (grouping only adds group columns). No raw data changed. Final matching/cleaning belongs to the next stage.

## Output files and columns
| File | Rows | Columns |
|---|---|---|
| osm_stations.csv | one per station candidate | Source values, unchanged: station_id (type_id), osm_id, osm_type, station_name (tag name), name_ar, name_en, latitude, longitude, public_transport, railway, highway, amenity, operator, network, ref, gtfs_stop_id, tags (all original tags as JSON), alt_name, alt_name_ar, alt_name_en, official_name, old_name, int_name. Derived (rules above): station_type, *_list name lists, has_multiple_names, route_ids, line_route, linked_route_refs, linked_route_types, linked_line_ids, normalized_station_name, station_name_core, name_ar_normalized, name_ar_normalized_source, duplicate_group, potential_spatial_duplicate, potential_duplicate_name, physical_station_group, physical_group_basis, relevance_status, relevance_reason, is_under_construction, needs_name_review, outside_bbox. |
| osm_routes.csv | one per original route relation | All modes, including the unlinked bus 990 relation. Original member and tag data are retained. |
| osm_rejected.csv | one per route flagged for the provisional line summary | Source relation and reject_reason. The route remains in osm_routes.csv. |
| osm_station_routes.csv | one per station record and line | station_id, line_id, route_type, route_ref, direction, route_ids, member_roles, membership_records, physical_station_group (see transformation rules). |
| osm_physical_station_lines.csv | one per physical station group and line | physical_station_group, physical_station_name, name_ar_normalized, line_id, route_type, direction, osm_record_count (distinct station records), station_ids (list), membership_records. |
| osm_line_summary.csv | one per line | line_id, route_type, Route_Relations (relations in the line), Linked_OSM_Records (distinct linked station records), Physical_Groups (distinct physical groups linked). |
| osm_shared_view.csv | one per original feature and observed line, or one row for an unlinked feature | Original feature ID and coordinates, shared names and lines, source tags and screening flags. All modes stay in the handoff. |
| osm_unresolved_members.csv | one per unresolved route member | Route, referenced feature ID, member role and reason. |
| osm_duplicate_review.csv | one per record inside a duplicate group | duplicate_group, station_id, station_name, station_type, public_transport, latitude, longitude. For manual review of the 300 m name screen. |
| data/raw/MANIFEST.csv | one row per raw snapshot | Source URL, retrieval provenance, SHA-256, row/element count and notes. |
| osm_derived_manifest.csv | one row per OSM derived CSV | Project-relative file path, SHA-256 and row count. |

## API and logging
All log timestamps are UTC (ISO-8601). The three 406 lines were first written in local time; they were converted by subtracting 2 hours (assumption: Africa/Cairo, UTC+2 in December) and the original local time is kept at the end of each line. What the log proves and does not prove: it records three failed attempts (HTTP 406) on 2026-12-02 and a later 10-record sample test (HTTP 200, 2026-12-03). It has no line for the full download. The raw file itself shows that a full response was obtained (4088 elements, OSM database timestamp 2026-12-02T16:52:01Z), but what was changed between the failed attempts and the successful one, and the exact retrieval time, are not recorded. The retrieval time in MANIFEST.csv is estimated from the raw file modification time. The cause of the 406 errors was not established. The sample test is separate from the original data retrieval. The log lines were written by an earlier version of the script and their wording ("Attempt N failed") does not match the wording in the script that ships ("API attempt N FAILED"), so the log is kept as originally written and not edited. Optional collection functions use a project contact email provided at runtime, timeouts, logging and limited retry; reviewed raw file is never overwritten.

### Actual available log

    2026-12-02T16:47:43+00:00 | Attempt 1 failed: 406 Client Error: Not Acceptable for url: https://overpass-api.de/api/interpreter | (originally logged as local time 2026-12-02 18:47:43, assumed UTC+2)
    2026-12-02T16:48:14+00:00 | Attempt 2 failed: 406 Client Error: Not Acceptable for url: https://overpass-api.de/api/interpreter | (originally logged as local time 2026-12-02 18:48:14, assumed UTC+2)
    2026-12-02T16:48:45+00:00 | Attempt 3 failed: 406 Client Error: Not Acceptable for url: https://overpass-api.de/api/interpreter | (originally logged as local time 2026-12-02 18:48:45, assumed UTC+2)
    2026-12-03T23:51:28.450192+00:00 | SAMPLE TEST SUCCESS | HTTP 200 | Records: 10 | Duration: 42.17s | OSM timestamp: 2026-12-03T23:49:38Z | Project-specific User-Agent configured | Original raw file untouched

## References
- https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL
- https://wiki.openstreetmap.org/wiki/Public_transport
- https://www.openstreetmap.org/copyright
