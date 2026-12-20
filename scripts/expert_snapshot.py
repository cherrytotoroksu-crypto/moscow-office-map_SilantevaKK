"""Apply the supplied workbook to explicitly linked entities, retaining provenance."""
from collections import defaultdict
from math import isfinite
from recompute_geo import compute_geo


def known(value):
    return value is not None and str(value).strip().casefold() not in ("", "n/a", "n/a ", "-", "—")


def number(value):
    try:
        result = float(value)
        return result if isfinite(result) and result > 0 else None
    except (ValueError, TypeError):
        return None


def apply_expert_snapshot(records, snapshot, links):
    source = {r["row"]: r for r in snapshot["records"]}
    projects = defaultdict(list)
    for row in records:
        if row.get("canonical_project_id"):
            projects[str(row["canonical_project_id"])].append(row)
    used = set()
    for link in links:
        item = source[link["row"]]
        pid, subid = link["project_id"], link.get("subid")
        key = (pid, subid)
        if key in used or item["name"] != link["source_name"]:
            raise ValueError(f"Duplicate or changed workbook link: {key}")
        used.add(key)
        members = projects.get(pid, [])
        if not members or any(r.get("project_name") != link["project_name"] for r in members):
            raise ValueError(f"Changed project identity: {pid}")
        targets = [r for r in members if not subid or str(r.get("subid")) == subid]
        if not targets:
            raise ValueError(f"Missing building: {key}")
        for row in targets:
            changes = {}
            for src, dst in {
                "developer": "developer", "market_status": "market_status",
                "construction_stage": "construction_stage", "construction_type": "construction_type",
                "implementation": "implementation", "zone": "geo_zone", "submarket": "geo_submarket",
                "city_district": "geo_raion", "metro": "metro", "mpt_krt": "mpt_krt",
                "headquarters": "headquarters",
            }.items():
                if known(item.get(src)):
                    changes[dst] = item[src]
            for src, dst in (("formed_district", "geo_bizFormed"), ("forming_district", "geo_bizForming")):
                value = item.get(src)
                changes[dst] = str(value).strip() if known(value) and str(value).strip() != "Другое" else None
            stage = item.get("construction_stage")
            if known(stage):
                status = "Введён" if stage == "Сдан" else "Проектный" if stage == "Проект" else "Строится"
                changes["project_status" if not subid else "status"] = status
                if len(members) == 1:
                    changes["status"] = status
            cls = item.get("class")
            if cls == "Prime":
                changes["source_reported_class"] = cls
                if pid == "200" and item["row"] == 95:
                    changes["cls"] = "Prime"
                    changes["class_review_status"] = "Prime согласован пользователем"
                else:
                    changes["class_review_status"] = "Prime требует согласования"
                    row["needs_review"] = True
            elif known(cls):
                changes["cls"] = cls
                if "Prime" not in str(row.get("class_review_status") or ""):
                    changes["class_review_status"] = "По рабочей таблице"
            year = number(item.get("commission_year"))
            if year and year.is_integer() and 1900 <= year <= 2100:
                year = int(year)
                if not subid:
                    changes["project_commission_year"] = year
                if subid or len(members) == 1:
                    if row.get("commission_year") != year:
                        changes["commission_quarter"] = None
                    changes["commission_year"] = year
            for src, project_dst, building_dst in (
                ("total_area", "project_total_area", "gba"), ("gla", "project_gla", "gla")
            ):
                value = number(item.get(src))
                if value:
                    changes[building_dst if subid else project_dst] = value
            if not subid and number(item.get("gla")):
                changes["project_gla_approximate"] = False
            if known(item.get("address")):
                changes["address" if subid or len(members) == 1 else "project_address"] = item["address"]
            try:
                lat, lon = float(item["latitude"]), float(item["longitude"])
                if 55.3 <= lat <= 56.2 and 36.8 <= lon <= 38.2:
                    if subid or len(members) == 1:
                        changes.update(latitude=lat, longitude=lon, coordinates_status="workbook_reference")
                    else:
                        changes.update(project_latitude=lat, project_longitude=lon)
            except (TypeError, ValueError, KeyError):
                pass
            row["expert_previous_values"] = {k: row.get(k) for k, v in changes.items() if row.get(k) != v}
            row.update(changes)
            row["project_phase_todo"] = item.get("construction_stage") if not subid else row.get("project_phase_todo")
            row["expert_source_label"] = f'{snapshot["source_name"]} · {snapshot["sheet"]}, строка {item["row"]}'
            row["geo_source"] = "Рабочая таблица будущих проектов"
            row["expert_districts"] = {k: item.get(k) for k in ("formed_district", "forming_district")}
            row["expert_formed_district"] = item.get("formed_district")
            row["expert_forming_district"] = item.get("forming_district")
            lat, lon = row.get("latitude"), row.get("longitude")
            if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
                geo = compute_geo(lat, lon)
                for src, dst in (("bizFormed", "geo_bizFormed"), ("bizForming", "geo_bizForming")):
                    row[dst] = geo[src] or None
                row["geo_source"] = "Координаты и границы карты"
                expected = [str(item.get(k) or "").strip() for k in ("formed_district", "forming_district")]
                expected = [None if v in ("", "Другое", "n/a") else v for v in expected]
                actual = [row.get("geo_bizFormed"), row.get("geo_bizForming")]
                if expected != actual:
                    row["expert_district_conflict"] = True
                    row["needs_review"] = True
            row["expert_workbook"] = {
                "source": snapshot["source_name"], "sha256": snapshot["sha256"],
                "sheet": snapshot["sheet"], "row": item["row"],
                "scope": "building" if subid else "project", "basis": link["basis"],
                "source_url": item.get("source"), "website": item.get("website"),
            }
            urls = [v for v in (item.get("source"), item.get("website")) if isinstance(v, str) and v.startswith("https://")]
            if urls:
                row["source_links"] = list(dict.fromkeys(urls + (row.get("source_links") or [])))
