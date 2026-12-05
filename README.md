# Cairo Public Transport Stations & Lines


## Integration

Open [Cairo Transport Integration.ipynb](notebooks/Cairo_Transport_Integration.ipynb) in Jupyter from the project folder or the notebooks folder. The notebook covers the source files, matching rules, reviewed decisions, merge counts, station-line relationships and source tracing.

Run the same integration from the project root with `python -m src.integration`. It reads frozen Phase 1 inputs and verifies the three raw SHA-256 hashes. CSV outputs are in `data/interim/integration/`. The [integration report](reports/integration_report.md) and the [station match review](reports/station_match_review.csv) document the decisions. See [source-level preparation](#question) below for the original collection and processing commands.

## Question

Which metro, monorail and bus station records can the team identify across Greater Cairo, and which lines can be established from each source? This package covers Phase 1 source preparation by Farah, Afnan and Ahmed.

## Sources

- GeoNames: an Egypt gazetteer with stable IDs, feature codes and WGS84 points; no line memberships.
- OpenStreetMap: Overpass JSON with candidate features, routes and explicit member links; completeness varies by mode.
- Wikipedia: the saved Cairo Metro station list, with Arabic and English spellings, coordinates and dates of differing precision.

See the [source evaluations](reports/source_evaluation.md).

## How to run

From the extracted project root, with Python 3.10 and the pinned dependencies installed:

```text
python -m pip install -r requirements.txt
python -m src.phase1
python -m pytest -q
```

The processing command is offline and verifies the raw snapshots before and after each run. Use `python -m src.phase1 --verify-only` to check hashes, or add `--source geonames`, `--source osm` or `--source wikipedia` to run one source. The underlying entry points are `src.geonames.geonames_profiling`, `src.osm.osm_collection`, and `src.wikipedia.wikipedia_pipeline`, each runnable with `python -m`.

## Row counts

| Source | Raw | Phase 1 |
| --- | ---: | --- |
| GeoNames | 35,030 national rows | 69 selected, 34,961 accounted exclusions |
| OSM | 4,088 elements | 4,075 candidate features, 13 routes |
| Wikipedia | 89 station-line rows | 89 retained, including 10 rows across five interchanges |

## Processing decisions

1. GeoNames applies the official 19-field schema and filters by feature class/code, governorate and the team bounding box.
2. All handoff CSVs use one convention for names, nullable fields and WGS84 decimal degrees. Source IDs remain available.
3. OSM keeps every collected candidate and each feature-line pair established by explicit membership. A candidate without a line keeps a blank line field.
4. OSM candidate grouping is retained as provisional profiling. The shared handoff uses original feature IDs and coordinates.
5. Wikipedia preserves individual station-line rows, cleans footnotes and derives opening dates at their original precision.

## Figures

The six figures specified for the complete project belong to later phases. The OSM notebook inspects Phase 1 exports.

## Limitations

The sources describe different units, time periods and coverage. The saved OSM query excludes the southern 0.05 degrees of the team box, and its bus route has no stop/platform members. The GeoNames extract has limited bus coverage. The Wikipedia page covers Lines 1–3. See the [Phase 1 review](reports/PHASE1_REVIEW.md) for provenance, checks and known gaps.

## Team roles

- Farah owns `src/geonames` and `reports/geonames`.
- Afnan owns `src/osm`, the OSM notebook and `reports/osm`.
- Ahmed owns `src/wikipedia`, the Wikipedia tests and `reports/wikipedia`.

[Shared conventions](CONVENTIONS.md) · [Verified source statistics](reports/data_quality_report.md)
