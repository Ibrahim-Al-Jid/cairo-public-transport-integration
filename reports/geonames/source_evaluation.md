# GeoNames Egypt source evaluation

**Project 5 · Cairo Public Transport Stations & Lines · Reported collection date 3 December 2026**

GeoNames supplies a country-wide gazetteer with a geographic ID, names, a feature code and a point location for each record. Those fields make it useful for identifying possible matches between station records. The file has no route, line, timetable or service-status fields. [GeoNames data export](https://www.geonames.org/export/)

## Acquisition and integrity

1. Farah reported downloading the official Egypt country archive over HTTPS using PowerShell `Invoke-WebRequest`. The recorded response was HTTP 200 with a Last-Modified value of 3 December 2026 at 02:50:31 UTC. This is the server file timestamp. The exact retrieval time is unavailable. [Egypt archive](https://download.geonames.org/export/dump/EG.zip)
2. Read the archive's `readme.txt` to assign the column names. The country member `EG.txt` uses UTF-8, tab separators and no header. Its first row is a place record. [GeoNames file specification](https://download.geonames.org/export/dump/readme.txt)
3. Extracted the bytes of `EG.txt` to `geonames_raw.txt` under a new filename. Verified the extracted file against the archive member. All filters and profiling conversions run in memory.

| Snapshot item | Bytes | SHA-256 |
| --- | ---: | --- |
| Downloaded Egypt ZIP (reported; archive was not supplied) | 1,859,251 | `997cbb2f87fa50b56b0741f060319e0f58e5192fadcc1fd6596e669d1acb601d` |
| Original `EG.txt` and delivered `geonames_raw.txt` | 7,068,128 | `0b4c57e4ed8cbd372b5b6763265b34aab854ddd05ae5ed46ba3df2efd727c4b0` |

GeoNames republishes its extracts daily. The raw file in this submission fixes the version used for all reported counts. Credit for the geographic records belongs to GeoNames. The derived CSV selects records and fields and changes the column headers. [GeoNames](https://www.geonames.org/) · [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/)

## Raw-file dictionary

Position is one-based. The script uses underscores for spaces in GeoNames field names. It reads text first to preserve leading zeros and source precision, then parses typed copies for analysis. **Missing** counts blank or whitespace-only cells and recognized DEM no-data codes. Source population zeros remain literal zeros.

| Position | Source field | Meaning | Analysis type | Missing / 35,030 |
| ---: | --- | --- | --- | ---: |
| 1 | `geonameid` | GeoNames record identifier | Integer | 0 |
| 2 | `name` | Primary place name, including original characters | Text | 0 |
| 3 | `asciiname` | ASCII rendering of the primary name | Text | 0 |
| 4 | `alternatenames` | Comma-separated name variants and transliterations | Text | 4,818 |
| 5 | `latitude` | North–south position in WGS84 decimal degrees | Decimal | 0 |
| 6 | `longitude` | East–west position in WGS84 decimal degrees | Decimal | 0 |
| 7 | `feature_class` | Broad feature category, such as `S` for spot features | Text | 0 |
| 8 | `feature_code` | Specific place type, such as `MTRO` | Text | 0 |
| 9 | `country_code` | Two-letter country code | Text | 0 |
| 10 | `cc2` | Additional country codes, separated by commas | Text | 34,995 |
| 11 | `admin1_code` | First-level administrative unit, a governorate in Egypt | Text | 219 |
| 12 | `admin2_code` | Second-level administrative unit code | Text | 34,886 |
| 13 | `admin3_code` | Third-level administrative unit code | Text | 35,029 |
| 14 | `admin4_code` | Fourth-level administrative unit code | Text | 35,030 |
| 15 | `population` | Population value recorded by GeoNames | Integer | 0 |
| 16 | `elevation` | Recorded elevation in metres | Integer | 34,471 |
| 17 | `dem` | Terrain elevation in metres from a digital elevation model | Integer | 324 |
| 18 | `timezone` | IANA time-zone identifier | Text | 8 |
| 19 | `modification_date` | Date GeoNames last changed the record | Date | 0 |

All 324 missing DEM observations contain `-9999`. The profile counts the DEM values `-9999` and `-32768` as no-data only in this field. The raw file contains no occurrences of `-32768`. [GeoNames elevation documentation](https://www.geonames.org/export/web-services.html)

## Fields supplied to the team

| CSV header | Raw field | Interpretation |
| --- | --- | --- |
| Name | `name` | Primary source spelling |
| Alternate Names | `alternatenames` | Entire source cell, quoted in CSV where needed |
| Latitude | `latitude` | Source WGS84 latitude |
| Longitude | `longitude` | Source WGS84 longitude |
| Feature Type | `feature_code` | Original GeoNames code, decoded in the profiling report |
| Geographic ID | `geonameid` | Source key for tracing the selected row back to the Egypt extract |

## Fitness for station matching

- **Identity.** Every retained ID is unique. Two records share the primary name *Bashtīl*. Use the ID to trace a record and the coordinates and alternate names to investigate a proposed match.
- **Language.** A name cell can contain a primary spelling, multiple transliterations and an Arabic name together. The country file supplies no language labels for individual variants. The Arabic-letter count measures script presence only.
- **Coverage.** The dedicated bus codes have zero rows in this snapshot. Two of the four retained generic terminals have explicit references to buses in their source names or aliases, including `7915217` (“موقف أتوبيس الأميرية”). Other generic rail and terminal records retain their original types. A count by feature code cannot establish a service inventory.
- **Geography.** The governorate code and coordinate window provide a reproducible working boundary. All 73 station candidates in the three governorates lack a second-level administrative code. Some raw coordinates are outside Egypt, and coordinates for some retained stations have limited precision. For example, the source gives `Ţurá al Balad` (`347191`) as (29.95, 31.26667).
- **Currency.** The retained records have modification dates between 10 July 2011 and 11 March 2026. A modification date records a database edit. An operator would need to confirm whether a service currently runs. [GeoNames file specification](https://download.geonames.org/export/dump/readme.txt)

## Running the code

Tested with Python 3.12.14 and Pandas 3.0.1. In this folder, run the following commands to reproduce both CSV files from the delivered snapshot.

```sh
python -m pip install -r requirements.txt
python -m src.geonames.geonames_profiling
```

To collect the official archive again, run `python -m src.geonames.geonames_profiling --download --folder fresh_snapshot`. To use a previously downloaded archive, run `python -m src.geonames.geonames_profiling --archive EG.zip --folder fresh_snapshot`. A different snapshot requires a separate folder. The script prints the raw SHA-256 so the team can tell which download it profiled.
