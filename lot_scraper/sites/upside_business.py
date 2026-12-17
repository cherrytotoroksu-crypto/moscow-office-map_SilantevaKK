"""upside-business.ru (Upside Кунцево): GET /local/app/api/flats/list.php (Bitrix, JSON, без куки).
Берём продажу (RENT=N) со статусом AVAILABLE; корпус — PROPERTIES.BUILDING (korpus-1/korpus-2)."""
from core import get, num, terr, Result

_cache = {}
PER = 100


def _load():
    if 'all' not in _cache:
        rows, seen, page, expected = [], set(), 1, None
        while page <= 500:
            d = get('https://upside-business.ru/local/app/api/flats/list.php?RENT=N&STATUS=AVAILABLE&sort_field=PROPERTY_REAL_PRICE'
                    f'&sort_type=asc&filter=1&page={page}&per_page={PER}', timeout=15, retries=1,
                   headers={'Accept': 'application/json'}).json()
            batch = d.get('FLATS')
            total = num(d.get('COUNT_FILTERED'))
            if not isinstance(batch, list) or total is None or total < 0 or int(total) != total:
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
    for x in rows:
        p = x.get('PROPERTIES') or {}
        if p.get('BUILDING') != t['ub_building'] or p.get('SOLD') == 'Y' or p.get('STATUS') != 'AVAILABLE':
            continue
        terrace = terr(p.get('TERRACE_SIZE'))
        r.add(lot_id=p.get('NUM_PRINT') or p.get('NUM'), lot_name='Офис', area=num(p.get('SQ')), floor=num(p.get('FLOOR')),
              finish=p.get('FINISHING') or None, status='В продаже', price_total=num(p.get('PRICE') or p.get('REAL_PRICE')),
              price_m2=num(p.get('PRICE_SQM')), url=t['url'], terrace=terrace,
              terrace_evidence='Площадь из поля TERRACE_SIZE. Лоджия хранится в LOGGIA_SIZE' if terrace else None)
    r.notes.append(f'на сайте всего {total_all}, в продаже и не в аренду {filtered}')
    return r
