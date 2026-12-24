"""КОРП.Нагатинская. Цена без скидки берётся из old_price при активной скидке."""
import requests
from core import Result, num
from finishes import finish_fields
from lot_attributes import structured_fields
from timeout_policy import request_timeout

ENDPOINT = 'https://korp-akvilon.ru/api/commercial/filter/real-estates'
PROJECT = '6c794e12-457e-499b-a35a-bc6433474b72'
COMPLEX = 'abb13271-9262-4818-9805-462f6366d66b'
BUILDING = 'КОРП.Нагатинская 1 очередь П1 корпус'
FINISH = {'finished': 'Готовая отделка'}


def load_catalog():
    filters = [
        {'id': 'status', 'type': 'system', 'filter_type': 'select', 'value': ['free']},
        {'id': 'complex_id', 'type': 'system', 'filter_type': 'select', 'value': [COMPLEX]},
        {'id': 'offer_type', 'type': 'system', 'filter_type': 'select', 'value': ['sale']},
    ]
    rows, seen = [], set()
    for offset in range(0, 1600, 16):
        response = requests.post(ENDPOINT, json={'project_id': PROJECT, 'filters': filters,
            'order_by': None, 'limit': 16, 'offset': offset}, timeout=request_timeout(30))
        response.raise_for_status()
        batch = response.json()
        if not isinstance(batch, list) or len(batch) > 16:
            raise ValueError('КОРП: некорректная страница')
        for item in batch:
            uid = item.get('id')
            if not uid or uid in seen or item.get('complex_id') != COMPLEX:
                raise ValueError('КОРП: повтор ID или другой проект')
            if item.get('status') != 'free' or 'sale' not in (item.get('offer_types') or []):
                raise ValueError('КОРП: неподтверждённый статус продажи')
            seen.add(uid)
            rows.append(item)
        if len(batch) < 16:
            return rows
    raise ValueError('КОРП: превышен предел страниц')


def parse_catalog(rows, target):
    result = Result(target)
    numbers = set()
    for item in rows:
        if item.get('purpose') != 'office':
            continue
        if item.get('building_number') != BUILDING:
            result.notes.append('Выгрузка неполная: обнаружен другой корпус КОРП.Нагатинская')
            continue
        number = item.get('number')
        area = num(item.get('total_area'))
        price = num(item.get('old_price') if item.get('has_discount') else item.get('price'))
        if not number or number in numbers or not area or not price or price <= 0:
            raise ValueError('КОРП: нет уникального номера, площади или цены до скидки')
        numbers.add(number)
        attrs = structured_fields(item, target['url'])
        label = FINISH.get(item.get('finishing_type'))
        if label:
            attrs.update(finish_fields(label, target['url']))
            attrs['finish_evidence'] = 'finishing_type=' + item['finishing_type'] + ' (чистовая отделка на сайте)'
        result.add(lot_id=number, lot_name='Офис', area=area, floor=item.get('floor_number'),
                   status='В продаже', price_total=price, price_m2=round(price / area),
                   url=target['url'], flags='Цена до скидки (old_price)' if item.get('has_discount') else None,
                   **attrs)
    return result


def run(target):
    result = Result(target)
    try:
        result = parse_catalog(load_catalog(), target)
        if not result.lots:
            result.error = 'КОРП.Нагатинская: нет подтверждённых офисов, требуется проверка'
    except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
        result.error = str(exc)
    return result
