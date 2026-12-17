"""Публичный каталог офисов Dominanta КУБ (код qoob)."""
from math import ceil

from core import Result, get, num
from finishes import from_fields

API = 'https://d-a.ru/ajax/flats/'
CATALOG = 'https://d-a.ru/projects/offices/qoob/choose/#/list/offices'
PAGE_SIZE = 30


def parse_page(data, page):
    if not isinstance(data, dict) or not isinstance(data.get('data'), list):
        raise ValueError('КУБ: некорректный ответ каталога')
    if int(data.get('page', 0)) != page:
        raise ValueError('КУБ: неверный номер страницы')
    count = int(data['count'])
    if count < 0:
        raise ValueError('КУБ: неверное количество офисов')
    rows = []
    for lot in data['data']:
        if (lot.get('type') != 'Офис' or str(lot.get('object')) != '673'
                or (lot.get('project') or {}).get('code') != 'qoob'):
            raise ValueError('КУБ: лот другого проекта или типа')
        area, price = num(lot.get('sq')), num(lot.get('real_price'))
        if not lot.get('id') or not lot.get('num') or not area or not price:
            raise ValueError('КУБ: отсутствуют номер, площадь или цена')
        building = lot.get('building')
        if building not in ('Q', 'B'):
            raise ValueError('КУБ: неизвестный корпус офиса')
        name = f"Офис №{lot['num']}"
        if building in ('Q', 'B'):
            name += f', корпус {building}'
        status = 'Забронирован' if lot.get('reserved') == 'Y' else 'В продаже'
        rows.append((str(lot['id']), dict(lot_id=str(lot['id']), lot_name=name,
                     area=area, floor=int(lot['floor']), price_total=price,
                     price_m2=num(lot.get('price_sqm')), status=status, url=CATALOG,
                     **from_fields(lot, CATALOG))))
    return count, rows


def run(target):
    result = Result(target)
    try:
        building = target.get('qoob_building')
        if building not in ('Q', 'B'):
            raise ValueError('КУБ: корпус не указан')
        rows, seen, count, page = [], set(), None, 1
        while True:
            params = {'filter[project_code]': 'qoob', 'filter[profile]': 'Офис',
                      'filter[type]': 'Офис', 'page': page, 'cnt': PAGE_SIZE, 'sort[price]': 1}
            total, batch = parse_page(get(API, params=params).json(), page)
            if count is None:
                count = total
            elif total != count:
                raise ValueError('КУБ: количество лотов изменилось во время выгрузки')
            for identity, row in batch:
                if identity in seen:
                    raise ValueError('КУБ: повторяющиеся лоты')
                seen.add(identity)
                rows.append(row)
            if page >= max(1, ceil(count / PAGE_SIZE)):
                break
            page += 1
        if len(rows) != count:
            raise ValueError(f'КУБ: получено {len(rows)} из {count} офисов')
        for row in rows:
            if row['lot_name'].endswith('корпус ' + building):
                result.add(**row)
        if count and not result.lots:
            result.complete_empty = True
    except Exception as exc:
        result.error = str(exc)
    return result
