# Shared source conventions

Every shared view begins with these columns and uses UTF-8 with a BOM and empty cells for missing values. Source-specific fields follow the shared columns.

| Column | Type and meaning |
| --- | --- |
| source | Text. GeoNames, OSM or Wikipedia |
| source_record_id | Text. GeoNames ID, OSM type plus ID, or Wikipedia table/row ID |
| name_ar, name_en | Nullable text. Original language label or source-supported spelling |
| name_ar_normalized, name_en_normalized | Nullable text. Derived by the shared cairo_conventions.py module |
| line | Nullable text. Line N for numbered metro lines; other observed OSM lines use mode-qualified IDs |
| lat, lon | Nullable decimal degrees in WGS84. OSM non-node coordinates are the supplied center |
| match_key | Nullable text. Derived only when Arabic normalization and a line are present |
| review_flag | Nullable text. Identifies missing data or coverage and scope questions |

Pandas readers should use nullable Float64 for lat and lon and string for the remaining shared columns. GeoNames supplies the first Arabic-script primary or alternate candidate and the unverified Latin primary spelling, with its supplied ASCII rendering separate. OSM prefers name:ar and name:en and labels Latin primary spelling fallbacks. Wikipedia uses its article's separate name columns.

The inclusive geographic screening window is defined in config.yaml. The saved Overpass query used a narrower southern boundary. A single OSM ID may recur with distinct explicit lines. Wikipedia keeps one row per station-line and GeoNames keeps one row per source ID. A blank line indicates missing source evidence.
