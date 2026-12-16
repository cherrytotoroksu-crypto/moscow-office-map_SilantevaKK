"""Audit identity and data completeness of the public building registry."""
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8-sig"))


def audit():
    rows = read("site_unified_classifier.json")["records"]
    q4 = read("buildings_202612.json")
    snapshots = {(str(r.get("canonical_project_id")), str(r.get("subid"))): r
                 for r in q4 if not r.get("identity_review")}
    fields = ("address", "cls", "gba", "gla", "latitude", "longitude",
              "commission_year", "developer", "status")
    counts = Counter()
    pairs = Counter()
    results = []
    for row in rows:
        pid, sub = row.get("canonical_project_id"), row.get("subid")
        key = (str(pid), str(sub))
        issues = []
        if not pid or not sub:
            issues.append("identity_unresolved")
        else:
            pairs[key] += 1
        missing = [field for field in fields if row.get(field) in (None, "")]
        counts.update(missing)
        lat, lon = row.get("latitude"), row.get("longitude")
        if lat is not None and lon is not None:
            try:
                if not (55.0 <= float(lat) <= 56.2 and 36.5 <= float(lon) <= 38.3):
                    issues.append("coordinates_outside_moscow_region")
            except (TypeError, ValueError):
                issues.append("invalid_coordinates")
        try:
            if row.get("gba") and row.get("gla") and float(row["gla"]) > float(row["gba"]):
                issues.append("gla_exceeds_gba_check_scope")
        except (TypeError, ValueError):
            issues.append("invalid_area")
        snapshot = snapshots.get(key) if pid and sub else None
        if snapshot:
            for field in ("address", "cls", "gba", "gla", "developer", "status"):
                if field in (row.get("reviewed_fields") or []):
                    continue
                if snapshot.get(field) not in (None, "") and row.get(field) != snapshot[field]:
                    issues.append("q4_mismatch_" + field)
        results.append({
            "building_id": row.get("canonical_building_id"),
            "project": row.get("project_name"), "building": row.get("name"),
            "source": row.get("data_source"), "source_date": row.get("data_as_of"),
            "snapshot_status": row.get("snapshot_status"),
            "missing_fields": missing, "issues": issues,
            "reviewed_fields": row.get("reviewed_fields", []),
            "review_sources": row.get("review_sources", []),
            "review_reason": row.get("review_reason"),
            "needs_review": bool(row.get("needs_review") or issues),
        })
    q4_keys = set(snapshots)
    q4_rows = [r for r in rows if (str(r.get("canonical_project_id")), str(r.get("subid"))) in q4_keys]
    q4_unreviewed = [
        {"building_id": r.get("canonical_building_id"), "name": r.get("name")}
        for r in q4_rows if not r.get("reviewed_fields")
    ]
    duplicates = [":".join(key) for key, n in pairs.items() if n > 1]
    return {
        "scope": "Internal consistency only. Independent source verification is not implied.",
        "summary": {
            "records": len(rows), "identified_buildings": len(pairs),
            "source_reviewed_records": sum(bool(r.get("reviewed_fields")) for r in rows),
            "q4_matched_records": len(q4_rows),
            "q4_records_with_source_review": len(q4_rows) - len(q4_unreviewed),
            "projects": len({key[0] for key in pairs}),
            "duplicate_keys": duplicates,
            "missing_fields": dict(counts),
            "issue_counts": dict(Counter(issue for r in results for issue in r["issues"])),
            "q4_snapshot_status": dict(Counter(r.get("snapshot_status") or "Нет статуса" for r in q4)),
        },
        "q4_without_source_review": q4_unreviewed,
        "records": results,
    }


if __name__ == "__main__":
    report = audit()
    target = ROOT / "outputs" / "site_building_audit.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))
