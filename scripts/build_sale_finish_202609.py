"""Build data/sale_finish_202609.json: finish (Отделка) for Q3 2026 sale lots from the Q3 summary workbook
("Свод Q3 2026_итоговый_*.xlsx", sheet "Продажа Q3 NEW").  Source of truth for sales is the svod, NOT the CRM export
(the CRM export is used for rent only).  A site lot (lots_202609.json) is matched by floor + area (0.1) + price/sqm incl. VAT (+-2);
if matched svod rows disagree on finish the lot is skipped.
Usage: python -X utf8 scripts/build_sale_finish_202609.py <svod.xlsx>
Output: {building: {"floor|area|price": finish}} + outputs/sale_finish_202609_report.json
"""
import collections, json, sys, warnings
from pathlib import Path
import openpyxl
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
wb = openpyxl.load_workbook(sys.argv[1], read_only=True, data_only=True)
it = wb["Продажа Q3 NEW"].iter_rows(values_only=True)
hdr = next(it)
S = [dict(zip(hdr, r)) for r in it if any(r)]

def js(x):  # same string as a JS template literal for numbers
    return str(int(x)) if isinstance(x, float) and x.is_integer() else str(x)

def fl(x):
    return str(x).split(".")[0].split("-")[0]

idx = collections.defaultdict(list)
for r in S:
    if r["Площадь лота"]:
        idx[(fl(r["Этаж"]), round(float(r["Площадь лота"]), 1))].append(r)

lots = json.load(open(ROOT / "data/lots_202609.json", encoding="utf-8"))
out, tot, hit, nomatch, amb = {}, 0, 0, [], 0
fin_count = collections.Counter()
for name, v in lots.items():
    for l in v:
        tot += 1
        c = [r for r in idx.get((fl(l["floor"]), round(l["area"], 1)), [])
             if abs((r["Цена лота руб./кв.м  c НДС"] or 0) - l["price"]) <= 2]
        fins = {r["Отделка"] or "Не указано" for r in c}
        if not c:
            nomatch.append({"building": name, "floor": l["floor"], "area": l["area"], "price": l["price"]})
            continue
        if len(fins) > 1:
            amb += 1
            continue
        f = fins.pop()
        out.setdefault(name, {})[f"{l['floor']}|{js(l['area'])}|{js(l['price'])}"] = f
        fin_count[f] += 1
        hit += 1
(ROOT / "data/sale_finish_202609.json").write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
(ROOT / "outputs/sale_finish_202609_report.json").write_text(json.dumps(
    {"source": "Свод Q3 2026, лист «Продажа Q3 NEW»", "lots_total": tot, "lots_with_finish_value": hit,
     "ambiguous_skipped": amb, "no_match_in_svod": nomatch, "finish_distribution": dict(fin_count)},
    ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(tot, hit, amb, len(nomatch), dict(fin_count))
