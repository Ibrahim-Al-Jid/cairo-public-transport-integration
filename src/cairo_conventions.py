"""Shared conventions for the Cairo Public Transport project (Data Wrangling, Project 5).

It defines: the team bounding box, the line-id mapping, one Arabic normalization,
one English normalization, the match key and the shared column list.
No third-party packages are needed.
"""
import re
import unicodedata
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((PROJECT_ROOT / "config.yaml").read_text(encoding="utf-8"))

# An approximate screening window. The Overpass snapshot has its own query boundary.
TEAM_BBOX = CONFIG["validation"]["cairo_bbox"]
CSV_ENCODING = "utf-8-sig"
SHARED_COORDINATE_TYPES = {"lat": "Float64", "lon": "Float64"}


def has_arabic_letter(value):
    return any(unicodedata.name(char, "").startswith("ARABIC LETTER") for char in value)


def standardize_shared_view(frame):
    """Use nullable strings and decimal degrees, serialized with empty CSV cells."""
    return frame.astype({column: SHARED_COORDINATE_TYPES.get(column, "string")
                         for column in SHARED_COLUMNS})


def in_team_bbox(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return False
    b = TEAM_BBOX
    return b["lat_min"] <= lat <= b["lat_max"] and b["lon_min"] <= lon <= b["lon_max"]


# Metro lines use shared display labels. Other observed OSM lines retain their
# mode-qualified source ID, and unreported line memberships remain null.
def shared_line_from_osm(line_id):
    return line_from_osm_line_id(line_id) or line_id


_SUBWAY_ID = re.compile(r"^subway:ref:(\d+)$")
_LINE_NAME = re.compile(r"^\s*line\s*(\d+)\s*$", re.IGNORECASE)


def line_from_osm_line_id(line_id):
    """'subway:ref:2' -> 'Line 2'. Anything else (monorail, bus, ...) -> None."""
    if line_id is None:
        return None
    m = _SUBWAY_ID.match(str(line_id).strip())
    return f"Line {int(m.group(1))}" if m else None


def line_from_name(name):
    """'Line 2' / 'line 2' -> 'Line 2'. Anything else -> None."""
    if name is None:
        return None
    m = _LINE_NAME.match(str(name))
    return f"Line {int(m.group(1))}" if m else None


# 3. Arabic normalization (matching only, the original text is never changed).
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_TASHKEEL_TATWEEL = re.compile("[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
_AR_MAP = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",      # alef forms -> ا
    "ى": "ي", "ی": "ي", "ئ": "ي",                 # alef maksura / farsi yeh / yeh-hamza -> ي
    "ؤ": "و",                                      # waw-hamza -> و
    "ة": "ه",                                      # taa marbuta -> ه
    "ک": "ك", "ھ": "ه",                            # farsi kaf / heh -> Arabic forms
    "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
    "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
})
_PUNCT = re.compile(r"[^\w\s]|_", re.UNICODE)
# Leading words that describe the feature, not the place. Compared after the letter
# mapping above, so "محطة" is written "محطه" here. Stripped ONLY at the start of the
# name; if nothing would be left, the name is kept as it is.
_PREFIX_WORDS = ("محطه", "مترو")


def normalize_arabic(value):
    """NFKC, remove invisible marks, tashkeel and tatweel, unify alef/yeh/waw-hamza/taa marbuta
    and Arabic-Indic digits, drop punctuation, collapse spaces, then strip a leading
    "محطة" and/or "مترو". Returns None when there is no text."""
    if value is None:
        return None
    text = str(value)
    if text.strip().lower() in ("", "nan", "<na>", "none"):
        return None
    text = unicodedata.normalize("NFKC", text)
    text = _INVISIBLE.sub("", text)
    text = _TASHKEEL_TATWEEL.sub("", text).translate(_AR_MAP).casefold()
    text = _PUNCT.sub(" ", text)
    words = text.split()
    if not words:
        return None
    start = 0
    while start < len(words) - 1 and words[start] in _PREFIX_WORDS:
        start += 1
    return " ".join(words[start:])


def normalize_english(value):
    """casefold, drop apostrophes and punctuation, drop the words metro/station,
    el -> al, rod -> road, collapse spaces. Returns None when empty."""
    if value is None:
        return None
    text = str(value)
    if text.strip().lower() in ("", "nan", "<na>", "none"):
        return None
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"['’]", "", text)
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\b(?:metro|station)\b", " ", text)
    text = re.sub(r"\bel\b", "al", text)
    text = re.sub(r"\brod\b", "road", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


# 4. Match key: shared line name + normalized Arabic name.
def make_match_key(line, name_ar_normalized):
    if not line or not name_ar_normalized:
        return None
    return f"{line}|{name_ar_normalized}"


# Shared columns, same names and same order in both shared-view CSVs.
SHARED_COLUMNS = [
    "source", "source_record_id", "name_ar", "name_en",
    "name_ar_normalized", "name_en_normalized",
    "line", "lat", "lon", "match_key", "review_flag",
]
