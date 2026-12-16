"""Add project-level Q4 registry to quarterly export JSON."""
import json, sys
from collections import defaultdict
from pathlib import Path
import openpyxl

q4_json, q3_xlsx = map(Path, sys.argv[1:3])
data = json.loads(q4_json.read_text(encoding="utf-8"))
wb = openpyxl.load_workbook(q3_xlsx, read_only=True, data_only=True)
try:
    raw = list(wb["ЗДАНИЯ Q3"].values)
finally:
    wb.close()
cols = [str(x or "").strip() for x in raw[0][:40]]
def project_source_row(r):
    row = dict(zip(cols, r[:40]))
    if row.get("ID проекта") is not None:
        return True
    name = row.get("Название проекта")
    if not isinstance(name, str) or not name.strip() or row.get("Девелопер") == "Показатель" or row.get("Адрес") in ("Все классы", "Класс"):
        return False
    project_fields = ("Девелопер", "Класс", "Адрес", "Общая площадь корпуса", "Площадь офисов корпуса", "Субрынок")
    # Keep only identifiable project rows; discard summary tables and orphan labels.
    return any(row.get(field) is not None for field in project_fields)
src = [dict(zip(cols, r[:40])) for r in raw[1:] if any(v is not None for v in r[:40]) and project_source_row(r)]
def val(x): return None if x == "" else x
def key(r):
    pid = val(r.get("ID проекта"))
    return ("id", str(pid).split(".")[0]) if pid is not None else ("name", str(r.get("Название проекта") or "").casefold(), str(r.get("Адрес") or "").casefold())
groups = defaultdict(list)
for r in src: groups[key(r)].append(r)
corpora, lots = defaultdict(list), defaultdict(list)
for r in data["corpora"]: corpora[str(r[0])].append(r)
for r in data["q4"]: lots[str(r[0])].append(r)
for pid in set(corpora) | set(lots):
    k = ("id", pid)
    if k not in groups:
        c = corpora[pid]
        groups[k] = [{"ID проекта": int(pid), "Название проекта": next((x[2] for x in c if x[2]), None)}]

headers = ["ID проекта", "Название проекта", "Девелопер", "Класс", "Группа классов", "Адрес", "Административный округ", "Субрынок", "Субрынок по слою (ввод)", "Сформированный деловой район", "Формирующийся деловой район", "Корпусов по своду Q3", "Общая площадь корпусов, м²", "Площадь офисов корпусов, м²", "GBA проекта, м²", "GLA проекта, м²", "GLA проекта, распределённый по корпусам, м²", "GBA проекта (ввод), м²", "GLA проекта (ввод), м²", "Статус продажи Q3", "Продажа целиком / блоками", "Схема продажи", "Лотов с ценой Q3, шт.", "Площадь блоков Q3, м²", "Средневзвешенная цена блоков Q3, ₽/м²", "Здание целиком: площадь, м²", "Здание целиком: цена, ₽/м²", "Лотов без цены Q3, шт.", "Площадь лотов без цены Q3, м²", "В расчётах Q3", "Продажа вручную Q3", "Схема сделки вручную Q3", "Проект в продаже Q3", "Ссылка Q3", "Комментарий Q3", "Лотов Q4, шт.", "Лотов с ценой Q4, шт.", "Площадь предложения Q4, м²", "Средневзвешенная цена предложения Q4, ₽/м²", "Корпусов с текущими карточками Q4", "Корпусов без актуализации Q4", "Корпусов без подтверждённых данных Q4", "Подтверждённый ноль офисов Q4", "Актуализация Q4", "Комментарий Q4"]
fresh_status = {"Есть текущие карточки", "Подтверждённый ноль офисов"}
out = []
for k, rs in sorted(groups.items(), key=lambda x: str(x[0]).casefold()):
    b = rs[0]; pid = val(b.get("ID проекта")); cs = corpora.get(str(pid), []) if pid is not None else []; ls = lots.get(str(pid), []) if pid is not None else []
    def pick(*names): return next((val(r.get(n)) for r in rs for n in names if val(r.get(n)) is not None), None)
    q4ix = {name: i for i, name in enumerate(data["q4_headers"])}
    def latest(*names): return next((val(l[q4ix[n]]) for l in ls for n in names if n in q4ix and val(l[q4ix[n]]) is not None), None)
    def pick_any(old_names, new_names=()): return pick(*old_names) or latest(*new_names)
    def total(field): return sum(float(r.get(field) or 0) for r in rs)
    def maximum(*names):
        a = [float(r[n]) for r in rs for n in names if isinstance(r.get(n), (int,float))]
        return max(a) if a else None
    weighted = [(float(r[15]), float(r[14] or 0)) for r in rs if isinstance(r.get("Средневзв. цена блоков, руб./м² с НДС"), (int,float)) for r in [{**r, 14:r.get("Площадь блоков, м²"), 15:r.get("Средневзв. цена блоков, руб./м² с НДС")}]]
    q3p = sum(p*a for p,a in weighted)/sum(a for _,a in weighted) if weighted and sum(a for _,a in weighted) else None
    area_i = data["q4_headers"].index("Площадь лота")
    price_i = data["q4_headers"].index("Стоимость лота с НДС")
    priced = [r for r in ls if isinstance(r[price_i], (int,float)) and isinstance(r[area_i], (int,float)) and r[area_i] > 0]
    q4area = sum(float(r[area_i] or 0) for r in ls if isinstance(r[area_i], (int,float)))
    q4price = sum(float(r[price_i]) for r in priced)/sum(float(r[area_i]) for r in priced) if priced else None
    counts = defaultdict(int)
    for c in cs:
        source_status = c[4]
        source_note = str(c[16] or "")
        # quarter_slice calls all history-backed rows "Только сохранённые данные Q4".
        # The full scraper export marks failed refreshes in the corpus note; rows
        # without that marker came from the current scrape, even if collection
        # crossed midnight and the per-lot date is one day before as_of.
        if source_status == "Только сохранённые данные Q4":
            counts["Не удалось выгрузить/актуализировать" if "УСТАРЕЛО" in source_note.upper()
                   else "Есть текущие карточки"] += 1
        else:
            counts[source_status] += 1
    unable = sum(n for s,n in counts.items() if s not in fresh_status) or (1 if not cs else 0)
    status = "Не удалось выгрузить/актуализировать" if unable else "Подтверждённый ноль офисов" if counts["Подтверждённый ноль офисов"] and not counts["Есть текущие карточки"] else "Актуализирован"
    remarks = list(dict.fromkeys(str(c[16]) for c in cs if c[16]))
    if not cs: remarks.append("В Q4 нет строки проверки проекта")
    out.append([pid, pick_any(("Название проекта", "Здание/блок"), ("Название проекта",)), pick_any(("Девелопер", "Девелопер (для сводки)"), ("Девелопер",)), pick_any(("Класс",), ("Класс",)), pick("Группа классов"), pick_any(("Адрес",), ("Адрес",)), pick_any(("Административный округ",), ("Округ",)), pick_any(("Субрынок",), ("Субрынок",)), pick("Субрынок по слою (ввод)"), pick_any(("Сформированный деловой район",), ("Деловой район (сформированный)",)), pick_any(("Формирующийся деловой район",), ("Деловой район (формирующийся)",)), len(rs), total("Общая площадь корпуса"), total("Площадь офисов корпуса"), maximum("GBA проекта (итог)", "GBA проекта (ввод)", "Общая площадь корпуса") or latest("Общая площадь проекта"), maximum("GLA проекта (итог)", "GLA проекта (ввод)", "Площадь офисов корпуса") or latest("Площадь офисов проекта"), maximum("GLA проекта, распределённый по корпусам, м²"), maximum("GBA проекта (ввод)"), maximum("GLA проекта (ввод)"), pick("Статус продажи"), pick("Продажа: целиком / блоками"), pick("Схема продажи"), total("Лотов с ценой (блоки), шт."), total("Площадь блоков, м²"), q3p, total("Здание целиком: площадь, м²"), maximum("Здание целиком: цена, руб./м² с НДС"), total("Лотов без цены, шт."), total("Лоты без цены: площадь, м²"), pick("В расчётах (1 — да)"), pick("В продаже (вручную: Нет / Нет данных)"), pick("Схема сделки (вручную)"), pick("Проект в продаже (1 — да)"), pick("Ссылка"), pick("Комментарий"), len(ls), len(priced), q4area, q4price, counts["Есть текущие карточки"], unable, counts["Нет подтверждённых данных Q4"] or (1 if not cs else 0), counts["Подтверждённый ноль офисов"], status, " | ".join(remarks)[:1000] or None])
data.update(building_headers=headers, buildings=out, built=[], market=[], terraces=[], project_count=len(out), sale_project_count=sum(r[35] > 0 for r in out), covered_buildings=sum(r[6] > 0 for r in data["corpora"]), no_data=sum(r[40] > 0 or r[41] > 0 for r in out), q3_buildings=len(src))
ordered_groups = sorted(groups.items(), key=lambda x: str(x[0]).casefold())
intro_i = data["q4_headers"].index("Введен / не введен")
headers.extend(["Введен / не введен", "Девелопер (для сводки)"])
for project_row, (_, project_source) in zip(out, ordered_groups):
    pid = project_row[0]
    q4_project_lots = lots.get(str(pid), [])
    introduced = next((r[intro_i] for r in q4_project_lots if r[intro_i] is not None), None)
    summary_developer = next((r.get("Девелопер (для сводки)") for r in project_source if r.get("Девелопер (для сводки)")), project_row[2])
    project_row.extend([introduced, summary_developer])
group_class_col = data["building_headers"].index("Группа классов")
data["building_headers"].pop(group_class_col)
for project_row in data["buildings"]:
    project_row.pop(group_class_col)
order = ["ID проекта", "Девелопер", "Название проекта", "Класс", "Адрес", "Введен / не введен",
         "Общая площадь корпусов, м²", "Площадь офисов корпусов, м²", "Субрынок по слою (ввод)",
         "Статус продажи Q3", "Продажа целиком / блоками", "Схема продажи", "Лотов с ценой Q3, шт.",
         "Площадь блоков Q3, м²", "Средневзвешенная цена блоков Q3, ₽/м²", "Здание целиком: площадь, м²",
         "Здание целиком: цена, ₽/м²", "Лотов без цены Q3, шт.", "Площадь лотов без цены Q3, м²",
         "В расчётах Q3", "Ссылка Q3", "Комментарий Q3", "Административный округ", "Субрынок",
         "Сформированный деловой район", "Формирующийся деловой район", "Девелопер (для сводки)",
         "Корпусов по своду Q3", "GLA проекта, распределённый по корпусам, м²", "GBA проекта (ввод), м²",
         "GLA проекта (ввод), м²", "GLA проекта, м²", "GBA проекта, м²", "Продажа вручную Q3",
         "Схема сделки вручную Q3", "Проект в продаже Q3", "Лотов Q4, шт.", "Лотов с ценой Q4, шт.",
         "Площадь предложения Q4, м²", "Средневзвешенная цена предложения Q4, ₽/м²",
         "Корпусов с текущими карточками Q4", "Корпусов без актуализации Q4",
         "Корпусов без подтверждённых данных Q4", "Подтверждённый ноль офисов Q4", "Актуализация Q4", "Комментарий Q4"]
positions = [data["building_headers"].index(name) for name in order]
data["building_headers"] = order
data["buildings"] = [[row[i] for i in positions] for row in data["buildings"]]
status_i = data["building_headers"].index("Актуализация Q4")
data["no_data"] = sum(row[status_i] == "Не удалось выгрузить/актуализировать" for row in data["buildings"])
q4_json.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
status_i = data["building_headers"].index("Актуализация Q4")
print(f"{len(out)} projects; {sum(r[status_i] == 'Не удалось выгрузить/актуализировать' for r in data['buildings'])} marked red; {data['sale_project_count']} with Q4 lots")
