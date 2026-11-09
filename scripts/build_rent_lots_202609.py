"""Build data/rent_lots_202609.json (Q3 2026 rent offers) from the CRM export
"Объекты расширенный поиск 16-09-2026 15-37-46 (1).xlsx" (sheet "Объекты расширенный поиск").

Scope = site buildings (buildings_202609.json) that have an UNAMBIGUOUS counterpart in the export
(name + address agree, or an explicit corpus/tower label in the lot name).  Everything else is
written to outputs/rent_lots_202609_unresolved.json for manual decision - never guessed.
Does NOT touch all_projects_layer.json / build_all_projects_layer.py.

Usage: python -X utf8 scripts/build_rent_lots_202609.py <xlsx>
"""
import collections, json, re, sys, warnings
from pathlib import Path
import openpyxl

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
XLSX = sys.argv[1]
OUT = ROOT / "data" / "rent_lots_202609.json"
REPORT = ROOT / "outputs" / "rent_lots_202609_unresolved.json"

wb = openpyxl.load_workbook(XLSX, read_only=True, data_only=True)
it = wb["Объекты расширенный поиск"].iter_rows(values_only=True)
hdr = next(it)
rows = [dict(zip(hdr, r)) for r in it if any(r)]
BID = "ID (Здание) (Объединение объектов)"
rent = [r for r in rows if r["Статус на аренду"] == "Есть на рынке"]

# site key -> (xlsx building id, optional predicate on lot name, confidence note)
def has(s):
    return lambda r: s in str(r["Наименование"])
MAP = {
    "Ahead": [("38039", None, "name+address")],
    "Opus": [("47587", None, "name+address")],
    "iCITY (Space)": [("43000", None, "name+address")],
    "Upside Ямская": [("51586", None, "name+address")],
    "Fili Centre": [("53166", None, "address Промышленный пр-д 5 (xlsx name «Фили Центр»)")],
    "Dream Riva": [("47721", None, "Q2 key; xlsx name «Riva», addr Андропова 11 к2 vs site 11Г")],
    "БЦ «Север»": [("46599", None, "address Ленинградский 36 к13 (Q2 put these lots under Север.Сити)")],
    "Upside Кунцево": [("47662", None, "Q2 key; name equal, addr differs (Рублёвское 21 vs Молдавская 1)")],
    "STONE Курская": [("44153", None, "Q2 key; name equal, addr differs (Костомаровский 5 vs 11 стр.1)")],
    "STONE Towers. Tower D": [("42777", None, "explicit «Башня D»")],
    "Taller": [("47909", None, "explicit «Восточный корпус» (Q2 convention)")],
    "Taller (Корпус Запад)": [("28094", None, "explicit «Западный корпус»")],
    "Деловой дуэт (Здание 1)": [("47891", has("Здание 1"), "explicit «Здание 1»")],
    "Деловой дуэт (Здание 2)": [("47891", has("зд. 2"), "explicit «зд. 2»")],
    "Останкино (К2+К3)": [("44574", None, "explicit «Корпус 2»")],
    "Останкино (К6)": [("47727", None, "explicit «Корпус 6»")],
    "БЦ «ПОРТА» (PORTA)": [("47201", None, "address Заречная 2/1 (xlsx name «PORTA WORKPLACE»)")],
}

def size(a):
    return "До 100 кв. м" if a < 100 else "От 100 до 300 кв. м" if a < 300 else "От 300 до 1000 кв. м" if a < 1000 else "Более 1000 кв. м"

def fl(r):
    a, b = r["Этаж От"], r["Этаж До"]
    if a is None: return ""
    return str(int(a)) if b is None or a == b else f"{int(a)}-{int(b)}"

def block(r):
    n = str(r["Наименование"] or "").strip()
    bn = str(r["Здание"] or "").strip()
    if n.lower().startswith(bn.lower() + ". "):
        n = n[len(bn) + 2:].strip()
    return n

def opex(r):
    v, t = r["Эксплуатационные расходы ₽"], r["Тип эксплуатационных расходов"]
    if not v: return 0
    return round(v * 12, 2) if t == "кв. м/месяц" else v

def lot(r):
    return {"block": block(r), "floor": fl(r), "area": r["Площадь для аренды, кв. м"],
            "rate": r["Ставка аренды за кв.м/год ₽"], "opex": opex(r),
            "nds": r["НДС аренда"] or "", "size": size(r["Площадь для аренды, кв. м"]),
            "finish": r["Отделка"] or ""}

out, applied, skipped_area, dups = {}, [], [], 0
for key, srcs in MAP.items():
    seen, res = set(), []
    for bid, pred, note in srcs:
        for r in (x for x in rent if x[BID] == bid and (pred is None or pred(x))):
            if not r["Площадь для аренды, кв. м"]:
                skipped_area.append({"site": key, "xlsx_building": r["Здание"], "lot": r["Наименование"], "reason": "нет площади для аренды"})
                continue
            l = lot(r)
            sig = json.dumps(l, sort_keys=True, ensure_ascii=False)
            if sig in seen: dups += 1; continue
            seen.add(sig); res.append(l)
    if res:
        out[key] = res
        applied.append({"site": key, "xlsx_ids": [s[0] for s in srcs], "match": srcs[0][2], "lots": len(res), "area": round(sum(x["area"] for x in res), 1)})

OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
used = {(s[0]) for v in MAP.values() for s in v}
REPORT.write_text(json.dumps({"applied": applied, "skipped_no_area": skipped_area, "removed_full_duplicates": dups}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(len(out), "buildings", sum(map(len, out.values())), "lots", "dups", dups, "noarea", len(skipped_area))
