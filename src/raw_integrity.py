"""Read and verify the shared Phase 1 manifest."""
import csv
import hashlib

from .cairo_conventions import CSV_ENCODING, PROJECT_ROOT

MANIFEST_FILE = PROJECT_ROOT / "data/raw/MANIFEST.csv"


def manifest_key(raw_file, manifest_file):
    return raw_file.relative_to(manifest_file.parent).as_posix()


def read_manifest(manifest_file=MANIFEST_FILE):
    with manifest_file.open(encoding=CSV_ENCODING, newline="") as handle:
        return list(csv.DictReader(handle))


def verify_raw_file(raw_file, manifest_file=MANIFEST_FILE):
    key = manifest_key(raw_file, manifest_file)
    rows = [row for row in read_manifest(manifest_file) if row["file"] == key]
    if len(rows) != 1:
        raise ValueError(f"Expected one manifest entry for {key}.")
    digest = hashlib.sha256(raw_file.read_bytes()).hexdigest()
    if digest != rows[0]["sha256"]:
        raise ValueError(f"Raw SHA-256 mismatch for {key}.")
    return rows[0]
