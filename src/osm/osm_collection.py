"""Reproduce the reviewed Cairo OSM snapshot, the corrected CSV exports and the handover reports.
Default: offline, no raw edits. Use --help for optional new API extraction.
"""
import argparse
import hashlib
import json
import math
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from getpass import getpass
import pandas as pd
import requests

from ..cairo_conventions import (
    CONFIG, PROJECT_ROOT, SHARED_COLUMNS, TEAM_BBOX, has_arabic_letter, in_team_bbox,
    make_match_key, normalize_arabic, normalize_english, shared_line_from_osm,
    standardize_shared_view,
)
from ..raw_integrity import verify_raw_file

SOURCE = CONFIG["osm"]
API_URL = SOURCE["endpoint"]
QUERY_FILE = Path(__file__).with_name("overpass_query.txt")
RAW_FILE = PROJECT_ROOT / SOURCE["raw_file"]
INTERIM_DIR = PROJECT_ROOT / "data/interim/osm"
REPORTS_DIR = PROJECT_ROOT / "reports/osm"
REJECTED_DIR = PROJECT_ROOT / "data/rejected"
LOG_FILE = PROJECT_ROOT / "logs/osm_api_log.txt"
ATTACH_RADIUS_M = 100      # platform / stop_position -> nearest station feature
DISTANCE_THRESHOLD = 300   # name-based spatial duplicate screen
LOCAL_LOG_UTC_OFFSET_HOURS = 2   # Africa/Cairo in December (EET, no DST); assumption, see source notes
REJECTED_LINES = {"bus:ref:990": "Route relation 214280 has no member with a stop or platform role, so no station candidate is linked to it (8 member ways only). It fails the project rule that every line has at least two stations."}


def log_event(message):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(f"{datetime.now(timezone.utc).isoformat()} | {message}\n")


def fetch_new_snapshot(email, sample=False):
    """Optional separate collection; never replaces the reviewed snapshot."""
    if not email or "@" not in email or "\n" in email or "\r" in email:
        raise ValueError("Provide an authorized project contact email.")
    query = ('[out:json][timeout:30];node["highway"="bus_stop"]'
             '(29.75,30.85,30.35,32.00);out body 10;') if sample else QUERY_FILE.read_text(encoding="utf-8")
    headers = {"User-Agent": f"CairoPublicTransportDataWrangling/1.0 (Academic Project; contact: {email})", "Accept": "application/json"}
    for attempt in range(1, SOURCE["max_attempts"] + 1):
        start = time.perf_counter()
        try:
            response = requests.post(API_URL, data={"data": query}, headers=headers, timeout=SOURCE["sample_timeout_seconds" if sample else "full_timeout_seconds"])
            response.raise_for_status()
            payload = response.json()
            if payload.get("remark") or not payload.get("elements"):
                raise ValueError("Incomplete or empty Overpass response")
            count = len(payload["elements"])
            if sample and count != 10:
                raise ValueError(f"Expected 10 elements; got {count}")
            now = datetime.now(timezone.utc)
            elapsed = time.perf_counter() - start
            if not sample:
                filename = RAW_FILE.parent / f"osm_raw_{now:%Y%m%dT%H%M%SZ}.json"
                with filename.open("xb") as file:
                    file.write(response.content)
                pd.DataFrame([{"file": filename.name, "source_url": API_URL,
                    "retrieved_at_utc": now.isoformat(), "sha256": hashlib.sha256(response.content).hexdigest(),
                    "rows": count, "notes": "Separate new extraction; not the reviewed snapshot."}]).to_csv(
                    filename.with_suffix(".manifest.csv"), index=False, encoding="utf-8-sig")
            log_event(f"{'SAMPLE TEST' if sample else 'NEW SNAPSHOT'} SUCCESS | HTTP {response.status_code} | Records: {count} | Duration: {elapsed:.2f}s | OSM timestamp: {payload.get('osm3s', {}).get('timestamp_osm_base')} | Original raw file untouched")
            print(f"Success: HTTP {response.status_code}, {count} records, {elapsed:.2f}s")
            return
        except (requests.RequestException, ValueError) as exc:
            log_event(f"API attempt {attempt} FAILED | {type(exc).__name__}: {exc}")
            status = exc.response.status_code if isinstance(exc, requests.HTTPError) and exc.response is not None else None
            permanent_client_error = status is not None and 400 <= status < 500 and status not in (408, 429)
            if attempt == SOURCE["max_attempts"] or permanent_client_error:
                raise
            delay = SOURCE["retry_delay_seconds"] * attempt
            if status == 429:
                retry_after = exc.response.headers.get("Retry-After", "")
                if retry_after.isdigit():
                    delay = max(delay, int(retry_after))
            time.sleep(delay)


def markdown_table(df):
    def fmt(x):
        if pd.isna(x): return "—"
        if isinstance(x, float): return f"{x:.2f}"
        return str(x).replace("|", "\\|").replace("\n", " ")
    return "\n".join(["| " + " | ".join(map(str, df.columns)) + " |",
        "| " + " | ".join(["---"] * len(df.columns)) + " |"] +
        ["| " + " | ".join(fmt(x) for x in row) + " |" for row in df.itertuples(index=False, name=None)])


def missing_table(df):
    return pd.DataFrame({"Column": df.columns, "Missing Count": df.isna().sum().values,
        "Missing Percentage": df.isna().mean().values * 100}).sort_values("Missing Percentage", ascending=False).reset_index(drop=True)


def normalize_name(value):
    if pd.isna(value): return None
    return " ".join(unicodedata.normalize("NFKC", str(value)).casefold().split()) or None


_INVISIBLE = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_TASHKEEL = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
_ARABIC_LETTERS = re.compile("[\u0600-\u06ff]")
_AR_MAP = str.maketrans({"أ":"ا","إ":"ا","آ":"ا","ٱ":"ا","ى":"ي","ئ":"ي","ؤ":"و","ة":"ه","ی":"ي","ک":"ك","ھ":"ه",
    "٠":"0","١":"1","٢":"2","٣":"3","٤":"4","٥":"5","٦":"6","٧":"7","٨":"8","٩":"9"})
_PUNCT = re.compile(r"[^\w\s]|_", re.UNICODE)
# Wording that names the kind of feature (not the place) -> stripped when building station_name_core.
_PLATFORM_DIRECTION_AR = re.compile(r"^رصيف\s+اتجاه\s+.+?\s+ب(?=محطه|محطة|مترو|\S)")
_FEATURE_WORDS_AR = {"رصيف","محطه","محطة","مترو","مونوريل","مبني","مبنى","موقف"}
_FEATURE_WORDS_EN = {"platform","stop","station","metro","subway","monorail","building","railway"}


# normalize_arabic and normalize_english come from cairo_conventions.py (one function shared with the Wikipedia part).


def has_arabic(value):
    return value is not None and not pd.isna(value) and bool(_ARABIC_LETTERS.search(str(value)))


def station_name_core(value):
    """Name used for grouping: normalised, with feature-type wording (platform, stop, station, metro, رصيف, محطة, مترو...)
    removed and the direction clause of platform names dropped. Falls back to the plain normalised name if nothing is left."""
    if value is None or pd.isna(value): return None
    text = unicodedata.normalize("NFKC", str(value))
    text = _INVISIBLE.sub("", text)
    text = _TASHKEEL.sub("", text).translate(_AR_MAP).casefold()
    text = _PUNCT.sub(" ", text)
    text = " ".join(text.split())
    text = _PLATFORM_DIRECTION_AR.sub("", text)
    words = text.split()
    core = [w for w in words if w not in _FEATURE_WORDS_AR and w not in _FEATURE_WORDS_EN]
    # attached Arabic prefix forms such as بمحطة / للمحطة are already handled by the direction rule above
    return " ".join(core) or " ".join(words) or None


def normalize_log_timestamps():
    """Rewrite legacy local-time log lines ('YYYY-MM-DD HH:MM:SS ...') as UTC ISO-8601 so the whole log uses one timezone."""
    if not LOG_FILE.exists(): return 0
    out, changed = [], 0
    pattern = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2}) (.*)$")
    for line in LOG_FILE.read_text(encoding="utf-8").splitlines():
        m = pattern.match(line)
        if m:
            local = datetime.strptime(f"{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S")
            utc = (local - timedelta(hours=LOCAL_LOG_UTC_OFFSET_HOURS)).replace(tzinfo=timezone.utc)
            out.append(f"{utc.isoformat()} | {m.group(3)} | (originally logged as local time {m.group(1)} {m.group(2)}, assumed UTC+{LOCAL_LOG_UTC_OFFSET_HOURS})")
            changed += 1
        else:
            out.append(line)
    if changed:
        LOG_FILE.write_text("\n".join(out) + "\n", encoding="utf-8")
    return changed


def haversine_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2-lon1)
    a = math.sin((p2-p1)/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*6371000*math.asin(math.sqrt(min(1,max(0,a))))


def split_names(value):
    return [] if pd.isna(value) else [x.strip() for x in str(value).split(";") if x.strip()]


def build_shared_view(stations, memberships):
    """Preserve each original OSM feature and every observed line membership."""
    station_columns = ["station_id", "osm_id", "osm_type", "station_name", "name_ar",
                       "name_en", "latitude", "longitude", "station_type", "relevance_status"]
    links = memberships[["station_id", "line_id"]].drop_duplicates()
    view = stations[station_columns].merge(links, on="station_id", how="left", validate="one_to_many")
    view = view.rename(columns={"station_id": "source_record_id", "latitude": "lat", "longitude": "lon"})
    primary = view["station_name"].fillna("")
    has_arabic = primary.map(has_arabic_letter)
    view["name_ar"] = view["name_ar"].where(view["name_ar"].fillna("").str.strip().ne(""), primary.where(has_arabic))
    # Prefer the explicit language tag. Label Latin generic spellings separately.
    explicit_en = view["name_en"].fillna("").str.strip().ne("")
    latin_primary = primary.str.contains(r"[A-Za-z]", regex=True) & ~has_arabic
    view["name_en"] = view["name_en"].where(explicit_en, primary.where(latin_primary))
    view["name_en_evidence"] = pd.Series(pd.NA, index=view.index, dtype="string")
    view.loc[explicit_en, "name_en_evidence"] = "name:en"
    view.loc[~explicit_en & latin_primary, "name_en_evidence"] = "source primary Latin spelling (language unverified)"
    view["name_ar_normalized"] = view["name_ar"].map(normalize_arabic)
    view["name_en_normalized"] = view["name_en"].map(normalize_english)
    view["line"] = view["line_id"].map(shared_line_from_osm, na_action="ignore")
    view["match_key"] = [make_match_key(line, name) if pd.notna(line) else None for line, name in zip(view["line"], view["name_ar_normalized"])]

    def review_flag(row):
        flags = []
        if not in_team_bbox(row.lat, row.lon):
            flags.append("missing coordinates or outside team bbox")
        if pd.isna(row.line):
            flags.append("no explicit line membership")
        if pd.isna(row.name_ar) and pd.isna(row.name_en):
            flags.append("no language-specific name selected")
        if row.relevance_status != "Target Transport":
            flags.append(row.relevance_status)
        return "; ".join(flags) or None

    view["review_flag"] = [review_flag(row) for row in view.itertuples(index=False)]
    view["source"] = "OSM"
    columns = SHARED_COLUMNS + ["line_id", "osm_id", "osm_type", "station_name", "station_type", "relevance_status", "name_en_evidence"]
    return standardize_shared_view(view[columns])


def main():
    for directory in (INTERIM_DIR, REPORTS_DIR, REJECTED_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    normalize_log_timestamps()
    raw_record = verify_raw_file(RAW_FILE)
    raw_hash_before = raw_record["sha256"]
    retrieved_at = raw_record["retrieved_at_utc"]
    data = json.loads(RAW_FILE.read_text(encoding="utf-8"))
    elements = data["elements"]
    osm_timestamp = data.get("osm3s", {}).get("timestamp_osm_base")
    df_osm = pd.DataFrame(elements)
    if data.get("remark") or len(elements) != int(raw_record["rows"]):
        raise ValueError("Overpass response is incomplete or its element count differs from the manifest.")

    stations = []

    routes = []

    for element in elements:

        tags = element.get("tags", {})

        if (
            element["type"] == "relation"
            and tags.get("type") == "route"
            and tags.get("route") in ["subway", "monorail", "bus"]
        ):
            routes.append(element)

        else:
            stations.append(element)

    separation_summary = pd.DataFrame({
        "Dataset": [
            "Station Candidates",
            "Route Relations",
            "Total OSM Elements"
        ],
        "Records": [
            len(stations),
            len(routes),
            len(elements)
        ]
    })

    def get_station_type(tags):

        modes = []

        for mode in [
            "subway", "monorail", "bus",
            "train", "tram", "light_rail",
            "ferry", "trolleybus"
        ]:

            if (
                tags.get("station") == mode
                or tags.get(mode) == "yes"
            ):
                modes.append(mode)

        if (
            tags.get("highway") == "bus_stop"
            or tags.get("amenity") == "bus_station"
        ):
            if "bus" not in modes:
                modes.append("bus")

        if modes:
            return ";".join(modes)

        if tags.get("railway") in ["station", "halt"]:
            return "rail_unspecified"

        return "unknown"

    station_records = []

    for element in stations:

        tags = element.get("tags", {})
        center = element.get("center", {})

        station_records.append({

            "station_id": f'{element["type"]}_{element["id"]}',
            "osm_id": element["id"],
            "osm_type": element["type"],

            "station_name": tags.get("name"),
            "name_ar": tags.get("name:ar"),
            "name_en": tags.get("name:en"),

            "latitude": element.get("lat", center.get("lat")),
            "longitude": element.get("lon", center.get("lon")),

            "station_type": get_station_type(tags),

            "public_transport": tags.get("public_transport"),
            "railway": tags.get("railway"),
            "highway": tags.get("highway"),
            "amenity": tags.get("amenity"),

            "operator": tags.get("operator"),
            "network": tags.get("network"),
            "ref": tags.get("ref"),
            "route_ref": tags.get("route_ref"),
            "gtfs_stop_id": tags.get("gtfs:stop_id"),

            "tags": json.dumps(tags, ensure_ascii=False)

        })

    df_stations = pd.DataFrame(station_records)

    station_summary = pd.DataFrame({
        "Metric": ["Total Records", "Total Columns"],
        "Value": [
            df_stations.shape[0],
            df_stations.shape[1]
        ]
    })

    # Enhanced source attributes and name lists
    parsed_tags = df_stations["tags"].map(json.loads)
    additional_tags = {"alt_name":"alt_name", "alt_name_ar":"alt_name:ar", "alt_name_en":"alt_name:en",
        "official_name":"official_name", "old_name":"old_name", "int_name":"int_name", "gtfs_stop_id":"gtfs:stop_id"}
    for column, tag in additional_tags.items():
        df_stations[column] = parsed_tags.map(lambda tags: tags.get(tag))
    if df_stations["route_ref"].isna().all():
        df_stations = df_stations.drop(columns=["route_ref"])
    name_columns = ["station_name", "name_ar", "name_en", "alt_name", "alt_name_ar", "alt_name_en"]
    for column in name_columns:
        df_stations[f"{column}_list"] = df_stations[column].apply(split_names).apply(lambda names: json.dumps(names, ensure_ascii=False) if names else None)
    df_stations["has_multiple_names"] = df_stations[name_columns].apply(lambda row: any(len(split_names(value)) > 1 for value in row), axis=1)


    route_records = []

    for element in routes:

        tags = element.get("tags", {})
        members = element.get("members", [])

        route_records.append({

            "route_id": f'relation_{element["id"]}',
            "osm_id": element["id"],

            "route_name": tags.get("name"),
            "name_ar": tags.get("name:ar"),
            "name_en": tags.get("name:en"),

            "route_type": tags.get("route"),
            "route_ref": tags.get("ref"),

            "from": tags.get("from"),
            "to": tags.get("to"),

            "operator": tags.get("operator"),
            "network": tags.get("network"),

            "members_count": len(members),

            "members": json.dumps(
                members, ensure_ascii=False
            ),

            "tags": json.dumps(
                tags, ensure_ascii=False
            )
        })

    df_routes = pd.DataFrame(route_records)

    station_ids = set(df_stations["station_id"])

    station_route_records = []

    unmatched_route_members = []

    valid_roles = [
        "stop",
        "stop_entry_only",
        "stop_exit_only",
        "platform",
        "platform_entry_only",
        "platform_exit_only"
    ]

    for route in routes:

        route_tags = route.get("tags", {})
        route_id = f'relation_{route["id"]}'

        for member in route.get("members", []):

            if member.get("role") not in valid_roles:
                continue

            station_id = f'{member["type"]}_{member["ref"]}'

            if station_id in station_ids:

                station_route_records.append({
                    "station_id": station_id,
                    "route_id": route_id,
                    "route_name": route_tags.get("name"),
                    "route_type": route_tags.get("route"),
                    "route_ref": route_tags.get("ref"),
                    "member_role": member.get("role")
                })

            else:

                unmatched_route_members.append({
                    "station_id": station_id,
                    "route_id": route_id,
                    "member_role": member.get("role")
                })

    df_station_routes = pd.DataFrame(
        station_route_records,
        columns=[
            "station_id",
            "route_id",
            "route_name",
            "route_type",
            "route_ref",
            "member_role"
        ]
    )

    linking_summary = pd.DataFrame({
        "Metric": [
            "Station–Route Memberships",
            "Unique Linked Stations",
            "Unmatched Route Members"
        ],
        "Count": [
            len(df_station_routes),
            df_station_routes["station_id"].nunique(),
            len(unmatched_route_members)
        ]
    })

    def combine_unique(values):

        values = values.dropna().astype(str).unique()

        if len(values) == 0:
            return None

        return "; ".join(values)

    route_info = df_station_routes.groupby("station_id").agg(
        route_ids=("route_id", combine_unique),
        line_route=("route_name", combine_unique),
        linked_route_refs=("route_ref", combine_unique),
        linked_route_types=("route_type", combine_unique)
    ).reset_index()

    df_stations = df_stations.drop(
        columns=[
            "route_ids",
            "line_route",
            "linked_route_refs",
            "linked_route_types"
        ],
        errors="ignore"
    )

    df_stations = df_stations.merge(
        route_info,
        on="station_id",
        how="left",
        validate="many_to_one"
    )

    linked_stations = df_stations["route_ids"].notna().sum()

    unlinked_stations = df_stations["route_ids"].isna().sum()

    coverage_summary = pd.DataFrame({
        "Linking Status": [
            "Linked to Routes",
            "Without Route Links"
        ],
        "Count": [
            linked_stations,
            unlinked_stations
        ]
    })

    coverage_summary["Percentage"] = (
        coverage_summary["Count"] / len(df_stations) * 100
    )

    duplicate_ids = df_stations.duplicated(
        subset=["station_id"],
        keep=False
    )

    duplicate_names = (
        df_stations["station_name"].notna()
        & df_stations.duplicated(
            subset=["station_name"],
            keep=False
        )
    )

    duplicate_coords = (
        df_stations[["latitude", "longitude"]].notna().all(axis=1)
        & df_stations.duplicated(
            subset=["latitude", "longitude"],
            keep=False
        )
    )

    duplicate_name_coords = (
        df_stations["station_name"].notna()
        & df_stations[["latitude", "longitude"]].notna().all(axis=1)
        & df_stations.duplicated(
            subset=[
                "station_name",
                "latitude",
                "longitude"
            ],
            keep=False
        )
    )

    duplicate_summary = pd.DataFrame({
        "Duplicate Check": [
            "Duplicate OSM IDs",
            "Repeated Station Names",
            "Repeated Coordinates",
            "Repeated Names and Coordinates"
        ],
        "Count": [
            duplicate_ids.sum(),
            duplicate_names.sum(),
            duplicate_coords.sum(),
            duplicate_name_coords.sum()
        ]
    })

    duplicate_summary["Percentage"] = (
        duplicate_summary["Count"]
        / len(df_stations) * 100
    )

    # Spatial duplicate groups: deterministic greedy all-pairs threshold
    df_stations["normalized_station_name"] = df_stations["station_name"].apply(normalize_name)
    df_stations["station_name_core"] = df_stations["station_name"].apply(station_name_core)

    def cluster_by_name(name_column):
        result = pd.Series(pd.NA, index=df_stations.index, dtype="string")
        eligible = df_stations[df_stations[name_column].notna() & df_stations["latitude"].between(-90,90) & df_stations["longitude"].between(-180,180)]
        number = 0
        for name, records in eligible.groupby(name_column, sort=True):
            clusters = []
            for idx, row in records.sort_values("station_id").iterrows():
                point = (idx, row["latitude"], row["longitude"])
                for cluster in clusters:
                    if all(haversine_m(point[1], point[2], other[1], other[2]) < DISTANCE_THRESHOLD for other in cluster):
                        cluster.append(point)
                        break
                else:
                    clusters.append([point])
            for cluster in clusters:
                if len(cluster) < 2: continue
                number += 1
                result.loc[[point[0] for point in cluster]] = f"DUP_{number:04d}"
        return result, number

    legacy_duplicate_group, legacy_group_number = cluster_by_name("normalized_station_name")   # v1 method, kept only for before/after numbers
    df_stations["duplicate_group"], group_number = cluster_by_name("station_name_core")
    df_stations["potential_spatial_duplicate"] = df_stations["duplicate_group"].notna()
    duplicate_group_sizes = df_stations["duplicate_group"].value_counts()
    spatial_duplicate_summary = pd.DataFrame({"Metric":["Total Station Candidates","Repeated Original Names","Exact Duplicate Coordinates","Spatial Duplicate Groups (name-only key, before fix)","Spatial Duplicate Groups","Records in Spatial Groups","Records Outside Spatial Groups","Largest Group Size","Records Removed"], "Count":[len(df_stations),duplicate_names.sum(),duplicate_coords.sum(),legacy_group_number,group_number,df_stations["potential_spatial_duplicate"].sum(),df_stations["duplicate_group"].isna().sum(),int(duplicate_group_sizes.max()) if len(duplicate_group_sizes) else 0,0]})
    spatial_duplicate_preview = df_stations.loc[df_stations["duplicate_group"].notna(), ["duplicate_group","station_id","station_name","station_type","public_transport","latitude","longitude"]].sort_values("duplicate_group")

    # Physical stations: (1) same core name within 300 m (and same mode and construction state),
    # (2) platforms / stop positions / unnamed features attached to the nearest station feature within ATTACH_RADIUS_M.
    construction_flags = df_stations["railway"].eq("construction")
    is_anchor = (df_stations["public_transport"].isin(["station", "platform;station"])
                 | df_stations["railway"].isin(["station", "halt"]) | df_stations["amenity"].eq("bus_station")) & ~df_stations["railway"].eq("platform")

    def build_physical_groups(duplicate_series, attach, radius=ATTACH_RADIUS_M):
        n = len(df_stations)
        parent = list(range(n))
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        keys = (duplicate_series.fillna(df_stations["station_id"]).astype(str) + "|" + df_stations["station_type"].astype(str) + "|" + construction_flags.astype(str)).tolist()
        first = {}
        for pos, key in enumerate(keys):
            if key in first: parent[find(pos)] = find(first[key])
            else: first[key] = pos
        basis = ["name_distance" if duplicate_series.iloc[pos] is not pd.NA and pd.notna(duplicate_series.iloc[pos]) else "single_record" for pos in range(n)]
        if attach:
            anchors = [pos for pos in range(n) if bool(is_anchor.iloc[pos])]
            lat_l, lon_l = df_stations["latitude"].tolist(), df_stations["longitude"].tolist()
            types, cons, ids = df_stations["station_type"].tolist(), construction_flags.tolist(), df_stations["station_id"].tolist()
            anchor_flag = is_anchor.tolist()
            pairs = []
            for pos in range(n):
                if anchor_flag[pos]: continue
                for a in anchors:
                    if types[a] != types[pos] or cons[a] != cons[pos]: continue
                    if abs(lat_l[a]-lat_l[pos]) > radius / 111000 * 1.2 or abs(lon_l[a]-lon_l[pos]) > radius / 88000 * 1.2: continue
                    d = haversine_m(lat_l[pos], lon_l[pos], lat_l[a], lon_l[a])
                    if d <= radius: pairs.append((d, ids[pos], ids[a], pos, a))
            pairs.sort()
            has_anchor = {}
            for pos in range(n):
                if anchor_flag[pos]: has_anchor[find(pos)] = has_anchor.get(find(pos), 0) + 1
            for d, _, _, pos, a in pairs:
                ra, rb = find(pos), find(a)
                if ra == rb: continue
                if has_anchor.get(ra, 0) and has_anchor.get(rb, 0): continue   # never merge two different station features
                parent[ra] = rb
                has_anchor[rb] = has_anchor.get(rb, 0) + has_anchor.get(ra, 0)
                basis[pos] = "attached_to_station_within_100m"
        roots = [find(pos) for pos in range(n)]
        comp_min = {}
        for pos, r in enumerate(roots):
            comp_min[r] = min(comp_min.get(r, ids_all[pos]), ids_all[pos])
        labels = pd.Series([comp_min[r] + "|" + keys[pos].split("|", 1)[1] for pos, r in enumerate(roots)], index=df_stations.index)
        codes = pd.factorize(labels, sort=True)[0]
        return pd.Series([f"PHY_{c + 1:05d}" for c in codes], index=df_stations.index), basis

    ids_all = df_stations["station_id"].tolist()
    legacy_physical, _ = build_physical_groups(legacy_duplicate_group, attach=False)
    df_stations["physical_station_group"], physical_basis = build_physical_groups(df_stations["duplicate_group"], attach=True)
    group_size = df_stations["physical_station_group"].map(df_stations["physical_station_group"].value_counts())
    df_stations["physical_group_basis"] = [b if group_size.iloc[i] > 1 else "single_record" for i, b in enumerate(physical_basis)]
    # records grouped by name+distance that are not attached keep "name_distance"; anchors inside multi-record groups too
    df_stations.loc[(group_size > 1) & df_stations["physical_group_basis"].eq("single_record"), "physical_group_basis"] = "station_feature_or_name_group"
    physical_summary = df_stations.groupby("station_type").agg(OSM_Records=("station_id","size"), Physical_Groups=("physical_station_group","nunique")).reset_index()
    legacy_counts = df_stations.assign(_legacy=legacy_physical).groupby("station_type")["_legacy"].nunique()
    physical_summary.insert(2, "Groups_Before_Fix", physical_summary["station_type"].map(legacy_counts).astype(int))
    physical_summary["Records_Minus_Groups"] = physical_summary["OSM_Records"] - physical_summary["Physical_Groups"]
    physical_summary = physical_summary.sort_values("OSM_Records", ascending=False).reset_index(drop=True)
    sensitivity_rows = []
    for radius in (0, 50, 100, 150, 200):
        trial, _ = build_physical_groups(df_stations["duplicate_group"], attach=radius > 0, radius=radius)
        if radius == ATTACH_RADIUS_M: assert (trial == df_stations["physical_station_group"]).all()
        by_type = df_stations.assign(_g=trial).groupby("station_type")["_g"].nunique()
        sensitivity_rows.append({"Attach radius (m)": "no attach (new cleaned name key, 300 m)" if radius == 0 else radius, "All modes": trial.nunique(),
            "subway": int(by_type.get("subway", 0)), "monorail": int(by_type.get("monorail", 0)), "train": int(by_type.get("train", 0)), "bus": int(by_type.get("bus", 0))})
    sensitivity = pd.DataFrame(sensitivity_rows)
    # groups that hold more than one station feature (merged by the same cleaned name within 300 m, never by the attach step)
    _feat = ((df_stations["public_transport"].isin(["station", "platform;station"]) | df_stations["railway"].isin(["station", "halt"]) | df_stations["amenity"].eq("bus_station")) & df_stations["railway"].ne("platform"))
    _nfeat = _feat.groupby(df_stations["physical_station_group"]).sum()
    _multi = _nfeat[_nfeat > 1]
    _gtype = df_stations.groupby("physical_station_group")["station_type"].first()
    multi_feature = (pd.DataFrame({"Mode": _gtype.loc[_multi.index].values, "Station features in group": _multi.values}).groupby(["Mode", "Station features in group"]).size().rename("Groups").reset_index())
    multi_feature = pd.concat([multi_feature, pd.DataFrame([{"Mode": "Total", "Station features in group": "", "Groups": int(len(_multi))}])], ignore_index=True)
    sensitivity_note_before = int(legacy_physical.nunique()); sensitivity_note_row0 = int(sensitivity.iloc[0]["All modes"])
    sensitivity_note_sub_before = int(legacy_counts.get("subway", 0)); sensitivity_note_sub_row0 = int(sensitivity.iloc[0]["subway"])
    df_stations["name_ar_normalized"] = df_stations["name_ar"].apply(normalize_arabic)
    df_stations["name_ar_normalized_source"] = pd.Series("name:ar", index=df_stations.index).where(df_stations["name_ar_normalized"].notna())
    fallback = df_stations["name_ar_normalized"].isna() & df_stations["station_name"].apply(has_arabic)
    df_stations.loc[fallback, "name_ar_normalized"] = df_stations.loc[fallback, "station_name"].apply(normalize_arabic)
    df_stations.loc[fallback, "name_ar_normalized_source"] = "name (Arabic script)"


    # Team box (cairo_conventions.TEAM_BBOX). The raw file itself was fetched with the query box in
    # overpass_query.txt (lat_min 29.75); outside_bbox is checked against the team box.
    SOUTH, NORTH = TEAM_BBOX["lat_min"], TEAM_BBOX["lat_max"]
    WEST, EAST = TEAM_BBOX["lon_min"], TEAM_BBOX["lon_max"]

    lat = pd.to_numeric(
        df_stations["latitude"],
        errors="coerce"
    )

    lon = pd.to_numeric(
        df_stations["longitude"],
        errors="coerce"
    )

    missing_coordinates = lat.isna() | lon.isna()

    valid_coordinates = (
        lat.between(-90, 90)
        & lon.between(-180, 180)
    )

    invalid_coordinates = (
        ~missing_coordinates
        & ~valid_coordinates
    )

    inside_bbox = (
        lat.between(SOUTH, NORTH)
        & lon.between(WEST, EAST)
    )

    outside_bbox = (
        valid_coordinates
        & ~inside_bbox
    )

    coordinate_summary = pd.DataFrame({
        "Validation Check": [
            "Total Station Candidates",
            "Missing Coordinates",
            "Invalid Coordinates",
            "Inside Bounding Box",
            "Outside Bounding Box"
        ],
        "Count": [
            len(df_stations),
            missing_coordinates.sum(),
            invalid_coordinates.sum(),
            (valid_coordinates & inside_bbox).sum(),
            outside_bbox.sum()
        ]
    })

    coordinate_range = pd.DataFrame({
        "Coordinate": ["Latitude", "Longitude"],
        "Minimum": [lat.min(), lon.min()],
        "Maximum": [lat.max(), lon.max()]
    })

    from collections import Counter

    tag_counter = Counter()

    for element in stations:

        tags = element.get("tags", {})

        tag_counter.update(tags.keys())

    tag_summary = pd.DataFrame(
        tag_counter.most_common(),
        columns=["OSM Tag", "Count"]
    )

    tag_summary["Coverage Percentage"] = (
        tag_summary["Count"]
        / len(df_stations) * 100
    )

    tag_value_records = []

    selected_tags = [
        "public_transport",
        "railway",
        "highway",
        "amenity",
        "station"
    ]

    for key in selected_tags:

        values = Counter(
            element.get("tags", {}).get(key)
            for element in stations
            if key in element.get("tags", {})
        )

        for value, count in values.most_common():

            tag_value_records.append({
                "Tag": key,
                "Value": value,
                "Count": count
            })

    tag_value_summary = pd.DataFrame(tag_value_records)

    # Updated project relevance
    TARGET_MODES = {"subway","monorail","bus"}
    def assess_relevance(row):
        if row["railway"] == "construction": return "Needs Review"
        station_type = row["station_type"]
        if set(station_type.split(";")).intersection(TARGET_MODES): return "Target Transport"
        if station_type in ["unknown","rail_unspecified"]: return "Needs Review"
        return "Potentially Out of Scope"
    relevance_initial = df_stations.apply(assess_relevance, axis=1)
    unnamed_target = df_stations["station_name"].isna() & relevance_initial.eq("Target Transport")
    relevance_flags = relevance_initial.mask(unnamed_target, "Needs Review")
    named_in_group = df_stations.groupby("physical_station_group")["station_name"].transform(lambda s: s.notna().any())
    def relevance_reason(i):
        row = df_stations.iloc[i]
        feature = row["public_transport"] if pd.notna(row["public_transport"]) else (row["highway"] if pd.notna(row["highway"]) else row["amenity"])
        if row["railway"] == "construction": return "railway=construction: feature is under construction; confirm status."
        if unnamed_target.iloc[i]:
            extra = " Its physical group contains a named record." if named_in_group.iloc[i] else " Its physical group has no named record."
            return f"No name tag in the source (unnamed {row['station_type']} {feature}). Mode is a target mode but the record cannot be matched by name; review by location.{extra}"
        if relevance_flags.iloc[i] == "Target Transport": return "Mode includes subway, monorail or bus, and the record has a name."
        if relevance_flags.iloc[i] == "Needs Review": return "Mode cannot be determined from the tags (unknown or unspecified rail)."
        return "Mode is not subway, monorail or bus (train, tram, light rail or ferry); outside the project target modes."
    df_stations["relevance_reason"] = [relevance_reason(i) for i in range(len(df_stations))]
    df_stations["relevance_status"] = relevance_flags
    df_stations["is_under_construction"] = construction_flags
    df_stations["needs_name_review"] = df_stations["station_name"].isna()
    relevance_summary = relevance_flags.value_counts().reset_index()
    relevance_summary.columns = ["Relevance Status","Count"]
    relevance_summary["Percentage"] = relevance_summary["Count"] / len(df_stations) * 100
    quality_flags_summary = pd.DataFrame({"Quality Issue":["Construction Records","Records Without Station Names","Unnamed Target Transport Records (moved to Needs Review)","Records Requiring Review (all reasons)"],"Count":[construction_flags.sum(),df_stations["needs_name_review"].sum(),unnamed_target.sum(),relevance_flags.eq("Needs Review").sum()]})

    # Route relations grouped into provisional lines


    def get_line_id(row):
        mode = row["route_type"]
        route_ref = json.loads(row["tags"]).get("ref")
        route_name = normalize_name(row["route_name"])
        if route_ref: return f"{mode}:ref:{route_ref.strip()}"
        if route_name: return f"{mode}:name:{route_name}"
        return f"{mode}:{row['route_id']}"
    df_routes["line_id"] = df_routes.apply(get_line_id, axis=1)
    def direction_label(row):
        if pd.notna(row["from"]) and pd.notna(row["to"]): return f"{row['from']} → {row['to']}"
        for column in ("name_en", "route_name"):
            if pd.notna(row[column]): return str(row[column])
        return None
    df_routes["direction"] = df_routes.apply(direction_label, axis=1)
    df_routes_all = df_routes.copy()
    reject_mask = df_routes["line_id"].isin(REJECTED_LINES)
    df_rejected = df_routes[reject_mask].copy()
    df_rejected["reject_reason"] = df_rejected["line_id"].map(REJECTED_LINES)
    df_routes = df_routes[~reject_mask].reset_index(drop=True)
    line_summary = df_routes.groupby(["line_id","route_type"]).agg(Route_Relations=("route_id","nunique")).reset_index()
    df_memberships = df_station_routes.merge(df_routes[["route_id","line_id","direction"]], on="route_id", how="inner", validate="many_to_one")
    line_lookup = df_memberships.groupby("station_id")["line_id"].agg(combine_unique)
    df_stations["linked_line_ids"] = df_stations["station_id"].map(line_lookup)
    df_memberships = df_memberships.merge(df_stations[["station_id","station_name","physical_station_group"]], on="station_id", how="left", validate="many_to_one")
    df_memberships["legacy_group"] = df_memberships["station_id"].map(legacy_physical.set_axis(df_stations["station_id"]))
    line_station_counts = df_memberships.groupby("line_id").agg(Linked_OSM_Records=("station_id","nunique"), Physical_Groups=("physical_station_group","nunique"), Groups_Before_Fix=("legacy_group","nunique")).reset_index()
    line_station_summary = line_summary.merge(line_station_counts, on="line_id", how="left")
    count_columns = ["Linked_OSM_Records","Physical_Groups","Groups_Before_Fix"]
    line_station_summary[count_columns] = line_station_summary[count_columns].fillna(0).astype(int)
    line_export = line_station_summary.drop(columns=["Groups_Before_Fix"])

    # Link tables: one row per station record and line (directions collapsed), and one row per physical station and line.
    def join_unique(values):
        values = sorted({str(v) for v in values if pd.notna(v)})
        return "; ".join(values) if values else None
    df_station_lines = df_memberships.groupby(["station_id","line_id"], sort=True).agg(
        route_type=("route_type","first"), route_ref=("route_ref","first"), direction=("direction", join_unique),
        route_ids=("route_id", join_unique), member_roles=("member_role", join_unique),
        membership_records=("route_id","size"), physical_station_group=("physical_station_group","first")).reset_index()
    name_counts = df_stations[["station_id","station_name","name_ar_normalized","physical_station_group"]]
    def most_common(series):
        series = series.dropna()
        return series.value_counts().sort_index().sort_values(ascending=False, kind="stable").index[0] if len(series) else None
    physical_names = df_stations.groupby("physical_station_group").agg(physical_station_name=("station_name", most_common), name_ar_normalized=("name_ar_normalized", most_common)).reset_index()
    df_physical_lines = df_memberships.groupby(["physical_station_group","line_id"], sort=True).agg(
        route_type=("route_type","first"), direction=("direction", join_unique), osm_record_count=("station_id","nunique"),
        station_ids=("station_id", join_unique), membership_records=("route_id","size")).reset_index().merge(physical_names, on="physical_station_group", how="left")
    df_physical_lines = df_physical_lines[["physical_station_group","physical_station_name","name_ar_normalized","line_id","route_type","direction","osm_record_count","station_ids","membership_records"]]
    link_counts = pd.DataFrame({"Link table stage": ["Membership records (one per OSM record per route relation / direction)", "Distinct station-line pairs (OSM record + line)", "Distinct physical-station-line pairs"],
        "Rows": [len(df_memberships), len(df_station_lines), len(df_physical_lines)]})
    df_station_routes = df_station_lines   # exported as osm_station_routes.csv

    sub = df_stations[df_stations["station_type"].eq("subway")]
    sub_summary = sub.groupby("physical_station_group").agg(on_line=("linked_line_ids", lambda s: s.notna().any()), construction=("is_under_construction","any")).reset_index()
    subway_breakdown = pd.DataFrame({"Subway physical groups": ["Linked to a metro line (not under construction)", "Under construction", "Not linked to a line, not under construction (loose platforms)", "Total"],
        "Groups": [int((sub_summary.on_line & ~sub_summary.construction).sum()), int(sub_summary.construction.sum()), int((~sub_summary.on_line & ~sub_summary.construction).sum()), len(sub_summary)]})

    # Final output tables and validation
    updated_missing_summary = missing_table(df_stations)
    df_stations_export = df_stations.copy()
    df_stations_export["relevance_status"] = relevance_flags
    df_stations_export["potential_duplicate_name"] = duplicate_names
    df_stations_export["outside_bbox"] = outside_bbox
    df_stations_export = df_stations_export.drop(columns=["potential_duplicate_coordinates"], errors="ignore")
    unmatched = pd.DataFrame(unmatched_route_members, columns=["station_id", "route_id", "member_role"])
    unmatched["reject_reason"] = "Referenced stop/platform was not returned in the saved Overpass response"
    outputs = {
        "osm_stations.csv": df_stations_export,
        "osm_routes.csv": df_routes_all.drop(columns=["direction"]),
        "osm_station_routes.csv": df_station_routes,
        "osm_physical_station_lines.csv": df_physical_lines,
        "osm_line_summary.csv": line_export,
        "osm_duplicate_review.csv": spatial_duplicate_preview,
        "osm_rejected.csv": df_rejected.drop(columns=["direction"]),
        "osm_unresolved_members.csv": unmatched,
        "osm_shared_view.csv": build_shared_view(df_stations_export, df_station_routes),
    }
    destinations = {}
    for name, frame in outputs.items():
        folder = REJECTED_DIR if name in {"osm_rejected.csv", "osm_unresolved_members.csv"} else INTERIM_DIR
        destinations[name] = folder / name
        frame.to_csv(destinations[name], index=False, encoding="utf-8-sig")

    export_manifest = pd.DataFrame([
        {"file": path.relative_to(PROJECT_ROOT).as_posix(),
         "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "rows": len(outputs[name])}
        for name, path in destinations.items()
    ])
    export_manifest.to_csv(REPORTS_DIR / "osm_derived_manifest.csv", index=False, encoding="utf-8-sig")
    export_summary = pd.DataFrame([{"File":name,"Rows":len(frame),"Columns":len(frame.columns)} for name,frame in outputs.items()])
    validation = {"Raw checksum matches reviewed snapshot":hashlib.sha256(RAW_FILE.read_bytes()).hexdigest()==raw_hash_before,
        "Raw elements accounted for":len(stations)+len(routes)==len(elements),"Unique station IDs":df_stations_export["station_id"].is_unique,"Unique route IDs":df_routes["route_id"].is_unique,
        "Valid station links":set(df_station_routes["station_id"]).issubset(df_stations_export["station_id"]),"Valid route links":set(df_memberships["route_id"]).issubset(df_routes["route_id"]),"All line IDs linked":df_station_routes["line_id"].notna().all(),"Link table has one row per station record and line":not df_station_routes.duplicated(["station_id","line_id"]).any(),"Every retained line has at least two physical stations":bool((line_export["Physical_Groups"]>=2).all()),"Flagged lines are absent from provisional summaries":not (set(df_rejected["line_id"]) & (set(df_routes["line_id"]) | set(line_export["line_id"]))),"Every Target Transport record has a name":bool(df_stations_export.loc[df_stations_export["relevance_status"].eq("Target Transport"),"station_name"].notna().all()),"All candidates assigned physical group":df_stations_export["physical_station_group"].notna().all()}
    for name,frame in outputs.items():
        validation[f"{name} round-trip shape"] = pd.read_csv(destinations[name]).shape == frame.shape
    validation_summary = pd.DataFrame([{"Check":key,"Result":"Passed" if value else "Review Required"} for key,value in validation.items()])
    validation_summary.to_csv(REPORTS_DIR / "osm_collection_checks.csv", index=False, encoding="utf-8-sig")
    if not all(validation.values()):
        raise ValueError("OSM source processing checks failed.")

    # Generate source notes and profiling report from this run.
    api_log = LOG_FILE.read_text(encoding="utf-8", errors="replace") if LOG_FILE.exists() else "No log available."
    log_block = "\n".join("    " + line for line in api_log.splitlines())
    query_block = "\n".join("    " + line for line in QUERY_FILE.read_text(encoding="utf-8").splitlines())
    source_notes = f"""# OSM Source Documentation — Revised

## Source and provenance
- Source: OpenStreetMap contributors, ODbL. https://www.openstreetmap.org/copyright
- Endpoint: {API_URL}
- Raw file: {RAW_FILE.name}; elements: {len(elements)}.
- Retrieval time (estimated from original modification time): {retrieved_at}.
- OSM database timestamp (not retrieval time): {osm_timestamp}.
- SHA-256: `{raw_hash_before}`.
- data/raw/MANIFEST.csv records these details for the raw file. osm_derived_manifest.csv inventories the derived CSVs. Original response bytes are unchanged.

## Query and scope
The bounding box is an approximation of Greater Cairo, not administrative boundaries.

{query_block}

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

There are {int(df_stations.public_transport.eq('stop_position').sum())} stop positions. They are intentionally retained as station candidates, not counted as confirmed unique stations.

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
- duplicate_group: greedy deterministic grouping within station_name_core, ordered by station_id; every pair within a group has Haversine distance strictly below {DISTANCE_THRESHOLD} m. Singleton/unmatched records have no duplicate group. Not confirmed duplicates.
- potential_spatial_duplicate: duplicate_group present; potential_duplicate_name: original non-null name repeated; exact-coordinate flag omitted from export because all false in this snapshot (test retained in report).
- Two different "before" numbers: Groups_Before_Fix ({sensitivity_note_before} groups, subway {sensitivity_note_sub_before}) is the v1 method (grouping by normalized_station_name, platform and stop words kept, no attach step). The first row of the sensitivity table ({sensitivity_note_row0}, subway {sensitivity_note_sub_row0}) is the new cleaned name key (station_name_core) without the attach step. The gap between them comes from the name cleaning; the gap between that row and the 100 m row comes from the attach step.
- physical_station_group: records are first merged when they share a duplicate group (same core name, mode string and construction flag). Then every record that is not itself a station feature (platform, stop_position, or a name that differs from the station's) is attached to the nearest station feature (public_transport=station, railway=station/halt or amenity=bus_station) with the same mode string and construction flag within {ATTACH_RADIUS_M} m, nearest pairs first. A merge is skipped if it would join two groups that each already contain a station feature, so the attach step never fuses two groups that each hold a station feature. The first step (same core name within {DISTANCE_THRESHOLD} m) does not check this, so {len(_multi)} groups still hold more than one station feature (table "Physical groups that hold more than one station feature" in the report). physical_group_basis says how each record was grouped. All candidates get a group. Still a provisional count, not an official station inventory.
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
All log timestamps are UTC (ISO-8601). The three 406 lines were first written in local time; they were converted by subtracting {LOCAL_LOG_UTC_OFFSET_HOURS} hours (assumption: Africa/Cairo, UTC+2 in December) and the original local time is kept at the end of each line. What the log proves and does not prove: it records three failed attempts (HTTP 406) on 2026-12-02 and a later 10-record sample test (HTTP 200, 2026-12-03). It has no line for the full download. The raw file itself shows that a full response was obtained (4088 elements, OSM database timestamp {osm_timestamp}), but what was changed between the failed attempts and the successful one, and the exact retrieval time, are not recorded. The retrieval time in MANIFEST.csv is estimated from the raw file modification time. The cause of the 406 errors was not established. The sample test is separate from the original data retrieval. The log lines were written by an earlier version of the script and their wording ("Attempt N failed") does not match the wording in the script that ships ("API attempt N FAILED"), so the log is kept as originally written and not edited. Optional collection functions use a project contact email provided at runtime, timeouts, logging and limited retry; reviewed raw file is never overwritten.

### Actual available log

{log_block}

## References
- https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL
- https://wiki.openstreetmap.org/wiki/Public_transport
- https://www.openstreetmap.org/copyright
"""
    (REPORTS_DIR/"osm_source_notes.md").write_text(source_notes, encoding="utf-8")
    element_summary = df_osm["type"].value_counts().rename_axis("Element Type").reset_index(name="Count")
    element_summary["Percentage"] = element_summary["Count"]/len(elements)*100
    route_type_summary = df_routes_all["route_type"].value_counts().rename_axis("Route Type").reset_index(name="Count")
    route_type_summary["Percentage"] = route_type_summary["Count"]/len(df_routes_all)*100
    attribute_summary = pd.DataFrame([{"Attribute":c,"Available Records":int(df_stations[c].notna().sum())} for c in additional_tags])
    attribute_summary.loc[len(attribute_summary)] = ["has_multiple_names (True)",int(df_stations.has_multiple_names.sum())]
    sections = [
        ("Raw element distribution", element_summary), ("Transport classifications and provisional physical groups (Groups_Before_Fix = v1 method: same normalized_station_name within 300 m, platform and stop words kept, no attach step)", physical_summary),
        ("Route relation distribution (all parsed relations)", route_type_summary),("Line coverage (Groups_Before_Fix = v1 method: same normalized_station_name within 300 m, platform and stop words kept, no attach step)",line_station_summary),("Rejected route relations",df_rejected[["route_id","route_type","route_ref","members_count","reject_reason"]]),("Subway physical groups breakdown",subway_breakdown),("Sensitivity of physical group counts to the attach radius (chosen: 100 m)",sensitivity),("Physical groups that hold more than one station feature",multi_feature),("Direct linking",linking_summary),("Link table row counts",link_counts),
        ("Linking coverage",coverage_summary),("Enhanced source attributes",attribute_summary),("Station missing values — final CSV",missing_table(df_stations_export)),
        ("Route missing values (kept routes)",missing_table(df_routes.drop(columns=["direction"]))),("Duplicate checks (all participating rows)",duplicate_summary),
        ("Spatial duplicate groups (strictly below 300 m)",spatial_duplicate_summary),("Coordinate checks",coordinate_summary),("Coordinate ranges",coordinate_range),
        ("OSM tag frequencies — all keys",tag_summary),("Selected tag values",tag_value_summary),("Relevance",relevance_summary),("Quality flags",quality_flags_summary),
        ("Exports",export_summary),("Final validation",validation_summary)]
    report = f"""# OSM Initial Profiling Report — Revised

- Raw snapshot: {RAW_FILE.name} (never modified)
- Estimated retrieval UTC: {retrieved_at}
- OSM database timestamp: {osm_timestamp}
- SHA-256: `{raw_hash_before}`
- Raw elements: {len(elements)}; station candidates: {len(df_stations_export)}; route relations parsed and exported: {len(df_routes_all)}, represented in provisional line summaries: {len(df_routes)}, flagged for absent links: {len(df_rejected)}; membership records: {len(df_memberships)}.
- Provisional physical groups (all modes): {df_stations.physical_station_group.nunique()}; line groups: {df_routes.line_id.nunique()}.
- Stop positions: {df_stations.public_transport.eq('stop_position').sum()}; records removed: 0.

Station candidates are not confirmed unique stations. The report uses the reviewed snapshot and final exported schemas, not a fresh API download. Percentages are on the relevant table denominator; missing derived groups/links and optional tags have different meanings from missing names. Coordinate ranges below are rounded to two decimals in the table; source CSV retains full precision.

"""
    for heading, frame in sections:
        report += f"## {heading}\n\n{markdown_table(frame)}\n\n"
    report += """## Interpretation and next-stage handover

- Arabic and English names are often missing; use source-aware cross-source matching, retaining originals and provenance. Use alternative name lists and GTFS identifiers as evidence, not assumed equivalences.
- Exact repeated names are not confirmed duplicates. The 300 m grouping is a deterministic preliminary screen, not an official station inventory. No records are removed.
- Physical groups now merge platforms, stop positions and differently written names of one place into one group, but they are still a provisional count: a real station with no station feature may be split, and nearby bus stops may be merged. Review ambiguous cases and unnamed records; use name_ar_normalized and distance for cross-source candidates.
- Route variants are preserved; line counts are coverage estimates, not official totals. Bus 990 is present in the route export, with an entry in osm_rejected.csv documenting the lack of linked stops. A station group can occur on more than one line.
- Coordinates are checked against the approximate team bounding box, not exact administrative boundaries; non-node centers are approximate.
- Construction and unknown modes require review; out-of-scope classifications and missing names remain in the data. MiniMetro needs scope review.
- Keep OSM IDs, raw checksum, and membership tables during cleaning and matching. name_ar_normalized is provided for matching; final integration and verified physical station counts remain downstream work.

© OpenStreetMap contributors — ODbL. https://www.openstreetmap.org/copyright
"""
    (REPORTS_DIR/"osm_profiling_report.md").write_text(report, encoding="utf-8")
    print(export_summary.to_string(index=False))
    print(validation_summary.to_string(index=False))
    print("osm_source_notes.md and osm_profiling_report.md saved successfully.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--sample-test", action="store_true", help="Optional 10-record test; no raw file changes.")
    group.add_argument("--download-new", action="store_true", help="Optional separate dated snapshot; never replaces the reviewed raw file.")
    args = parser.parse_args()
    if args.sample_test or args.download_new:
        fetch_new_snapshot(getpass("Authorized project contact email: ").strip(), sample=args.sample_test)
    else:
        main()
