"""upside-business.ru (Upside Кунцево): GET /local/app/api/flats/list.php (Bitrix, JSON, без куки).
Проверяем полный каталог, затем отбираем продажу (RENT=N) со статусом AVAILABLE.
Корпус — PROPERTIES.BUILDING (korpus-1/korpus-2)."""
from core import get, num, terr, Result

_cache = {}
PER = 100


def _load():
    if 'all' not in _cache:
        rows, seen, page, expected = [], set(), 1, None
        while page <= 500:
            d = get('https://upside-business.ru/local/app/api/flats/list.php?sort_field=PROPERTY_REAL_PRICE'
                    f'&sort_type=asc&filter=1&page={page}&per_page={PER}', timeout=15, retries=1,
                   headers={'Accept': 'application/json'}).json()
            batch = d.get('FLATS')
            total = num(d.get('COUNT_FILTERED'))
            all_count = num(d.get('COUNT_ALL'))
            if (not isinstance(batch, list) or total is None or total < 0 or int(total) != total
                    or all_count != total):
                raise ValueError('Upside Business: отсутствует число лотов каталога')
            if expected is not None and total != expected:
                raise ValueError('Upside Business: число лотов изменилось во время выгрузки')
            expected = total
            for row in batch:
                p = row.get('PROPERTIES') or {}
                identity = (str(p.get('BUILDING') or ''), str(p.get('NUM_PRINT') or p.get('NUM') or ''))
                if not all(identity) or identity in seen:
                    raise ValueError('Upside Business: отсутствующий или повторяющийся номер лота')
                seen.add(identity)
                rows.append(row)
            if len(rows) == total:
                break
            if not batch or len(rows) > total:
                raise ValueError('Upside Business: выгрузка неполная')
            page += 1
        else:
            raise ValueError('Upside Business: превышен предел страниц')
        _cache['all'] = (rows, d.get('COUNT_FILTERED'), d.get('COUNT_ALL'))
    return _cache['all']


def run(t):
    r = Result(t)
    try:
        rows, filtered, total_all = _load()
    except Exception as e:                           # noqa: BLE001
        r.error = str(e)
        return r
    building_rows = [x.get('PROPERTIES') or {} for x in rows
                     if (x.get('PROPERTIES') or {}).get('BUILDING') == t['ub_building']]
    for p in building_rows:
        if p.get('RENT') != 'N' or p.get('SOLD') != 'N' or p.get('STATUS') != 'AVAILABLE':
            continue
        terrace = terr(p.get('TERRACE_SIZE'))
        r.add(lot_id=p.get('NUM_PRINT') or p.get('NUM'), lot_name='Офис', area=num(p.get('SQ')), floor=num(p.get('FLOOR')),
              finish=p.get('FINISHING') or None, status='В продаже', price_total=num(p.get('PRICE') or p.get('REAL_PRICE')),
              price_m2=num(p.get('PRICE_SQM')), url=t['url'], terrace=terrace,
              terrace_evidence='Площадь из поля TERRACE_SIZE. Лоджия хранится в LOGGIA_SIZE' if terrace else None)
    # An absent building or unknown flags cannot establish that it has no offers.
    r.complete_empty = bool(building_rows and not r.lots and all(
        p.get('RENT') in ('Y', 'N') and p.get('SOLD') in ('Y', 'N')
        and p.get('STATUS') in ('AVAILABLE', 'SOLD', 'RESERVED') for p in building_rows))
    r.notes.append(f'полный каталог: {total_all}; по корпусу {len(building_rows)}; в продаже {len(r.lots)}')
    return r
