"""MR Group: каталог за защитой от ботов, сайт скриптом не обходим. Список лотов человек выгружает в своём браузере:
на странице каталога выполняется запрос /api/realty/objects?category=offices&limit=24&page=N (все страницы), результат сохраняется
в lot_scraper/manual/mr-group/*.json как {"items": [...]}. Здесь разбираются уже сохранённые файлы; несколько файлов объединяются по id лота.
Признака террасы в списке нет, поэтому поле terrace не заполняем (см. заметку в результате).
Цена: у лота с акцией (discount) берём цену после скидки, цену до скидки пишем в пометки."""
import json
from pathlib import Path
from core import Result
from finishes import from_fields

DIR = Path(__file__).resolve().parent.parent / 'manual' / 'mr-group'
_cache = {}


def _load():
    if 'all' not in _cache:
        by_id, files, raw = {}, 0, 0
        for f in sorted(DIR.glob('*.json')):
            try:
                items = json.loads(f.read_text(encoding='utf-8')).get('items') or []
            except Exception:                                  # noqa: BLE001
                continue
            files += 1
            for x in items:
                raw += 1
                by_id[x['id']] = x
        _cache['all'] = (by_id, files, raw)
    return _cache['all']


def run(t):
    r = Result(t)
    by_id, files, raw = _load()
    if not files:
        r.error = 'нет json-выгрузки каталога в lot_scraper/manual/mr-group (выгрузи её из браузера после прохождения проверки сайта)'
        return r
    want_p = t['mr_project'].lower()
    want_b = (t.get('mr_building') or '').lower()
    for x in by_id.values():
        if (x['project'].get('name') or '').lower() != want_p:
            continue
        if want_b and (x['building'].get('name') or '').lower() != want_b:
            continue
        if x['status'].get('code') != 'free':
            continue
        price, flags = x.get('price'), ['из выгрузки каталога MR Group']
        d = x.get('discount')
        if d and d.get('price'):
            base = max(price or 0, d['price'])
            price = min(price or d['price'], d['price'])
            flags.append(f"акция {d.get('percentage_discount')}%: цена до скидки {base:,.0f} ₽".replace(',', ' '))
        deadline = (x['building'].get('deadline') or '')[:10]
        if deadline:
            flags.append('срок сдачи: ' + deadline)
        area = x.get('area')
        r.add(lot_id=x.get('number') or x['id'], lot_name='Офис', area=area, floor=x.get('floor'), status='В продаже',
              **from_fields(x, t['url']),
              price_total=price, price_m2=round(price / area) if price and area else x.get('meter_price'),
              url=t['url'], flags='; '.join(flags))
    if files == 1 and raw != len(by_id):
        r.notes.append(f'в выгрузке {raw} записей, уникальных лотов {len(by_id)}: страницы каталога вернули повторы, часть лотов могла не попасть (сделай вторую выгрузку)')
    else:
        r.notes.append(f'файлов выгрузки {files}, уникальных лотов MR {len(by_id)}')
    return r
