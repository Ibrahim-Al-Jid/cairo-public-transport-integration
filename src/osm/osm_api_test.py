"""Run Afnan's ten-record Overpass sample through the shared collector."""
from getpass import getpass

from .osm_collection import fetch_new_snapshot


if __name__ == "__main__":
    fetch_new_snapshot(getpass("Authorized project contact email: ").strip(), sample=True)
