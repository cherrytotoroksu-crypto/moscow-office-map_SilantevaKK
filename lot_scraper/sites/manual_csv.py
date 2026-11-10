"""Лоты из таблицы, которую человек снял/внёс вручную: manual/<папка>/<файл>.csv (разделитель ;, колонки lot_id;area;floor;price_total).
Для сайтов с защитой от ботов (Qrator и т. п.), которые мы не обходим: страницу открывает человек, снимок/таблица кладётся сюда.
В target: manual_file='strana/riplace.csv', manual_expected=N (сколько заявлено на сайте, для контроля), manual_note='...'."""
import csv
from pathlib import Path
from core import num, Result

BASE = Path(__file__).resolve().parent.parent / 'manual'


def run(t):
    r = Result(t)
    f = BASE / t['manual_file']
    if not f.exists():
        r.error = f'нет файла {f.name}: данные нужно внести вручную'
        return r
    with open(f, encoding='utf-8-sig') as fh:
        rows = list(csv.DictReader(fh, delimiter=';'))
    for x in rows:
        area, price = num(x.get('area')), num(x.get('price_total'))
        r.add(lot_id=x.get('lot_id'), lot_name='Офис', area=area, floor=num(x.get('floor')), status='В продаже',
              price_total=price, url=t['url'], flags=t.get('manual_note') or 'внесено вручную со снимка страницы: сверить')
    exp = t.get('manual_expected')
    if exp and exp != len(rows):
        r.notes.append(f'на сайте заявлено {exp}, в таблице {len(rows)}')
    r.notes.append('данные внесены вручную (сайт закрыт для скриптов)')
    return r
