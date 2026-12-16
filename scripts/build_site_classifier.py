"""Build the shared public classifier from audited records and the Q4 snapshot."""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def norm(value):
    text = str(value or "").casefold().replace("ё", "е")
    text = re.sub(r"\s*\([^)]*\)", "", text)
    return re.sub(r"[^\w]+", "", text)


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def build():
    audited = load("unified_classifier_audited_2026-08-27.json")["records"]
    q4 = load("buildings_202612.json")
    by_pair = {}
    names = defaultdict(Counter)
    pending = []
    for row in audited:
        pid, sub = str(row.get("canonical_project_id") or ""), str(row.get("subid") or "")
        if not pid or not sub:
            continue
        if pid == "289" and row.get("project_name") == "Митьково грузовой двор":
            pending.append(dict(row, canonical_project_id=None, source_project_id=pid, source_subid=sub, subid=None,
                                canonical_building_id=None, needs_review=True, gba=None, gla=None, cls=None,
                                review_reason="ID 289 конфликтует с STONE Савеловская 2. Площадь офисного здания не подтверждена."))
            continue
        names[pid][row.get("project_name") or row.get("name")] += 1
        pair = pid, sub
        if pair not in by_pair:
            by_pair[pair] = dict(row, building_parts=[], data_as_of=None, data_source="Аудированный классификатор")
        entry = by_pair[pair]
        if row.get("name") and row["name"] not in entry["building_parts"]:
            entry["building_parts"].append(row["name"])
        if row.get("needs_review"):
            entry["needs_review"] = True

    q4_names = defaultdict(Counter)
    for row in q4:
        pid, sub = str(row.get("canonical_project_id") or ""), str(row.get("subid") or "")
        pname = row.get("project_name") or row.get("name")
        known = {norm(n) for n in names.get(pid, {}) if n}
        # A few established transliterations in the audited classifier.
        aliases = {
            "106": ("AFI Воронцовский Park", "AFI Парк Воронцовский"),
            "122": ("Фили Центр", "Fili Centre"),
            "185": ("STONE Мневники 1", "STONE Мневники I"),
            "226": ("А101 на улице Эдварда Грига", "БЦ на ул. Эдварда Грига"),
            "236": ("Strogino by PARADE.Pro", "МФК Строгино"),
            "258": ("STONE SKY Ходынка", "STONE SKY Ходынка IV"),
            "283": ("STONE Towers E", "STONE Tower E"),
        }
        if pid in aliases:
            known.update(norm(n) for n in aliases[pid])
        conflict = (not pid or not sub or row.get("identity_review") or
                    (known and norm(pname) not in known))
        if conflict:
            pending.append({
                "canonical_project_id": None, "source_project_id": pid, "source_subid": sub, "subid": None,
                "canonical_building_id": None, "name": row.get("name"), "project_name": pname,
                "tower_label": row.get("tower_label"), "address": row.get("address"),
                "needs_review": True, "review_reason": "Конфликт идентификатора с аудированным реестром",
                "data_as_of": row.get("snapshot_as_of"), "data_source": "Q4 2026",
            })
            continue
        pair = pid, sub
        q4_names[pid][pname] += 1
        entry = by_pair.setdefault(pair, {"building_parts": [], "needs_review": True,
                                           "review_reason": "Добавлено из Q4, требуется независимая проверка"})
        old_year = entry.get("commission_year")
        for field in ("name", "project_name", "tower_label", "address", "developer", "cls",
                      "gba", "gla", "status", "zone", "submarket"):
            if row.get(field) not in (None, ""):
                entry[field] = row[field]
        if row.get("year"):
            entry["commission_year"] = row["year"]
            if old_year != row["year"]:
                entry["commission_quarter"] = None
        for src, dst in (("lat", "latitude"), ("lng", "longitude"),
                         ("biz_formed", "geo_bizFormed"), ("biz_forming", "geo_bizForming")):
            if row.get(src) is not None:
                entry[dst] = row[src].replace("_", " ") if isinstance(row[src], str) else row[src]
        entry.update(canonical_project_id=pid, subid=sub, data_as_of=row.get("snapshot_as_of"),
                     data_source="Q4 2026", snapshot_status=row.get("snapshot_status"),
                     sale_scheme_todo=row.get("sale_scheme"))
        if not entry["building_parts"]:
            entry["building_parts"] = [row.get("name")]
        if pid not in names:
            names[pid][pname] += 1

    records = []
    for (pid, sub), row in by_pair.items():
        row["canonical_project_id"], row["subid"] = pid, sub
        row["canonical_building_id"] = f"{pid}:{sub}"
        if q4_names[pid]:
            row["project_name"] = q4_names[pid].most_common(1)[0][0]
        elif names[pid]:
            row["project_name"] = names[pid].most_common(1)[0][0]
        records.append(row)
    records.extend(pending)
    reviews = load("site_source_reviews.json")
    for row in records:
        project_review = reviews.get("project:" + str(row.get("canonical_project_id"))) or {}
        building_review = reviews.get(row.get("canonical_building_id")) or {}
        review = {**project_review, **building_review}
        if project_review and building_review:
            review["review_sources"] = list(dict.fromkeys((building_review.get("review_sources") or []) + (project_review.get("review_sources") or [])))
        if not review and row.get("name") == "STONE Савеловская 2":
            review = {
                "cls": "A", "gla": None, "gba": None, "project_total_area": None,
                "project_office_area": 45000, "project_aboveground_area": 59300, "class_review_status": "A",
                "review_reason": "STONE указывает класс A и 45 000 м² офисов на две башни. ID проекта требует исправления.",
                "review_sources": ["https://stone.ru/commercial/savelovskaya2"],
            }
        if not review and row.get("name") == "Каминский":
            review = {
                "cls": None, "gba": 6614.1, "gla": None, "source_reported_class": "Премиум",
                "class_review_status": "Класс не подтверждён",
                "review_reason": "West Wind называет объект премиальным. Исторический редевелопмент, GLA не указана. ID требует проверки.",
                "review_sources": ["https://wwgroup.ru/kaminskiy"],
            }
        if review:
            row["previous_source_values"] = {k: row.get(k) for k in ("cls", "gba", "gla")}
            row.update(review)
            row["reviewed_fields"] = [k for k in ("cls", "gba", "gla", "office_area", "gia", "aboveground_area",
                "project_total_area", "project_aboveground_area", "project_office_area") if k in review]
            row["needs_review"] = True
            row["source_links"] = list(dict.fromkeys((review.get("review_sources") or []) +
                                                    (row.get("source_links") or [])))
        try:
            area_conflict = (row.get("gba") is not None and row.get("gla") is not None
                             and float(row["gla"]) > float(row["gba"]))
        except (TypeError, ValueError):
            area_conflict = False
        if area_conflict:
            row["needs_review"] = True
            note = "GLA превышает GBA. Проверить единицы и границы учёта площади"
            row["review_reason"] = " · ".join(filter(None, (row.get("review_reason"), note)))
    records.sort(key=lambda r: (r.get("canonical_project_id") is None,
                                int(r["canonical_project_id"]) if str(r.get("canonical_project_id") or "").isdigit() else 0,
                                str(r.get("canonical_project_id")), str(r.get("subid")), str(r.get("name"))))
    layer = load("all_projects_layer.json")
    crosswalk = load("project_identity_crosswalk.json")
    links = []
    for link in crosswalk:
        i = link["layer_index"]
        if not 0 <= i < len(layer):
            continue
        source = layer[i]
        if (source.get("public_visibility") != "public" or
                source.get("canonical_project_id") != link.get("layer_project_id") or
                source.get("canonical_building_id") != link.get("layer_building_id") or
                source.get("subid") != link.get("layer_subid") or not link.get("canonical_project_id")):
            continue
        links.append({k: link.get(k) for k in ("layer_project_id", "layer_building_id", "layer_subid",
                                                "canonical_project_id", "subid")})
    return {"schema_version": 1, "review_count": len(pending), "records": records, "layer_links": links}


if __name__ == "__main__":
    result = build()
    (DATA / "site_unified_classifier.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Корпусов и записей на проверке: {len(result['records'])}; конфликтов Q4: {result['review_count']}")
