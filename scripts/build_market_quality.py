"""Build a read-only quality report and comparable quarter summaries."""
import argparse
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import audit_classifier_dates
import audit_classifier_ids
import audit_project_areas
from classifier_project_identity import PROJECT_ALIASES
from recompute_geo import compute_geo

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8-sig"))


def identity(row):
    pid, sub = row.get("canonical_project_id"), row.get("subid")
    if pid is None or sub is None or not str(pid).strip() or not str(sub).strip():
        return None
    pid = str(pid).strip()
    return PROJECT_ALIASES.get(pid, pid), str(sub).strip().zfill(2)


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def lot_identity(value):
    """Use the same case-insensitive lot IDs as the snapshot history."""
    return str(value).strip().casefold() if value is not None else ""


def summarize(buildings, buckets):
    """Keep unknown prices out of both sides of the weighted average."""
    by_name = {}
    ambiguous = set()
    for building in buildings:
        name = building.get("name")
        if name in by_name:
            ambiguous.add(name)
        by_name[name] = building
    projects, classes, ids = {}, {}, {}
    id_counts = Counter()
    status_counts = Counter()
    totals = dict(lots=0, area=0, priced_area=0, value=0, unlinked_lots=0)

    def add(group, lot):
        group["lots"] += 1
        area, value = lot.get("area"), lot.get("total")
        if positive(area):
            group["area"] += area
            if positive(value):
                group["priced_area"] += area
                group["value"] += value

    def empty():
        return dict(lots=0, area=0, priced_area=0, value=0)

    for name, lots in buckets.items():
        building = by_name.get(name)
        pair = identity(building) if building and name not in ambiguous else None
        for lot in lots:
            if not pair:
                totals["unlinked_lots"] += 1
                continue
            lp = identity(lot)
            if lp and lp != pair:
                totals["unlinked_lots"] += 1
                continue
            add(totals, lot)
            status_counts[str(lot.get("status") or "Статус не указан")] += 1
            project = projects.setdefault(pair[0], dict(empty(), name=building.get("project_name") or building.get("name")))
            add(project, lot)
            cls = str(building.get("cls") or "Не указан")
            add(classes.setdefault(cls, empty()), lot)
            lid = lot_identity(lot.get("lot_id"))
            if lid:
                key = (*pair, lid)
                id_counts[key] += 1
                ids[key] = lot
    ids = {key: lot for key, lot in ids.items() if id_counts[key] == 1}
    for group in [totals, *projects.values(), *classes.values()]:
        group["weighted_price"] = group["value"] / group["priced_area"] if group["priced_area"] else None
    totals["unique_identified_lots"] = len(ids)
    totals["status_counts"] = dict(status_counts)
    totals["duplicate_id_rows"] = sum(n for n in id_counts.values() if n > 1)
    totals["projects"] = len(projects)
    totals["buildings"] = len({identity(b) for b in buildings if identity(b)})
    return dict(totals=totals, projects=projects, classes=classes), ids


def compare_quarters(old_buildings, old_lots, new_buildings, new_lots):
    old, old_ids = summarize(old_buildings, old_lots)
    new, new_ids = summarize(new_buildings, new_lots)
    common = old_ids.keys() & new_ids.keys()
    price_pairs = [(old_ids[k].get("price"), new_ids[k].get("price")) for k in common]
    price_pairs = [(a, b) for a, b in price_pairs if positive(a) and positive(b)]
    return {
        "Q3": old, "Q4": new,
        "matching": {
            "exact_id_matches": len(common),
            "priced_matches": len(price_pairs),
            "price_changed": sum(not math.isclose(a, b, rel_tol=1e-6) for a, b in price_pairs),
            "note": "Сопоставление только по уникальным ID внутри корпуса. Отсутствие строки не означает продажу.",
        },
    }


def lot_findings(buildings, buckets, quarter):
    """Report problems per building without exposing individual lot payloads."""
    by_name = defaultdict(list)
    for building in buildings:
        by_name[building.get("name")].append(building)
    findings = []
    for name, lots in buckets.items():
        candidates = by_name.get(name, [])
        pair = identity(candidates[0]) if len(candidates) == 1 else None
        counts = Counter()
        seen = Counter()
        for lot in lots:
            area, total, price = lot.get("area"), lot.get("total"), lot.get("price")
            if not positive(area):
                counts["lot_area_missing"] += 1
            if not positive(total):
                counts["lot_total_missing"] += 1
            if positive(area) and positive(total) and positive(price):
                expected = total / area
                if abs(price - expected) > max(1, expected * .01):
                    counts["lot_price_inconsistent"] += 1
            lid = lot_identity(lot.get("lot_id"))
            if lid:
                seen[lid] += 1
            elif quarter == "Q4":
                counts["lot_id_missing"] += 1
        counts["lot_duplicate_id"] = sum(n - 1 for n in seen.values() if n > 1)
        for kind, count in counts.items():
            if count:
                findings.append(dict(project_id=pair[0] if pair else None, subid=pair[1] if pair else None,
                                     name=name, kind=quarter + ":" + kind, count=count,
                                     severity="error" if kind == "lot_duplicate_id" else "review"))
    return findings


def geo_findings(records):
    findings = []
    for row in records:
        pair = identity(row)
        lat, lng = row.get("latitude"), row.get("longitude")
        if not pair:
            continue
        base = dict(project_id=pair[0], subid=pair[1], name=row.get("name"))
        if str(row.get("cls") or "").strip().casefold() in {"prime", "прайм", "lux", "люкс", "premium", "премиум"}:
            findings.append(dict(base, kind="class_requires_approval", severity="review"))
        if lat is None and lng is None:
            findings.append(dict(base, kind="coordinates_missing", severity="review"))
            continue
        if (type(lat) not in (int, float) or type(lng) not in (int, float)
                or not math.isfinite(lat) or not math.isfinite(lng)
                or not 55.3 <= lat <= 56.2 or not 36.8 <= lng <= 38.2):
            findings.append(dict(base, kind="coordinates_outside_check", severity="error"))
            continue
        geo = compute_geo(lat, lng)
        for field, layer in (("geo_bizFormed", "bizFormed"), ("geo_bizForming", "bizForming")):
            # Missing district values are normal outside the district polygons.
            if row.get(field) and row[field] != geo[layer]:
                findings.append(dict(base, kind=field + "_mismatch", severity="review"))
            elif geo[layer] and not row.get(field):
                findings.append(dict(base, kind=field + "_missing", severity="review"))
    return findings


def history_health(manifest, health=None):
    if health and health.get("finished"):
        targets = [{k: t.get(k) for k in ("target", "project", "corpus", "site", "status", "count", "reason", "identity_issues")}
                   for t in health.get("targets", [])]
        return dict(state="available", last_run=health.get("started") or health["finished"],
                    counts=health.get("counts") or {}, coverage=health.get("coverage"),
                    published=health.get("published", False), targets=targets)
    run = manifest.get("last_run")
    if not run:
        return dict(state="no_runs", last_run=None, counts={}, coverage=None, targets=[])
    targets = []
    started = str(run.get("started") or "")
    if len(started) >= 7 and started[:4].isdigit() and started[4] == "-" and started[5:7].isdigit():
        path = DATA / "lot_history" / "runs" / (started[:7] + ".json")
        if path.exists():
            runs = json.loads(path.read_text(encoding="utf-8-sig"))
            entry = next((r for r in reversed(runs) if r.get("key") == run.get("key")), {})
            targets = [{k: t.get(k) for k in ("target", "project", "corpus", "site", "status", "count", "reason")}
                       for t in entry.get("attempts", [])]
    return dict(state="available", last_run=run.get("started") or run.get("key"),
                counts=run.get("counts") or {}, coverage=run.get("coverage"), published=True, targets=targets)


def build():
    site = load("site_unified_classifier.json")["records"]
    layer = load("all_projects_layer.json")
    ids = audit_classifier_ids.audit()
    areas = audit_project_areas.reconcile(site)
    findings = geo_findings(site)
    names = {identity(r): r.get("name") for r in site if identity(r)}
    for issue in ids["issues"]:
        key = issue.get("key")
        pair = key if isinstance(key, (list, tuple)) and len(key) == 2 else (None, None)
        findings.append(dict(project_id=pair[0], subid=pair[1], name=issue.get("name") or names.get(tuple(pair)),
                             kind=issue["kind"], severity="review" if issue["kind"].startswith("link_") else "error"))
    for project in areas["projects"]:
        for kind in project["issues"]:
            prefix = kind.split(":", 1)[0]
            findings.append(dict(project_id=project["project_id"], subid=prefix if prefix.isdigit() else None,
                                 name=" / ".join(project["names"]), kind=kind,
                                 severity="review" if any(s in kind for s in ("incomplete", "ambiguous", ":difference")) else "error"))
    for rows, classifier in ((site, True), (layer, False)):
        for issue in audit_classifier_dates.audit(rows, classifier)["issues"]:
            findings.append(dict(project_id=None, subid=None, name=issue.get("key"),
                                 kind=issue["issue"], severity="error"))
    q3b, q3l = load("buildings_202609.json"), load("lots_202609.json")
    q4b, q4l = load("buildings_202612.json"), load("lots_202612.json")
    findings.extend(lot_findings(q3b, q3l, "Q3"))
    findings.extend(lot_findings(q4b, q4l, "Q4"))
    comparison = compare_quarters(q3b, q3l, q4b, q4l)
    health_path = DATA / "parser_health.json"
    health = load("parser_health.json") if health_path.exists() else None
    return dict(version=1, generated_at=datetime.now(timezone.utc).isoformat(),
                counts=dict(Counter(f["severity"] for f in findings)),
                issue_counts=dict(Counter(f["kind"] for f in findings)),
                identity_counts=ids["counts"], findings=findings,
                history=history_health(load("lot_history/index.json"), health),
                comparison=comparison,
                notes=[
                    "Площади проекта и корпусов сравниваются только при сопоставимом охвате.",
                    "Q4 содержит ранее наблюдавшиеся и недатированные строки. Итоги описывают состав среза.",
                    "Средневзвешенная цена рассчитана по площади только строк с положительной полной ценой.",
                ])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DATA / "market_quality.json")
    args = parser.parse_args()
    report = build()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n",
                           encoding="utf-8")
    print("Quality report:", dict(report["counts"]), "history:", report["history"]["state"])


if __name__ == "__main__":
    main()
