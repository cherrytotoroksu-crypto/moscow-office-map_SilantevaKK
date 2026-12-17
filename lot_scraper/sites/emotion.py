"""Emotion: только корпус 1, секция 3. Nuxt хранит её отдельно от корпуса 3."""
import json
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from core import Result, get, num

CATALOG = 'https://gk-osnova.ru/emotion/office-premises'


def parse_catalog(content):
    soup = BeautifulSoup(content, 'lxml')
    script = soup.select_one('script#__NUXT_DATA__')
    if not script:
        raise ValueError('Emotion: нет данных Nuxt')
    data = json.loads(script.string or script.get_text())
    if not isinstance(data, list):
        raise ValueError('Emotion: неизвестный формат Nuxt')

    def value(index):
        if not isinstance(index, int) or index < 0 or index >= len(data):
            return None
        return data[index]

    found = {}
    for raw in data:
        if not isinstance(raw, dict) or not all(k in raw for k in (
                'id', 'uuid', 'status', 'number', 'cost', 'layout', 'building',
                'section', 'floor', 'properties', 'project_id', 'number_on_floor')):
            continue
        if str(value(raw['project_id'])) != '14' or str(value(raw['building'])) != '1' or str(value(raw['section'])) != '3':
            continue
        if value(raw['status']) != 'available':
            continue
        layout, props, floor = (value(raw[k]) for k in ('layout', 'properties', 'floor'))
        if not all(isinstance(x, dict) for x in (layout, props, floor)):
            continue
        if value(props.get('name')) != 'Офисное помещение' or value(layout.get('type')) != 'non-residential':
            continue
        identity = value(raw['id'])
        uuid = str(value(raw['uuid']) or '')
        number = value(raw['number'])
        level, on_floor = value(floor.get('number')), value(raw['number_on_floor'])
        area = num(value(layout.get('area')))
        price = num(value(raw.get('discount_cost'))) or num(value(raw['cost']))
        ppm = num(value(raw.get('discount_meter_cost'))) or num(value(raw.get('meter_cost')))
        if (not identity or not re.fullmatch(r'[0-9A-Fa-f-]{36}', uuid) or not number
                or not level or not on_floor or not area or not price):
            raise ValueError('Emotion: неполная карточка офиса')
        path = (f'/emotion/office-premises/0-komnatnaja/korpus-1/sekcija-3/'
                f'etazh-{level}/nomer-{on_floor}/{uuid}')
        row = dict(lot_id=str(number), lot_name='Офис', area=area, floor=int(level),
                   price_total=price, price_m2=ppm, status='В продаже',
                   url=urljoin(CATALOG, path),
                   flags='Источник: корпус 1, секция 3')
        if identity in found and found[identity] != row:
            raise ValueError('Emotion: конфликт повторных карточек')
        found[identity] = row
    if not found:
        raise ValueError('Emotion: офисы корпуса 1, секции 3 не найдены')
    return list(found.values())


def run(target):
    result = Result(target)
    try:
        for row in parse_catalog(get(CATALOG).content):
            result.add(**row)
    except Exception as exc:
        result.error = str(exc)
    return result
