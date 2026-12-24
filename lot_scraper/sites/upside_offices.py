"""Официальный каталог Upside, данные офисов из Nuxt."""
import json
from functools import lru_cache

from bs4 import BeautifulSoup
from core import Result, get, num
from finishes import finish_fields

CATALOG = 'https://upside.ru/ofisy/'


def parse_catalog(html):
    soup = BeautifulSoup(html, 'lxml')
    script = soup.select_one('script#__NUXT_DATA__')
    if not script or not script.string:
        raise ValueError('Upside: нет данных каталога')
    data = json.loads(script.string)

    def value(entry, key):
        i = entry.get(key)
        return data[i] if isinstance(i, int) and 0 <= i < len(data) else None

    rows = {}
    required = ('projectCode', 'buildingCode', 'number', 'roomType', 'status', 'area', 'price')
    for entry in data:
        if not isinstance(entry, dict) or not all(k in entry for k in required):
            continue
        if value(entry, 'roomType') != 'office' or value(entry, 'status') != 'AVAILABLE':
            continue
        key = (value(entry, 'projectCode'), value(entry, 'buildingCode'), str(value(entry, 'number')))
        area = num(value(entry, 'area'))
        discount = num(value(entry, 'discountPercent')) or 0
        price = num(value(entry, 'oldPrice') if discount > 0 else value(entry, 'price'))
        if not all(key) or not area or not price or price <= 0:
            raise ValueError('Upside: отсутствует номер, площадь или цена без скидки')
        features = value(entry, 'features') or []
        feature_values = [data[i] for i in features if isinstance(i, int) and 0 <= i < len(data)]
        attrs = {}
        if 'terrace' in feature_values:
            attrs.update(terrace='да', terrace_evidence='features=terrace', terrace_source=CATALOG)
        finishing = value(entry, 'finishing')
        if finishing:
            attrs.update(finish_fields(finishing, CATALOG))
        row = dict(lot_id=key[2], lot_name='Офис', area=area, floor=num(value(entry, 'floor')),
                   price_total=price, price_m2=round(price / area), status='В продаже',
                   url=CATALOG, **attrs)
        if key in rows and rows[key] != row:
            raise ValueError(f'Upside: конфликт данных {key}')
        rows[key] = row
    if not rows:
        raise ValueError('Upside: пустой каталог требует проверки')
    return rows


@lru_cache(maxsize=1)
def load_catalog():
    return parse_catalog(get(CATALOG, timeout=30, retries=1).content)


def run(t):
    result = Result(t)
    try:
        rows = load_catalog()
        scope = (t['upside_code'], t['upside_building'])
        for key, row in rows.items():
            if key[:2] == scope:
                result.add(**row)
        if not result.lots:
            result.error = 'Upside: корпус отсутствует в каталоге, требуется проверка'
        if result.lots and not any(lot['finish'] for lot in result.lots):
            result.notes.append('Отделка в карточках не указана')
    except Exception as exc:
        result.error = str(exc)
    return result
