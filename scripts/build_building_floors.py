"""Publish reviewed floor counts with their sources."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8-sig"))


def build():
    buildings = load("site_unified_classifier.json")["records"]
    building_ids = {b["canonical_building_id"] for b in buildings}
    project_ids = {str(b.get("canonical_project_id")) for b in buildings}
    result = {}
    # Name matches and third-party catalogs are research leads only.
    # Publish records after review of the source and building identity.
    for key, record in load("building_floors_reviewed.json").items():
        sections = record.get("sections")
        valid = (isinstance(sections, list) and bool(sections)
                 and all(type(n) is int and n > 0 for n in sections)) if sections is not None else (
                     type(record.get("floors")) is int and record["floors"] > 0)
        known_key = key in building_ids or (key.startswith("project:") and key[8:] in project_ids)
        if not known_key or not valid or not str(record.get("source") or "").startswith("https://"):
            raise ValueError(f"Invalid reviewed record: {key}")
        result[key] = record
    return dict(sorted(result.items()))


if __name__ == "__main__":
    result = build()
    (DATA / "building_floors.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Floor counts: {len(result)}")
