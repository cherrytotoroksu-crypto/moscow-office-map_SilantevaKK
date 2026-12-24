"""Audit map coordinates and territorial joins without changing source records."""
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from recompute_geo import _load_layer, _point_in_feature

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "outputs" / "geography_audit"
FIELDS = ("zone", "submarket", "bizFormed", "bizForming")
MOSCOW_CENTRE = (55.755819, 37.617644)


def distance(a, b):
    return math.hypot((a[0] - b[0]) * 111000,
                      (a[1] - b[1]) * 111000 * math.cos(math.radians(a[0])))


def point(row):
    lat, lng = row.get("latitude"), row.get("longitude")
    if isinstance(lat, bool) or isinstance(lng, bool):
        return None
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(lat) or not math.isfinite(lng) or abs(lat) > 90 or abs(lng) > 180:
        return None
    return lat, lng


def effective_point(row, anchors):
    p = point(row)
    anchor = anchors.get(str(row.get("canonical_project_id")))
    subid = str(row.get("subid")).zfill(2)
    if anchor and subid in anchor["subids"]:
        previous = anchor.get("previous", [])
        if p is None or any(abs(p[0] - a[0]) < 0.000001 and
                            abs(p[1] - a[1]) < 0.000001
                            for a in previous + [[anchor["lat"], anchor["lng"]]]):
            return (anchor["lat"], anchor["lng"]), anchor
    return p, None


def territories(p):
    if not p:
        return {}
    lat, lng = p
    result = {}
    for field in FIELDS:
        result[field] = next((name for x1, y1, x2, y2, polys, name in _load_layer(field)
                              if _point_in_feature(lng, lat, x1, y1, x2, y2, polys)), "")
    return result


def audit_records(records, label):
    anchors = json.loads((DATA / "project_geo_anchors.json").read_text(encoding="utf-8"))
    points = defaultdict(set)
    def identity(r):
        if label == "layer_records":
            return (str(r.get("canonical_project_id")), r.get("canonical_building_id"),
                    r.get("entity_grain"), r.get("subid"))
        return (str(r.get("canonical_project_id")), str(r.get("subid")))
    pairs = Counter(identity(r) for r in records if r.get("canonical_project_id") is not None)
    for r in records:
        p, _ = effective_point(r, anchors)
        if p:
            points[tuple(round(x, 6) for x in p)].add(str(r.get("canonical_project_id")))
    rows = []
    counts = Counter()
    for r in records:
        pid, subid = str(r.get("canonical_project_id")), str(r.get("subid")).zfill(2)
        raw = point(r)
        p, anchor = effective_point(r, anchors)
        issues = []
        if not p:
            issues.append("missing_or_invalid")
        else:
            if distance(p, MOSCOW_CENTRE) < 20:
                issues.append("moscow_centre_placeholder")
            if not (55.0 <= p[0] <= 56.3 and 36.5 <= p[1] <= 38.8):
                issues.append("outside_moscow_region_review")
            if len(points[tuple(round(x, 6) for x in p)]) > 1:
                issues.append("shared_between_projects")
        if r.get("canonical_project_id") is not None and pairs[identity(r)] > 1:
            issues.append("duplicate_identity")
        geo = territories(p)
        stored = {"zone": r.get("geo_zone", r.get("zone")),
                  "submarket": r.get("geo_submarket", r.get("submarket")),
                  "bizFormed": r.get("geo_bizFormed", r.get("bizFormed")),
                  "bizForming": r.get("geo_bizForming", r.get("bizForming"))}
        for field in FIELDS:
            if p and geo.get(field) and not stored.get(field):
                issues.append("missing_" + field)
            elif p and stored.get(field) and geo.get(field) and stored[field] != geo[field]:
                issues.append("different_" + field)
            elif p and stored.get(field) and not geo.get(field):
                issues.append("outside_polygon_" + field)
        if anchor:
            issues.append("project_anchor_approximate")
        counts.update(issues)
        rows.append({"project_id": pid if r.get("canonical_project_id") is not None else "",
                     "subid": subid if r.get("subid") is not None else "",
                     "name": r.get("name") or r.get("raw_name"),
                     "address": r.get("address"), "lat": p[0] if p else "",
                     "lng": p[1] if p else "", "raw_lat": raw[0] if raw else "",
                     "raw_lng": raw[1] if raw else "", "coordinate_status": r.get("coordinates_status"),
                     "anchor_source": anchor["source"] if anchor else "",
                     "issues": "; ".join(issues),
                     **{"stored_" + k: stored.get(k) or "" for k in FIELDS},
                     **{"polygon_" + k: geo.get(k, "") for k in FIELDS}})
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / (label + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    review = [r for r in rows if any(issue and issue not in
              ("shared_between_projects", "project_anchor_approximate")
              for issue in r["issues"].split("; "))]
    with (OUT / (label + "_review.csv")).open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(review)
    summary = {"records": len(rows), "projects": len({r["project_id"] for r in rows if r["project_id"]}),
               "unidentified_records": sum(not r["project_id"] for r in rows),
               "review_records": len(review), "issues": dict(counts),
               "note": "Classifier coordinates include applicable anchors. Layer coordinates are audited as stored. Shared points and polygon differences do not by themselves prove errors. Building footprints are not verified."}
    return summary


def audit():
    classifier = json.loads((DATA / "site_unified_classifier.json").read_text(encoding="utf-8"))["records"]
    layer = json.loads((DATA / "all_projects_layer.json").read_text(encoding="utf-8"))
    summary = {"classifier": audit_records(classifier, "records"),
               "layer": audit_records(layer, "layer_records")}
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=True, indent=2))
