"""Башня Рябов: публичная выдача фильтра офисных площадей."""
import re

from core import Result, get, num

CATALOG = 'https://sales.tovarishestvo.com/'
API = CATALOG + 'ajax/get_squares.php'


def parse_catalog(data):
    if not isinstance(data, list) or not data:
        raise ValueError('Башня Рябов: пустая или неизвестная выдача')
    rows = []
    seen = set()
    for item in data:
        if not isinstance(item, dict):
            raise ValueError('Башня Рябов: неверная карточка')
        name = str(item.get('name') or '').strip()
        match = re.fullmatch(r'БР-(\d+)(?:-\d+){1,2}', name)
        floor = num(item.get('floor'))
        area = num(item.get('area'))
        price = num(item.get('price'))
        if (not match or name in seen or not floor or not floor.is_integer()
                or int(floor) != int(match[1]) or not area or area <= 0
                or not price or price <= 0):
            raise ValueError(f'Башня Рябов: неполная или повторная карточка {name!r}')
        seen.add(name)
        rows.append(dict(lot_id=name, lot_name='Офис', area=area, floor=int(floor),
                         price_total=price, status='В продаже', url=CATALOG))
    return rows


def run(target):
    result = Result(target)
    try:
        data = get(API, headers={'Referer': CATALOG}).json()
        for row in parse_catalog(data):
            result.add(**row)
    except Exception as exc:
        result.error = str(exc)
    return result
