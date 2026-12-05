# Source evaluation

| Source | Reliability | Readability and cleanliness | Longevity |
| --- | --- | --- | --- |
| GeoNames | Public gazetteer with stable IDs; classifications and coverage are approximate | Headerless UTF-8 TSV, packed aliases, missing fields and repeated names | Regularly republished; frozen country member supports reproducibility |
| OpenStreetMap | Community-maintained records with auditable IDs; coverage varies by mode | Nested JSON tags and members, missing language tags and several feature representations | Public endpoint availability varies; original response and query retained |
| Wikipedia | Community-maintained secondary source useful for the three metro lines | HTML tables with footnotes, DMS strings and dates of mixed precision | Page structure can change; cached HTML permits offline processing |

- [Farah's evaluation](geonames/source_evaluation.md)
- [Afnan's documentation](osm/osm_source_notes.md)
- [Ahmed's documentation](wikipedia/wikipedia_source_notes.md)
- [Raw provenance and hashes](../data/raw/MANIFEST.csv)
