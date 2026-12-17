"""Reconcile like-for-like building and project areas without double counting."""
import json
import csv
import math
import re
from collections import defaultdict, Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {"gba": "project_total_area", "gla": "project_gla",
          "office_area": "project_office_area"}


def area(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value > 0 else None


def label(value):
    return re.sub(r"[^\w]+", "", str(value or "").casefold().replace("ё", "е"))


def reconcile(records):
    groups = defaultdict(list)
    unlinked = []
    for row in records:
        pid, sub = row.get("canonical_project_id"), row.get("subid")
        if not pid or not sub:
            unlinked.append({"name": row.get("name"), "reason": "missing_identity"})
            continue
        groups[str(pid)].append(row)
    projects = []
    for pid, rows in sorted(groups.items()):
        by_sub = defaultdict(list)
        for row in rows:
            by_sub[str(row["subid"]).zfill(2)].append(row)
        result = {"project_id": pid, "names": sorted({r.get("project_name") or r.get("name") or "" for r in rows}),
                  "building_count": len(by_sub), "fields": {}, "issues": []}
        # A project-named row alongside named towers may be an aggregate.
        # Keep it visible but exclude it from the building sum until reviewed.
        ambiguous = {sub for sub, members in by_sub.items() if len(by_sub) > 1 and any(
            r.get("entity_grain") == "project" or
            (label(r.get("name")) and label(r.get("name")) == label(r.get("project_name"))
             and not r.get("tower_label")) for r in members)}
        result["scope_ambiguous_subids"] = sorted(ambiguous)
        if ambiguous:
            result["issues"].append("project_or_building_scope_ambiguous")
        for field, total_field in FIELDS.items():
            buildings = {}
            conflicts = {}
            for sub, members in sorted(by_sub.items()):
                if sub in ambiguous:
                    buildings[sub] = None
                    continue
                values = sorted({v for r in members if (v := area(r.get(field))) is not None})
                for r in members:
                    source_values = (r.get("source_field_conflicts") or {}).get(field, [])
                    values = sorted(set(values) | {v for x in source_values if (v := area(x)) is not None})
                if len(values) > 1:
                    conflicts[sub] = values
                buildings[sub] = values[0] if len(values) == 1 else None
            # Identical areas on different subids may be a repeated project total.
            # Exclude them until their scope is established.
            repeated = {v: [sub for sub, value in buildings.items() if value == v]
                        for v in set(buildings.values()) if v is not None}
            repeated = {v: subs for v, subs in repeated.items() if len(subs) > 1}
            for value, subs in repeated.items():
                for sub in subs:
                    buildings[sub] = None
                result["issues"].append(field + ":repeated_area_scope")
            totals = sorted({v for r in rows if (v := area(r.get(total_field))) is not None})
            present = [v for v in buildings.values() if v is not None]
            complete = len(present) == len(buildings)
            subtotal = sum(present) if present else None
            total = totals[0] if len(totals) == 1 else None
            delta = subtotal - total if complete and subtotal is not None and total is not None else None
            info = {"building_values": buildings, "known_sum": subtotal, "complete": complete,
                    "project_values": totals, "building_conflicts": conflicts,
                    "repeated_areas": repeated,
                    "difference": delta, "comparison": "scope_check_required"}
            if not complete:
                result["issues"].append(field + ":incomplete")
            if conflicts:
                result["issues"].append(field + ":building_conflict")
            if len(totals) > 1:
                result["issues"].append(total_field + ":project_conflict")
            if delta is not None and abs(delta) > max(1, abs(total) * .001):
                result["issues"].append(field + ":difference")
            result["fields"][field] = info
        for sub, members in by_sub.items():
            for r in members:
                if r.get("source_field_conflicts"):
                    result["issues"].append(f"{sub}:source_field_conflicts")
                if area(r.get("gba")) and area(r.get("gla")) and r["gla"] > r["gba"]:
                    result["issues"].append(f"{sub}:gla_exceeds_gba")
        result["issues"] = sorted(set(result["issues"]))
        projects.append(result)
    aliases = defaultdict(set)
    for pid, rows in groups.items():
        for row in rows:
            name = label(row.get("project_name"))
            if name:
                aliases[name].add(pid)
    duplicate_candidates = [{"normalized_name": name, "project_ids": sorted(ids)}
                            for name, ids in sorted(aliases.items()) if len(ids) > 1]
    return {"notes": [
        "Итоги проекта учитываются один раз, даже если повторяются у корпусов.",
        "GBA, GLA и офисные площади сравниваются только при совпадении определений и охвата.",
        "Пропуски, конфликты и повторяющиеся площади с неясным охватом исключены из суммы.",
        "Полнота относится к указанным SubID. Наличие всех корпусов требует отдельной проверки."
    ], "unlinked": unlinked, "projects": projects, "duplicate_name_candidates": duplicate_candidates,
       "issue_counts": dict(Counter(i for p in projects for i in p["issues"]))}


def build_project_area_summaries(site_records):
    """Return JSON-compatible project summaries. Differences need scope review."""
    summaries = {}
    for project in reconcile(site_records)["projects"]:
        metrics = {}
        for field, info in project["fields"].items():
            known = sum(v is not None for v in info["building_values"].values())
            total = project["building_count"]
            if info["building_conflicts"] or len(info["project_values"]) > 1:
                status = "conflict"
            elif project["scope_ambiguous_subids"] or info["repeated_areas"]:
                status = "scope_check_required"
            elif known < total:
                status = "incomplete"
            elif not info["project_values"]:
                status = "no_reported_total"
            elif abs(info["difference"] or 0) > max(1, abs(info["project_values"][0]) * .001):
                status = "scope_check_required"
            else:
                status = "consistent"
            metrics[field] = {
                "sum_known": info["known_sum"], "known_count": known, "building_count": total,
                "reported_values": info["project_values"], "status": status,
                "difference": info["difference"],
            }
        summaries[project["project_id"]] = metrics
    return summaries


def export_tables(records, report, out):
    """Excel-readable tables with separate project and building identifiers."""
    names = defaultdict(set)
    for row in records:
        names[(str(row.get("canonical_project_id")), str(row.get("subid")).zfill(2))].add(
            row.get("name") or "")
    project_rows, building_rows = [], []
    for project in report["projects"]:
        pid = project["project_id"]
        record = {"ID проекта": pid, "Проект": " / ".join(project["names"]),
                  "Корпусов в реестре": project["building_count"]}
        for field, info in project["fields"].items():
            record.update({field + " — сумма известных": info["known_sum"],
                           field + " — известных корпусов": sum(v is not None for v in info["building_values"].values()),
                           field + " — итог источника": " / ".join(map(str, info["project_values"])),
                           field + " — разница": info["difference"]})
        record["Проверки"] = "; ".join(project["issues"])
        project_rows.append(record)
        subs = sorted({sub for info in project["fields"].values() for sub in info["building_values"]})
        for sub in subs:
            row = {"ID проекта": pid, "Проект": " / ".join(project["names"]), "SubID": sub,
                   "Корпус": " / ".join(sorted(names[(pid, sub)])),
                   "Проверка охвата": "Да" if sub in project["scope_ambiguous_subids"] else ""}
            for field, info in project["fields"].items():
                row[field] = info["building_values"].get(sub)
                row[field + " — конфликт"] = " / ".join(map(str, info["building_conflicts"].get(sub, [])))
            building_rows.append(row)
    for filename, rows in (("project_area_totals.csv", project_rows), ("building_areas.csv", building_rows)):
        if rows:
            with (out / filename).open("w", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter=";")
                writer.writeheader()
                writer.writerows(rows)


if __name__ == "__main__":
    records = json.loads((ROOT / "data/site_unified_classifier.json").read_text(encoding="utf-8"))["records"]
    report = reconcile(records)
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    export_tables(records, report, out)
    (out / "project_area_reconciliation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Сверка площадей", "", f"Проектов: {len(report['projects'])}. Записей без ID: {len(report['unlinked'])}.",
             "", *["- " + n for n in report["notes"]], "",
             "Таблицы для Excel — project_area_totals.csv и building_areas.csv.",
             "", "## Конфликты и пропуски", ""]
    lines.extend(f"- {k}: {v}" for k, v in sorted(report["issue_counts"].items()))
    (out / "project_area_reconciliation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(report["issue_counts"], ensure_ascii=False))
