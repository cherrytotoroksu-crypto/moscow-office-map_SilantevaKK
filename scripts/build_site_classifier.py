"""Build the shared public classifier from audited records and the Q4 snapshot."""
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from recompute_geo import compute_geo
from classifier_timeline import attach_timeline
from audit_project_areas import build_project_area_summaries
from classifier_project_identity import canonicalize_project_rows
from expert_snapshot import apply_expert_snapshot

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def norm(value):
    text = str(value or "").casefold().replace("ё", "е")
    text = re.sub(r"\s*\([^)]*\)", "", text)
    return re.sub(r"[^\w]+", "", text)


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def apply_reviewed_display_names(records, rules):
    """Keep the original label while showing a verified office project name."""
    for rule in rules:
        if not rule.get("display_name"):
            continue
        project = [r for r in records if str(r.get("canonical_project_id")) == rule["project_id"]]
        building = [r for r in project if str(r.get("subid")) == rule.get("display_subid")
                    and r.get("name") == rule["target_name"]]
        if len(building) != 1:
            raise ValueError("Reviewed display name target changed: " + rule["project_id"])
        for row in project:
            row["project_name"] = rule["display_name"]
        row = building[0]
        row["name_aliases"] = list(dict.fromkeys([*(row.get("name_aliases") or []), row["name"]]))
        row["name"] = rule["display_name"]
        row["display_name_source"] = rule["source"]


def build(apply_workbook=True):
    audited = canonicalize_project_rows(load("unified_classifier_audited_2026-08-27.json")["records"]
                                        + load("classifier_verified_projects.json"))
    q4 = canonicalize_project_rows(load("buildings_202612.json"))
    by_pair = {}
    source_groups = defaultdict(list)
    names = defaultdict(Counter)
    pending = []
    for row in audited:
        pid, sub = str(row.get("canonical_project_id") or ""), str(row.get("subid") or "")
        if not pid or not sub:
            continue
        # These entries may describe an existing project's phase, but lack
        # evidence identifying a distinct office building. Keep them for review.
        uncertain = {
            "387": ("Avium 2 очередь", "115", "Опубликован проект второй очереди Avium на том же участке. Отдельный офисный корпус, состав и продажи требуют подтверждения. Первая очередь включает две башни."),
        }
        candidate = uncertain.get(pid)
        if candidate and row.get("name") == candidate[0]:
            links = list(row.get("source_links") or [])
            if pid == "387":
                links.extend(["https://rnrf.ru/news/18751-proekt-vtoroy-ocheredi-bc-avium-u-stancii-mck-zorge/",
                              "https://avium.ru/news/start-prodazh-v-biznes-tsentre-avium/"])
            pending.append(dict(row, canonical_project_id=None, source_project_id=pid, source_subid=sub,
                                source_links=list(dict.fromkeys(links)),
                            candidate_project_id=candidate[1], subid=None, canonical_building_id=None,
                            needs_review=True, gba=None, gla=None, office_area=None, cls=None,
                            latitude=None, longitude=None, review_reason=candidate[2]))
            continue
        if pid == "289" and row.get("project_name") == "Митьково грузовой двор":
            # The old source ID collides with STONE. Preserve it as a source
            # reference only; the verified office project has its own ID.
            continue
        names[pid][row.get("project_name") or row.get("name")] += 1
        pair = pid, sub
        source_groups[pair].append(row)
        if pair not in by_pair:
            by_pair[pair] = dict(row, building_parts=[], data_as_of=None, data_source="Аудированный классификатор")
        entry = by_pair[pair]
        if row.get("name") and row["name"] not in entry["building_parts"]:
            entry["building_parts"].append(row["name"])
        if row.get("needs_review"):
            entry["needs_review"] = True

    # The developer confirms the third phase belongs to project 216.
    # Its physical building correspondence remains unverified.
    prokshino_alias = [r for r in audited if str(r.get("canonical_project_id")) == "568"
                      and r.get("name") == "Бизнес-квартал Прокшино (Башня 3) (3-я оч.)"]
    if prokshino_alias:
        target = by_pair.get(("216", "04"))
        source = "https://a101.ru/mass-media/a101-nachala-prodavat-ofisy-v-tretej-ocheredi-prok/"
        review = load("site_source_reviews.json").get("216:04", {})
        if (not target or target.get("project_name") != "А101 Прокшино"
                or source not in (review.get("review_sources") or [])):
            raise ValueError("Verified Prokshino third-phase link changed")
        for alias in prokshino_alias:
            target.setdefault("verified_project_aliases", []).append({
                "project_id": "568", "subid": str(alias.get("subid")),
                "name": alias["name"], "source": source, "scope": "project",
            })
        # Remove the duplicate from the public pair index and its group.
        for alias in prokshino_alias:
            pair = ("568", str(alias.get("subid")))
            by_pair.pop(pair, None)
            source_groups.pop(pair, None)

    mitkovo = by_pair.get(("878", "01"))
    if not mitkovo or mitkovo.get("project_name") != "КОД Сокольники — офисный центр":
        raise ValueError("Verified Mitkovo office project changed")
    mitkovo["verified_project_aliases"] = [{
        "source_id": "OBJ-0306", "project_id": "289", "subid": "01",
        "name": "Митьково грузовой двор", "scope": "project",
        "source": "https://n-era.com/media/28",
    }]

    for pair, group in source_groups.items():
        if len(group) < 2:
            continue
        entry = by_pair[pair]
        conflicts = {}
        for field in ("gba", "gla", "cls", "address", "latitude", "longitude", "commission_year"):
            values = list(dict.fromkeys(r[field] for r in group if r.get(field) not in (None, "")))
            if len(values) > 1:
                conflicts[field] = values
                entry[field] = None
        if conflicts:
            entry["source_field_conflicts"] = conflicts
            entry["needs_review"] = True
            entry["review_reason"] = "Повторный ID корпуса с разными значениями. Требуется проверка."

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
        # A snapshot may use the project name for a specific tower. Keep the
        # classifier's building label and retain the snapshot label separately.
        generic_name = (str(row.get("name") or "").casefold().strip() ==
                        str(pname or "").casefold().strip())
        keep_building_name = generic_name and bool(entry.get("tower_label"))
        if keep_building_name:
            entry["snapshot_name"] = row.get("name")
            entry["snapshot_tower_label"] = row.get("tower_label")
        for field in ("name", "project_name", "tower_label", "address", "developer", "cls",
                      "gba", "gla", "status", "zone", "submarket"):
            if keep_building_name and field in ("name", "tower_label"):
                continue
            if row.get(field) not in (None, ""):
                entry[field] = row[field]
        if row.get("year"):
            entry["commission_year"] = row["year"]
            if old_year != row["year"]:
                entry["commission_quarter"] = None
        for src, dst in (("lat", "latitude"), ("lng", "longitude")):
            if row.get(src) is not None:
                if entry.get(dst) != row[src]:
                    entry["coordinates_status"] = "unverified"
                entry[dst] = row[src].replace("_", " ") if isinstance(row[src], str) else row[src]
        # A null district in the current snapshot must clear the old district.
        for src, dst in (("biz_formed", "geo_bizFormed"), ("biz_forming", "geo_bizForming"),
                         ("zone", "geo_zone"), ("submarket", "geo_submarket")):
            if src in row:
                entry[dst] = row[src].replace("_", " ") if isinstance(row[src], str) else row[src]
        entry.update(canonical_project_id=pid, subid=sub, data_as_of=row.get("snapshot_as_of"),
                     data_source="Q4 2026", snapshot_status=row.get("snapshot_status"),
                     sale_scheme_todo=row.get("sale_scheme"))
        if row.get("identity_resolution"):
            entry["identity_resolution"] = row["identity_resolution"]
        if not entry["building_parts"]:
            entry["building_parts"] = [row.get("name")]
        if pid not in names:
            names[pid][pname] += 1

    # Preserve the scope of existing map areas when joining them to the
    # classifier. Project areas must never become individual building areas.
    layer_rows = load("all_projects_layer.json")
    for link in load("project_identity_crosswalk.json"):
        if link.get("status") != "matched" or not link.get("canonical_project_id"):
            continue
        i = link.get("layer_index")
        if not isinstance(i, int) or not 0 <= i < len(layer_rows):
            continue
        source = layer_rows[i]
        if (source.get("canonical_project_id") != link.get("layer_project_id")
                or source.get("canonical_building_id") != link.get("layer_building_id")
                or source.get("subid") != link.get("layer_subid")):
            continue
        value = source.get("office_area")
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            continue
        pid = str(link["canonical_project_id"])
        scope = source.get("area_scope")
        sub = str(link.get("subid") or "")
        for (row_pid, row_sub), entry in by_pair.items():
            if row_pid != pid or (scope == "building" and row_sub != sub):
                continue
            entry.setdefault("legacy_area_candidates", []).append({
                "field": "office_area", "value": value, "scope": scope,
                "source": source.get("source"), "layer_project_id": source.get("canonical_project_id")})
            # Only manually reviewed entries can fill an empty value. Existing
            # source reviews take precedence over this older map record.
            if source.get("source") != "manual_web_verification":
                continue
            field = "project_office_area" if scope == "project" else "office_area" if scope == "building" else None
            if field and entry.get(field) is None:
                entry[field] = value
                entry.setdefault("area_lineage", {})[field] = "all_projects_layer:manual_web_verification"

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
    attach_timeline(records)
    fields = {"ao": "geo_ao", "raion": "geo_raion", "zone": "geo_zone",
              "submarket": "geo_submarket", "bizFormed": "geo_bizFormed",
              "bizForming": "geo_bizForming"}
    for row in records:
        lat, lng = row.get("latitude"), row.get("longitude")
        if not (isinstance(lat, (int, float)) and isinstance(lng, (int, float))
                and 55.3 <= lat <= 56.2 and 36.8 <= lng <= 38.2):
            continue
        geo = compute_geo(lat, lng)
        previous = {}
        for src, dst in fields.items():
            value = geo[src] or None
            old = row.get(dst)
            comparable = lambda v: str(v or "").casefold().replace("ё", "е").replace("–", "-")
            if comparable(old) != comparable(value):
                previous[dst] = old
                row[dst] = value
        if previous:
            row["previous_geo_fields"] = previous
        row["geo_source"] = "Координаты и границы карты"
        row["geo_review_status"] = ("По точным координатам" if row.get("coordinates_status") in
                                    {"exact", "verified", "geocoded_exact", "geocoded_yandex_house"}
                                    else "Координаты требуют проверки")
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
            conflicts = row.get("source_field_conflicts") or {}
            resolved = {k: v for k, v in conflicts.items() if k in review.get("resolved_source_fields", [])}
            if resolved:
                row["previous_source_field_conflicts"] = resolved
                remaining = {k: v for k, v in conflicts.items() if k not in resolved}
                if remaining:
                    row["source_field_conflicts"] = remaining
                else:
                    row.pop("source_field_conflicts", None)
            if ("latitude" in review and "longitude" in review
                    and review["latitude"] is None and review["longitude"] is None):
                row["previous_geo_fields"] = {dst: row.get(dst) for dst in fields.values()}
                for dst in fields.values():
                    row[dst] = None
                row["geo_source"] = None
                row["geo_review_status"] = "Координаты не подтверждены"
            elif "latitude" in review or "longitude" in review:
                lat, lng = row.get("latitude"), row.get("longitude")
                if (isinstance(lat, (int, float)) and isinstance(lng, (int, float))
                        and 55.3 <= lat <= 56.2 and 36.8 <= lng <= 38.2):
                    geo = compute_geo(lat, lng)
                    for src, dst in fields.items():
                        row[dst] = geo[src] or None
                    row["geo_source"] = "Координаты и границы карты"
                    row["geo_review_status"] = "Координаты требуют проверки"
            row["reviewed_fields"] = [k for k in ("cls", "tower_label", "address", "gba", "gla", "office_area", "gia", "aboveground_area", "useful_area",
                "project_total_area", "project_aboveground_area", "project_office_area", "project_gla", "project_gla_approximate") if k in review]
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
    apply_reviewed_display_names(records, load("classifier_layer_identity_overrides.json"))
    if apply_workbook:
        apply_expert_snapshot(records, load("expert_workbook_snapshot.json"), load("expert_workbook_links.json"))
    apply_project_geo_anchors(records, fields)
    refresh_territories(records, fields)
    records.sort(key=lambda r: (r.get("canonical_project_id") is None,
                                int(r["canonical_project_id"]) if str(r.get("canonical_project_id") or "").isdigit() else 0,
                                str(r.get("canonical_project_id")), str(r.get("subid")), str(r.get("name"))))
    layer = load("all_projects_layer.json")
    crosswalk = load("project_identity_crosswalk.json")
    links = []
    records_by_project = defaultdict(list)
    for row in records:
        if row.get("canonical_project_id"):
            records_by_project[str(row["canonical_project_id"])].append(row)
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
        if link.get("status") != "matched":
            continue
        scope = source.get("entity_grain")
        timeline = {k: source.get(k) for k in ("sales_start_year", "sales_start_quarter",
                    "construction_start_year", "construction_start_quarter", "input_year",
                    "input_quarter", "input_date_kind")}
        if not any(timeline.get(k) for k in ("sales_start_year", "construction_start_year", "input_year")):
            continue
        timeline.update(scope=scope, layer_project_id=link.get("layer_project_id"),
                        layer_building_id=link.get("layer_building_id"),
                        source=source.get("date_review_source") or source.get("source"))
        for row in records_by_project[str(link["canonical_project_id"])]:
            if scope == "building" and (not link.get("subid") or str(row.get("subid")) != str(link["subid"])):
                continue
            row.setdefault("registry_timeline", []).append(timeline)
    return {"schema_version": 1, "review_count": len(pending), "records": records, "layer_links": links,
            "project_area_summaries": scoped_area_summaries(records)}


def refresh_territories(records, fields):
    """Keep map territories synchronized with the final coordinates after all overrides."""
    for row in records:
        lat, lng = row.get("latitude"), row.get("longitude")
        valid = (isinstance(lat, (int, float)) and not isinstance(lat, bool)
                 and isinstance(lng, (int, float)) and not isinstance(lng, bool)
                 and 55.3 <= lat <= 56.2 and 36.8 <= lng <= 38.2)
        geo = compute_geo(lat, lng) if valid else {}
        for src, dst in fields.items():
            row[dst] = geo.get(src) or None
        row["geo_source"] = "Координаты и границы карты" if valid else None
        if not valid:
            row["geo_review_status"] = "Координаты не подтверждены"


def apply_project_geo_anchors(records, fields):
    """Apply reviewed, project-specific approximate locations after source reviews."""
    anchors = load("project_geo_anchors.json")
    for row in records:
        anchor = anchors.get(str(row.get("canonical_project_id")))
        if not anchor or str(row.get("subid")).zfill(2) not in anchor["subids"]:
            continue
        lat, lng = row.get("latitude"), row.get("longitude")
        missing = lat is None or lng is None
        matches = any(isinstance(lat, (int, float)) and isinstance(lng, (int, float))
                      and abs(lat - a[0]) < 0.000001 and abs(lng - a[1]) < 0.000001
                      for a in anchor.get("previous", []))
        if not (missing or matches):
            continue
        row["latitude"], row["longitude"] = anchor["lat"], anchor["lng"]
        row["coordinates_status"] = "project_anchor_approximate"
        row["geo_anchor_source"] = anchor["source"]
        row["geo_source"] = "Координаты проекта и границы карты"
        row["geo_review_status"] = "Приблизительная точка проекта"
        geo = compute_geo(row["latitude"], row["longitude"])
        for src, dst in fields.items():
            row[dst] = geo[src] or None


def scoped_area_summaries(records):
    """Preserve the source's approximation marker on a single project GLA."""
    summaries = build_project_area_summaries(records)
    for row in records:
        pid = str(row.get("canonical_project_id") or "")
        metric = summaries.get(pid, {}).get("gla")
        if (metric and row.get("project_gla_approximate") is True
                and len(metric["reported_values"]) == 1
                and row.get("project_gla") == metric["reported_values"][0]):
            metric["approximate"] = True
    return summaries


if __name__ == "__main__":
    result = build()
    (DATA / "site_unified_classifier.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Корпусов и записей на проверке: {len(result['records'])}; конфликтов Q4: {result['review_count']}")
