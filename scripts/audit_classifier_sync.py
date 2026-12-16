"""Audit identity and field consistency across the published classifier and its inputs."""
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from unified_building_identity import normalize_label

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def read(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8-sig"))


def pair(row):
    p, s = row.get("canonical_project_id"), row.get("subid")
    return (str(p), str(s).zfill(2)) if p is not None and s is not None else None


def audit():
    source = read("unified_classifier_audited_2026-08-27")["records"]
    snapshot = read("buildings_202612")
    site = read("site_unified_classifier")["records"]
    layer = read("all_projects_layer")
    links = read("project_identity_crosswalk")
    issues = []
    def issue(kind, key, **details):
        issues.append(dict(kind=kind, key=key, **details))

    index = {}
    for r in site:
        k = pair(r)
        if k:
            if k in index:
                issue("duplicate_site_id", ":".join(k))
            index[k] = r
            if r.get("canonical_building_id") != ":".join(k):
                issue("invalid_building_id", ":".join(k))
        label = r.get("canonical_building_id") or r.get("name")
        lat, lng = r.get("latitude"), r.get("longitude")
        if (lat is None) != (lng is None):
            issue("incomplete_coordinates", label)
        elif lat is not None and (not isinstance(lat, (int, float)) or not isinstance(lng, (int, float))
                                   or not 55.3 <= lat <= 56.2 or not 36.8 <= lng <= 38.2):
            issue("coordinates_outside_moscow_check", label, latitude=lat, longitude=lng)
        for field in ("gba", "gla", "office_area", "project_total_area", "project_office_area", "project_gla"):
            value = r.get(field)
            if value is not None and (not isinstance(value, (int, float)) or value <= 0):
                issue("invalid_area", label, field=field, value=value)
        if r.get("gla") and r.get("gba") and r["gla"] > r["gba"]:
            issue("gla_exceeds_gba", label, gla=r["gla"], gba=r["gba"])
        if str(r.get("cls") or "").casefold() in {"prime", "прайм", "lux", "люкс", "premium", "премиум"}:
            issue("class_requires_approval", label, value=r.get("cls"))
        if r.get("geo_bizFormed") and r.get("geo_bizForming"):
            issue("district_layers_overlap", label, formed=r["geo_bizFormed"], forming=r["geo_bizForming"])
        if r.get("previous_geo_fields"):
            issue("map_fields_recomputed", label, previous=r["previous_geo_fields"])

    source_groups = defaultdict(list)
    for r in source:
        if pair(r):
            source_groups[pair(r)].append(r)
    for k, group in source_groups.items():
        if len(group) > 1:
            issue("repeated_source_id", ":".join(k),
                  names=[r.get("name") for r in group],
                  differing_fields=[f for f in ("address", "gba", "gla", "cls", "tower_label")
                                    if len({str(r.get(f)) for r in group}) > 1])

    for r in snapshot:
        k = pair(r)
        key = ":".join(k) if k else r.get("name")
        if r.get("identity_review") or k not in index:
            issue("snapshot_identity_review", key, name=r.get("name"))
            continue
        target = index[k]
        for field in ("cls", "gba", "gla", "address", "status", "year"):
            dest = "commission_year" if field == "year" else field
            old, new = r.get(field), target.get(dest)
            equal = (math.isclose(old, new, rel_tol=1e-9) if isinstance(old, (int, float))
                     and isinstance(new, (int, float)) else old == new)
            if old is not None and new is not None and not equal:
                issue("snapshot_field_difference", key, field=field, snapshot=old, classifier=new,
                      reviewed=dest in (target.get("reviewed_fields") or []))

    targets = defaultdict(list)
    for link in links:
        i = link["layer_index"]
        row = layer[i]
        if (link.get("layer_project_id"), link.get("layer_building_id"), link.get("layer_subid")) != (
                row.get("canonical_project_id"), row.get("canonical_building_id"), row.get("subid")):
            issue("stale_layer_link", i)
        p, s = link.get("canonical_project_id"), link.get("subid")
        if s is not None:
            k = (str(p), str(s).zfill(2))
            if k not in index:
                issue("missing_target", i, target=":".join(k))
            if row.get("entity_grain") == "building":
                targets[k].append(row.get("canonical_name"))
        if link["status"] != "matched":
            issue("link_" + link["status"], i, name=row.get("canonical_name"), project=p)
    for k, names in targets.items():
        if len(set(map(normalize_label, names))) > 1:
            issue("multiple_buildings_one_id", ":".join(k), names=names)

    counts = Counter(i["kind"] for i in issues)
    missing = {f: sum(r.get(f) in (None, "") for r in site) for f in (
        "cls", "gba", "gla", "office_area", "address", "latitude", "longitude",
        "commission_year", "developer", "geo_bizFormed", "geo_bizForming")}
    field_reviews = {}
    for field in ("cls", "gba", "gla", "office_area", "project_total_area", "project_office_area", "project_gla"):
        populated = [r for r in site if r.get(field) not in (None, "")]
        reviewed = [r for r in populated if field in (r.get("reviewed_fields") or []) and r.get("review_sources")]
        field_reviews[field] = {"populated": len(populated), "reviewed_with_sources": len(reviewed),
                                "without_field_review": len(populated) - len(reviewed)}
    return dict(records=len(site), links=len(links),
                link_statuses=dict(Counter(r["status"] for r in links)),
                field_reviews=field_reviews,
                coordinate_statuses=dict(Counter(str(r.get("geo_review_status") or "Нет координат")
                                                for r in site)),
                issue_counts=dict(counts),
                missing_fields=missing, issues=issues)


if __name__ == "__main__":
    result = audit()
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    (out / "classifier_sync_audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = ["# Проверка синхронизации классификатора", "",
             f"Записей классификатора: {result['records']}. Связей с реестром карты: {result['links']}.", "",
             "## Связи", "", "| Статус | Количество |", "|---|---:|"]
    lines.extend(f"| {k} | {v} |" for k, v in result["link_statuses"].items())
    lines.extend(["", "## Результаты проверок", "", "| Проверка | Количество |", "|---|---:|"])
    lines.extend(f"| {k} | {v} |" for k, v in result["issue_counts"].items())
    lines.extend(["", "Пересечения географических слоёв допустимы. География рассчитана по координатам, "
                  "точность которых проверяется отдельно. Расхождения со срезом могут отражать "
                  "проверенные исправления. Подробности и исходные значения находятся в JSON-отчёте.", "",
                  "## Пропуски", "", "| Поле | Записей без значения |", "|---|---:|"])
    lines.extend(f"| {k} | {v} |" for k, v in result["missing_fields"].items())
    lines.extend(["", "## Проверка полей по источникам", "",
                  "| Поле | Заполнено | Есть проверка с источником | Без проверки поля |",
                  "|---|---:|---:|---:|"])
    lines.extend(f"| {k} | {v['populated']} | {v['reviewed_with_sources']} | {v['without_field_review']} |"
                 for k, v in result["field_reviews"].items())
    lines.extend(["", "## Несопоставленные записи карты", "", "| Запись | Название | Статус |", "|---|---|---|"])
    lines.extend(f"| {i['key']} | {str(i.get('name') or '').replace('|', '/')} | {i['kind']} |"
                 for i in result["issues"] if i["kind"] in {"link_unresolved", "link_project_only"})
    (out / "classifier_sync_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "issues"}, ensure_ascii=True, indent=2))
