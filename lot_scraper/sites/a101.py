"""a101.ru: GET /api/commercial/ (JSON, без куки). status 1 = свободно, 4/5 = бронь, 2/3 = продано."""
from core import get, num, Result
from finishes import from_fields

_cache = {}
PAGE_SIZE = 500
MAX_PAGES = 100


def _load(slug):
    if slug not in _cache:
        rows, seen_pages, seen_ids, total = [], set(), set(), None
        for page in range(MAX_PAGES):
            offset = len(rows)
            url = (f'https://a101.ru/api/commercial/?deal=sell&order=actual_price&project={slug}'
                   f'&limit={PAGE_SIZE}&offset={offset}')
            data = get(url, timeout=40, headers={'Accept': 'application/json',
                                                'Referer': 'https://a101.ru/commercial/'}).json()
            batch = data.get('results')
            if not isinstance(batch, list):
                raise RuntimeError('A101: отсутствует список лотов')
            if data.get('count') is not None:
                if total is not None and total != data['count']:
                    raise RuntimeError('A101: количество лотов изменилось во время выгрузки')
                total = data['count']
            fingerprint = tuple(str(x.get('id') or x.get('article') or repr(x)) for x in batch)
            if batch and fingerprint in seen_pages:
                raise RuntimeError('A101: API повторяет страницу, выгрузка неполная')
            seen_pages.add(fingerprint)
            for item in batch:
                identity = (('id', str(item['id'])) if item.get('id') is not None else
                            ('article', str(item.get('building')), str(item['article'])) if item.get('article') else None)
                if identity is not None:
                    if identity in seen_ids:
                        raise RuntimeError('A101: повторяющиеся ID лотов, выгрузка неполная')
                    seen_ids.add(identity)
            rows.extend(batch)
            if total is not None and len(rows) >= total:
                if len(rows) != total:
                    raise RuntimeError('A101: количество строк превышает заявленное')
                break
            if not batch or (total is None and len(batch) < PAGE_SIZE and not data.get('next')):
                if total is not None and len(rows) < total:
                    raise RuntimeError(f'A101: получено {len(rows)} из {total} лотов')
                break
        else:
            raise RuntimeError('A101: превышен предел страниц, выгрузка неполная')
        _cache[slug] = dict(data, results=rows, count=total)
    return _cache[slug]


def run(t):
    r = Result(t)
    try:
        d = _load(t['a101_project'])
    except Exception as e:
        r.error = str(e)
        return r
    skipped = {}
    scoped_statuses = []
    for x in d.get('results', []):
        if x.get('building') != t['a101_building']:
            continue
        typ = x.get('commercial_type_name') or ''
        if t.get('a101_types') and typ not in t['a101_types']:
            skipped[typ] = skipped.get(typ, 0) + 1
            continue
        scoped_statuses.append(x.get('status'))
        if x.get('status') != 1:
            skipped[f"статус {x.get('status')}"] = skipped.get(f"статус {x.get('status')}", 0) + 1
            continue
        r.add(lot_id=x.get('article'), lot_name=typ, area=num(x.get('area')), floor=num(x.get('floor')),
              **from_fields(x, t['url']),
              status='В продаже', price_total=num(x.get('actual_price')), price_m2=num(x.get('actual_ppm')),
              url=t['url'], flags=None if x.get('actual_price') else 'цена не опубликована')
    if skipped:
        r.notes.append('не взято: ' + ', '.join(f'{k}: {v}' for k, v in skipped.items()))
    if d.get('count') is not None and d['count'] != len(d.get('results', [])):
        r.notes.append(f"сайт заявил {d['count']}, получено {len(d['results'])}")
    r.complete_empty = (not r.lots and bool(scoped_statuses) and
                        d.get('count') == len(d.get('results', [])) and
                        all(s in (2, 3, 4, 5) for s in scoped_statuses))
    return r
