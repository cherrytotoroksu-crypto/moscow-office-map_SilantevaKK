"""Add the three user-requested office objects to the public classifier layers.

The audited classifier is the data source loaded by classifier.html.  The
all-projects layer feeds the map and analytics pages.  Keep this change
idempotent so a rebuild or rerun does not create duplicate rows.
"""
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUDITED = ROOT / "data" / "unified_classifier_audited_2026-08-27.json"
LAYER = ROOT / "data" / "all_projects_layer.json"
MAPPING = ROOT / "outputs" / "classifier_registry_mapping_2026-08-30.json"


OBJECTS = [
    {
        "unified_id": "UC-OBJ-ADD-352",
        "project_no": 861,
        "source_id": "manual-20260917-split",
        "canonical_project_id": "proj-add-split-20260917",
        "name": "Сплит",
        "aliases": [],
        "address": "1-й Варшавский проезд, вл. 1а",
        "developer": "FORMA",
        "gba": 49181,
        "gla": 25495,
        "cls": "A",
        "commission_year": 2029,
        "commission_quarter": 3,
        "status": "Строящийся",
        "latitude": 55.649037,
        "longitude": 37.624112,
        "coordinates_status": "geocoded_approx",
        "geo_ao": "Южный",
        "geo_raion": "Москворечье-Сабурово",
        "geo_zone": "ТТК-МКАД",
        "geo_submarket": "ТТК-МКАД Юг",
        "market_channel": ["sale"],
        "quarter_offer_refs": [],
        "layer_status": "Строится",
        "layer_offer_status": "В продаже",
        "layer_source": "manual_web_verification",
        "layer_source_date": "2026-09-17",
        "source_links": [
            "https://workplace.forma.ru/flat/1067306",
            "https://workplace.forma.ru/",
        ],
        "verification_status": "Подтверждено официальным сайтом WORKPLACE от FORMA; параметры проекта и ввод III квартал 2029 указаны на карточке офиса.",
        "confidence": "high",
        "entity_type": "office_project",
        "classification_note": "Официальная карточка указывает: воркплейс класса A, общая площадь 49 181 м², офисная площадь 25 495 м², адрес 1-й Варшавский проезд, вл. 1а, ввод III квартал 2029.",
        "needs_review": False,
        "review_reason": None,
    },
    {
        "unified_id": "UC-OBJ-ADD-353",
        "project_no": 765,
        "source_id": "manual-20260917-prime-life-varshavskaya",
        "canonical_project_id": "proj-add-prime-life-varshavskaya-20260917",
        "name": "Прайм Лайф Варшавская",
        "aliases": ["ЭОН", "БЦ ЭОН", "БЦ на Варшавском шоссе"],
        "address": "г. Москва, Варшавское шоссе, 36",
        "developer": "Prime Life Development",
        "gba": 121000,
        "gla": 65000,
        "cls": "A",
        "commission_year": 2029,
        "commission_quarter": 3,
        "status": "Строящийся",
        "latitude": 55.679057,
        "longitude": 37.624004,
        "coordinates_status": "geocoded_approx",
        "geo_ao": "Южный",
        "geo_raion": "Нагорный",
        "geo_zone": "ТТК-МКАД",
        "geo_submarket": "ТТК-МКАД Юг",
        "market_channel": ["sale"],
        "quarter_offer_refs": [],
        "layer_status": "Строится",
        "layer_offer_status": "В продаже",
        "layer_source": "manual_web_verification",
        "layer_source_date": "2026-09-17",
        "source_links": [
            "https://primelife-group.ru/commercial",
            "https://realty.yandex.ru/offer/3255678709792311957/",
        ],
        "verification_status": "Подтверждено страницей коммерческой недвижимости Prime Life и актуальной карточкой предложения офисов на Варшавском шоссе 36.",
        "confidence": "medium",
        "entity_type": "office_project",
        "classification_note": "На официальной странице Prime Life проект расположен по адресу Варшавское шоссе, 36 и описан как ЭОН: класс A, 121 000 м², 65 000 м² офисных площадей, ввод 2029. В классификаторе сохранено пользовательское имя «Прайм Лайф Варшавская»; «ЭОН» добавлен как официальный alias.",
        "needs_review": False,
        "review_reason": None,
    },
    {
        "unified_id": "UC-OBJ-ADD-354",
        "project_no": 296,
        "source_id": "manual-20260917-krekshino",
        "canonical_project_id": "proj-add-krekshino-20260917",
        "name": "МФК Крёкшино",
        "aliases": ["МФК Крекшино"],
        "address": "г. Москва, ул. Медовая Долина, 6",
        "developer": "Prime Life Development",
        "gba": 11378,
        "gla": 8564,
        "cls": "A",
        "commission_year": None,
        "commission_quarter": None,
        "status": "Строящийся",
        "latitude": 55.5848,
        "longitude": 37.1410,
        "coordinates_status": "geocoded_approx",
        "geo_ao": "Новомосковский",
        "geo_raion": "Марушкинское",
        "geo_zone": "за МКАД",
        "geo_submarket": None,
        "market_channel": ["sale"],
        "quarter_offer_refs": [],
        "layer_status": "Строится",
        "layer_offer_status": "В продаже",
        "layer_source": "manual_web_verification",
        "layer_source_date": "2026-09-17",
        "source_links": [
            "https://xn----jtbjfbbwikdr3f.xn--p1ai/",
            "https://primelife-group.ru/development",
            "https://www.core-market.ru/estate/office/krekshino",
        ],
        "verification_status": "Подтверждено официальным сайтом проекта и страницей Prime Life; дата ввода на официальной странице проекта не указана.",
        "confidence": "medium",
        "entity_type": "office_project",
        "classification_note": "Официальный сайт проекта подтверждает продажи коммерческих помещений, проектную декларацию и ДДУ; Prime Life указывает класс A. Общая площадь 11 378 м² и продаваемая офисная площадь 8 564 м² подтверждены профильным каталогом. Координаты привязаны к адресу в районе платформы Санино и помечены как приблизительные. Независимые каталоги расходятся по классу здания, поэтому запись оставлена с needs_review.",
        "needs_review": True,
        "review_reason": "Расхождение независимых источников по классу объекта и отсутствие опубликованного срока ввода на официальной странице проекта.",
    },
]


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def classifier_records():
    rows = []
    for obj in OBJECTS:
        rows.append({
            "unified_id": obj["unified_id"],
            "source_id": obj["source_id"],
            "name": obj["name"],
            "address": obj["address"],
            "developer": obj["developer"],
            "gba": obj["gba"],
            "gla": obj["gla"],
            "cls": obj["cls"],
            "commission_year": obj["commission_year"],
            "commission_quarter": obj["commission_quarter"],
            "status": obj["status"],
            "latitude": obj["latitude"],
            "longitude": obj["longitude"],
            "coordinates_status": obj["coordinates_status"],
            "legacy_ids": [],
            "quarter_offer_refs": obj["quarter_offer_refs"],
            "market_channel": obj["market_channel"],
            "layer_status": obj["layer_status"],
            "layer_offer_status": obj["layer_offer_status"],
            "layer_source": obj["layer_source"],
            "layer_source_date": obj["layer_source_date"],
            "layer_qa_notes": obj["classification_note"],
            "source_links": obj["source_links"],
            "verification_status": obj["verification_status"],
            "confidence": obj["confidence"],
            "entity_type": obj["entity_type"],
            "classification_note": obj["classification_note"],
            "needs_review": obj["needs_review"],
            "review_reason": obj["review_reason"],
            "canonical_no": obj["project_no"],
            "project_no": obj["project_no"],
            "canonical_project_id": obj["canonical_project_id"],
            "subid": "01",
            "tower_label": obj["name"],
            "geo_ao": obj["geo_ao"],
            "geo_raion": obj["geo_raion"],
            "geo_zone": obj["geo_zone"],
            "geo_submarket": obj["geo_submarket"],
            "geo_bizFormed": None,
            "geo_bizForming": None,
        })
    return rows


def layer_records():
    rows = []
    for obj in OBJECTS:
        rows.append({
            "canonical_project_id": obj["canonical_project_id"],
            "project_no": str(obj["project_no"]),
            "canonical_building_id": None,
            "subid": "01",
            "tower_label": obj["name"],
            "entity_grain": "project",
            "raw_name": obj["name"],
            "canonical_name": obj["name"],
            "flex_site_label": None,
            "aliases": obj["aliases"],
            "developer": obj["developer"],
            "address": obj["address"],
            "latitude": obj["latitude"],
            "longitude": obj["longitude"],
            "geometry_quality": obj["coordinates_status"],
            "project_status": obj["layer_status"],
            "offer_status": obj["layer_offer_status"],
            "offer_not_started_reason": None,
            "input_year": obj["commission_year"],
            "input_quarter": obj["commission_quarter"],
            "input_date_kind": "planned" if obj["commission_year"] else "unknown",
            "cls": obj["cls"],
            "gba": obj["gba"],
            "gla": obj["gla"],
            "office_area": obj["gla"],
            "area_scope": "project",
            "zone": obj["geo_zone"],
            "submarket": obj["geo_submarket"],
            "bizFormed": None,
            "bizForming": None,
            "market_channel": obj["market_channel"],
            "source": obj["layer_source"],
            "source_date": obj["layer_source_date"],
            "verification_status": "accepted" if not obj["needs_review"] else "under_review",
            "confidence": obj["confidence"],
            "external_only": False,
            "quarter_offer_refs": obj["quarter_offer_refs"],
            "quarter_offer_exists": False,
            "qa_status": "ok",
            "qa_notes": (
                "entity_role=office_project assigned 2026-09-17; "
                "entity-role contract introduced 2026-08-22; "
                + obj["classification_note"]
            ),
            "public_visibility": "public",
            "first_seen_at": "202609",
            "last_verified_at": obj["layer_source_date"],
            "source_count": len(obj["source_links"]),
            "duplicate_of": None,
            "legacy_ids": [],
            "entity_role": "office_project",
            "observed_market_channels": obj["market_channel"],
            "construction_start_year": None,
            "construction_start_quarter": None,
            "sales_start_year": 2026,
            "sales_start_quarter": 3,
        })
    return rows


def main() -> None:
    ids = {obj["unified_id"] for obj in OBJECTS}
    audited = load(AUDITED)
    audited["records"] = [r for r in audited["records"] if r.get("unified_id") not in ids]
    audited["records"].extend(classifier_records())
    write(AUDITED, audited)

    layer = load(LAYER)
    project_ids = {obj["canonical_project_id"] for obj in OBJECTS}
    layer[:] = [r for r in layer if r.get("canonical_project_id") not in project_ids]
    layer.extend(layer_records())
    write(LAYER, layer)

    mapping = load(MAPPING)
    mapping[:] = [r for r in mapping if r.get("unified_id") not in ids]
    for obj in OBJECTS:
        mapping.append({
            "unified_id": obj["unified_id"],
            "canonical_no": obj["project_no"],
            "name": obj["name"],
            "address": obj["address"],
            "status": "new_record",
            "matched_project_id": None,
            "match_basis": "manual web verification (user-requested classifier addition, 2026-09-17)",
            "coord_corroborated": False,
        })
    write(MAPPING, mapping)
    print("Added/updated:", ", ".join(sorted(ids)))


if __name__ == "__main__":
    main()
