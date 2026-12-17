"""MR Group: каталог за защитой от ботов, сайт скриптом не обходим. Список лотов человек выгружает в своём браузере:
на странице каталога выполняется запрос /api/realty/objects?category=offices&limit=24&page=N (все страницы), результат сохраняется
в lot_scraper/manual/mr-group/*.json как {"items": [...]}. Здесь разбираются уже сохранённые файлы; несколько файлов объединяются по id лота.
Признака террасы в списке нет, поэтому поле terrace не заполняем (см. заметку в результате).
Цена: у лота с акцией (discount) берём цену после скидки, цену до скидки пишем в пометки."""
import json
from datetime import datetime
from pathlib import Path
from core import Result
from finishes import from_fields

DIR = Path(__file__).resolve().parent.parent / 'manual' / 'mr-group'
_cache = {}


def _load():
    paths = sorted(DIR.glob('*.json'), key=lambda p: (p.stat().st_mtime_ns, p.name))
    signature = tuple((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in paths)
    if _cache.get('signature') != signature:
        by_id, files, raw = {}, 0, 0
        invalid = []
        for f in paths:
            try:
                items = json.loads(f.read_text(encoding='utf-8')).get('items')
                if not isinstance(items, list) or any(not isinstance(x, dict) or x.get('id') is None for x in items):
                    raise ValueError('нет списка items или ID лота')
            except (OSError, ValueError, AttributeError) as exc:
                invalid.append(f'{f.name}: {exc}')
                continue
            files += 1
            file_date = datetime.fromtimestamp(f.stat().st_mtime).date().isoformat()
            for x in items:
                raw += 1
                by_id[x['id']] = dict(x, _archive_file_date=file_date)
        _cache.clear()
        _cache.update(signature=signature, invalid=invalid,
                      date=datetime.fromtimestamp(paths[-1].stat().st_mtime).date().isoformat() if paths else None)
        _cache['all'] = (by_id, files, raw)
    return _cache['all']


def run(t):
    r = Result(t)
    by_id, files, raw = _load()
    if not files:
        r.error = ('Нет пригодного локального архива MR в lot_scraper/manual/mr-group. '
                   'Адаптер читает сохранённые JSON и не обращается к API. '
                   'Для обновления нужна выгрузка из доступного пользователю браузера.')
        if _cache.get('invalid'):
            r.notes.extend(_cache['invalid'])
        r.no_retry = True
        return r
    r.stale = _cache['date']
    r.notes.append('Архив MR, живая выгрузка не выполнялась. Дата изменения файла не подтверждает дату получения данных.')
    r.notes.extend(_cache.get('invalid', []))
    want_p = t['mr_project'].lower()
    want_b = (t.get('mr_building') or '').lower()
    for x in by_id.values():
        if (x['project'].get('name') or '').lower() != want_p:
            continue
        if want_b and (x['building'].get('name') or '').lower() != want_b:
            continue
        if x['status'].get('code') != 'free':
            continue
        price, flags = x.get('price'), [f"архив каталога MR Group; файл изменён {x['_archive_file_date']}; дата получения не подтверждена"]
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
              url=t['url'], collected=None, flags='; '.join(flags))
    if files == 1 and raw != len(by_id):
        r.notes.append(f'в выгрузке {raw} записей, уникальных лотов {len(by_id)}: страницы каталога вернули повторы, часть лотов могла не попасть (сделай вторую выгрузку)')
    else:
        r.notes.append(f'файлов выгрузки {files}, уникальных лотов MR {len(by_id)}')
    return r
