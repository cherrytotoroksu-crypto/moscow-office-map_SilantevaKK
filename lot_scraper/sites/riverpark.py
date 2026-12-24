"""river-park.ru: GET /ajax/flats/ (JSON, все лоты за один запрос).
В корпусах 7, 12, 14 офисное назначение подтверждено по номеру, этажу и секции
в проектных декларациях https://river-park.ru/info/docs/ . В API эти лоты
маркированы как «апартаменты». Жилые квартиры и бронь пропускаем.
"""
import json
import re
from core import get, num, Result
from finishes import finish_fields, normalize_finish
from sites.riverpark_office_registry import is_office_lot

API = ('https://river-park.ru/ajax/flats/?page=1&cnt=500&filter%5Bproject%5D=Riverpark&filter%5Bspecial%5D='
       '&filter%5Btype%5D=&filter%5Bbld%5D=&filter%5Boffers%5D=&filter%5Bfinishing%5D=0&sort%5Bsec%5D=0'
       '&sort%5Bname%5D=0&sort%5Bsq%5D=0&sort%5Bprice%5D=1&sort%5Brooms%5D=0&sort%5Bfloor%5D=0&art_code=flat')
_cache = {}


def _finish_fields(lot, url):
    """Название активного преимущества подтверждено карточкой конкретного лота."""
    names = {str(item.get('name') or '').strip() for item in lot.get('advantages') or []
             if isinstance(item, dict) and item.get('code') == 'finishing'
             and item.get('active') == 'Y' and normalize_finish(item.get('name'))}
    if len(names) == 1:
        return finish_fields(names.pop(), url)
    return {}


def _terrace_fields(lot, url):
    """Только активное преимущество конкретного лота с явной подписью террасы."""
    labels = []
    for item in lot.get('advantages') or []:
        if not isinstance(item, dict) or item.get('active') != 'Y':
            continue
        name = str(item.get('name') or '').strip()
        if re.fullmatch(r'(?:(?:с|приватная|собственная)\s+)?террас(?:а|ой)(?:\s+[\d.,]+\s*м\s*[²2])?', name, re.I):
            labels.append(name)
    if not labels:
        return {}
    areas = {num(m[1]) for label in labels
             if (m := re.search(r'([\d.,]+)\s*м\s*[²2]', label, re.I))}
    value = next(iter(areas)) if len(areas) == 1 else 'да'
    fields = dict(terrace=value, terrace_evidence=json.dumps(sorted(set(labels)), ensure_ascii=False),
                  terrace_source=url)
    if len(areas) > 1:
        fields['flags'] = 'Площадь террасы противоречива'
    return fields


def run(t):
    r = Result(t)
    try:
        if 'd' not in _cache:
            _cache['d'] = get(API, timeout=60).json()
        d = _cache['d']
    except Exception as e:
        r.error = str(e)
        return r
    skipped_res = skipped_apt = 0
    unverified = []
    for x in d.get('data', []):
        if x.get('project') != 'Riverpark':
            continue
        if str(x.get('building')) != str(t['river_building']):
            continue
        if x.get('articlesubtype') != 'апартаменты':
            skipped_apt += 1
            continue
        if x.get('reserved') == 'Y':
            skipped_res += 1
            continue
        if not is_office_lot(x):
            unverified.append(str(x.get('lotcode') or x.get('num') or '?'))
            continue
        url = 'https://river-park.ru/lots/scheme/%s/%s/%s/%s/' % (x['building'], x['section'], x['floor'], x['num'])
        r.add(lot_id=x.get('lotcode') or x.get('num'), lot_name=f"Корпус {x['building']}, секция {x['section']}",
              area=num(x.get('sq')), floor=num(x.get('floor')), status='В продаже',
              price_total=num(x.get('real_price')), price_m2=num(x.get('real_meterprice')),
              url=url, **_finish_fields(x, url), **_terrace_fields(x, url))
    if d.get('count') is not None and len(d.get('data', [])) != d['count']:
        r.notes.append(f"сайт заявил {d['count']}, получено {len(d.get('data', []))}")
    if skipped_res:
        r.notes.append(f'бронь, не взято: {skipped_res}')
    if skipped_apt:
        r.notes.append(f'не апартаменты, не взято: {skipped_apt}')
    if unverified:
        r.error = f'Офисное назначение не подтверждено декларацией: {", ".join(unverified[:5])} (всего {len(unverified)})'
    return r
