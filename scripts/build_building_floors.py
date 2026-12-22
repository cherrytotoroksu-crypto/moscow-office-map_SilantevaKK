"""Build a public floor-count lookup using conservative, unique building matches."""
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8-sig"))


def name_key(value):
    return re.sub(r"[^a-zа-я0-9]+", "", str(value or "").lower().replace("ё", "е"))



def distance(a, b):
    try:
        lat, lon = float(a["latitude"]), float(a["longitude"])
        lat2, lon2 = float(b["lat"]), float(b["lng"])
        if not (55 < lat < 57 and 36 < lon < 39 and 55 < lat2 < 57 and 36 < lon2 < 39):
            return math.inf
        return math.hypot((lat - lat2) * 111320, (lon - lon2) * 111320 * math.cos(math.radians(lat)))
    except (KeyError, TypeError, ValueError):
        return math.inf


def build():
    buildings = load("site_unified_classifier.json")["records"]
    sources = load("mosprimeoffice_bc_2026-09-23.json")["items"]
    by_name = {}
    for s in sources:
        if (re.fullmatch(r"[1-9][0-9]{0,2}", str(s.get("floors") or ""))
                and str(s.get("source_url") or "").startswith("https://mosprimeoffice.ru/")):
            by_name.setdefault(name_key(s.get("name")), []).append(s)
    candidates = {}
    for building in buildings:
        names = {name_key(building.get(k)) for k in ("name", "canonical_name", "tower_label")} - {""}
        hits = [s for name in names if name for s in by_name.get(name, [])
                if distance(building, s) <= 80]
        # These source counts conflict with the corpus-level record or refer
        # to a different part of the complex. Await a separate review.
        if building["canonical_building_id"] in {"115:01", "231:01"}:
            hits = []
        candidates[building["canonical_building_id"]] = hits
    usage = {}
    for hits in candidates.values():
        if len(hits) == 1:
            url = hits[0]["source_url"]
            usage[url] = usage.get(url, 0) + 1
    result = {}
    for key, hits in candidates.items():
        if len(hits) == 1 and usage[hits[0]["source_url"]] == 1:
            s = hits[0]
            result[key] = {"floors": int(s["floors"]), "source": s["source_url"]}
    # Explicit, source-reviewed corpus records take precedence over name matching.
    project_ids = {str(b.get("canonical_project_id")) for b in buildings}
    for key, record in load("building_floors_reviewed.json").items():
        sections = record.get("sections")
        valid = (isinstance(sections, list) and bool(sections)
                 and all(type(n) is int and n > 0 for n in sections)) if sections is not None else (
                     type(record.get("floors")) is int and record["floors"] > 0)
        known_key = key in candidates or (key.startswith("project:") and key[8:] in project_ids)
        if not known_key or not valid or not str(record.get("source") or "").startswith("https://"):
            raise ValueError(f"Invalid reviewed record: {key}")
        result[key] = record
    return dict(sorted(result.items()))


if __name__ == "__main__":
    result = build()
    (DATA / "building_floors.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Floor counts: {len(result)}")
