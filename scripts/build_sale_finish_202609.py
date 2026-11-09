"""Build data/sale_finish_202609.json: finish (Отделка) for Q3 2026 sale lots, taken from the CRM export
by exact match building-name + floor + area (0.1 sq.m).  A lot gets a finish only if all matching CRM rows agree.
Usage: python -X utf8 scripts/build_sale_finish_202609.py <xlsx>
Output: {building: {"floor|area|price": finish}} + outputs/sale_finish_202609_report.json
"""
import collections, json, re, sys, warnings
from pathlib import Path
import openpyxl
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
wb = openpyxl.load_workbook(sys.argv[1], read_only=True, data_only=True)
it = wb["Объекты расширенный поиск"].iter_rows(values_only=True)
hdr = next(it)
rows = [dict(zip(hdr, r)) for r in it if any(r)]
sale = [r for r in rows if r["Тип реализации"] in ("Продажа", "Аренда/Продажа") and r["Статус на продажу"] == "Есть на рынке"]

def n(s):
    return re.sub(r"[^a-zа-я0-9]+", "", str(s).lower().replace("ё", "е"))

def js(x):  # same string as JS template literal for numbers
    return str(int(x)) if isinstance(x, float) and x.is_integer() else str(x)

idx = collections.defaultdict(list)
for r in sale:
    a = r["Площадь кв.м"] or r["Площадь для аренды, кв. м"]
    if a and r["Этаж От"] is not None:
        idx[(round(float(a), 1), int(r["Этаж От"]))].append(r)

lots = json.load(open(ROOT / "data/lots_202609.json", encoding="utf-8"))
out, pairs, tot, hit, conflict = {}, collections.defaultdict(collections.Counter), 0, 0, 0
for name, v in lots.items():
    nk = n(re.sub(r"\(.*", "", name))
    for l in v:
        tot += 1
        try:
            fl = int(str(l["floor"]).split("-")[0])
        except ValueError:
            continue
        c = [r for r in idx.get((round(l["area"], 1), fl), [])
             if len(nk) >= 4 and (n(r["Здание"]) == nk or n(r["Здание"]).startswith(nk) or nk.startswith(n(r["Здание"])) and len(n(r["Здание"])) >= 4)]
        fin = {r["Отделка"] for r in c}
        if len(fin) > 1:
            conflict += 1
            continue
        if c:
            f = fin.pop() or "Не указано"
            out.setdefault(name, {})[f"{l['floor']}|{js(l['area'])}|{js(l['price'])}"] = f
            pairs[name][c[0]["Здание"]] += 1
            hit += 1
(ROOT / "data/sale_finish_202609.json").write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
(ROOT / "outputs/sale_finish_202609_report.json").write_text(json.dumps(
    {"lots_total": tot, "lots_with_finish": hit, "conflicting_finish_skipped": conflict,
     "name_pairs(site -> crm)": {k: dict(v) for k, v in pairs.items()}}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(tot, hit, conflict, len(out))
