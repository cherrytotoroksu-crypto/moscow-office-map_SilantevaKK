"""Официальный визуальный каталог бизнес-парка Переделкино."""
import json
import math

from bs4 import BeautifulSoup
from core import Result, get

CATALOG = 'https://peredelkino-park.ru/vizualnyj-vybor/building-1'


def parse_catalog(html, building):
    if str(building) not in ('1', '2', '3'):
        raise ValueError('Переделкино: неизвестный корпус')
    tag = BeautifulSoup(html, 'html.parser').select_one('script#__NUXT_DATA__')
    if not tag:
        raise ValueError('Переделкино: данные каталога отсутствуют')
    data = json.loads(tag.string)
    if not isinstance(data, list):
        raise ValueError('Переделкино: неизвестный формат каталога')

    def deref(index):
        if not isinstance(index, int) or not 0 <= index < len(data):
            raise ValueError('Переделкино: неверная ссылка в каталоге')
        return data[index]

    # В Nuxt одновременно могут быть общий кэш и каталог выбранного корпуса.
    # Предпочитаем явно названный каталог корпуса из данных страницы.
    catalogs = []
    try:
        page_data = deref(deref(data[1]['data'])[1])
        scoped = page_data.get('flats-building-' + str(building))
        if scoped is not None:
            catalogs = [deref(scoped)]
    except (IndexError, KeyError, TypeError, AttributeError):
        pass
    if not catalogs:
        catalogs = [item for item in data if isinstance(item, dict)
                    and 'units' in item and 'count' in item]
    if len(catalogs) != 1:
        raise ValueError('Переделкино: каталог помещений не найден однозначно')
    catalog = catalogs[0]
    indices = deref(catalog['units'])
    count = deref(catalog['count'])
    if not isinstance(indices, list) or not isinstance(count, int) or len(indices) != count or not indices:
        raise ValueError('Переделкино: неполный каталог')

    rows = {}
    buildings = set()
    for index in indices:
        item = deref(index)
        if not isinstance(item, dict):
            raise ValueError('Переделкино: неверная карточка помещения')
        fields = ('id', 'project', 'building', 'type', 'forsale', 'num', 'floor',
                  'sq', 'real_price_rub', 'currency', 'finishing', 'salecomment')
        row = {key: deref(item[key]) for key in fields if key in item}
        if row.get('project') != 'Переделкино':
            raise ValueError('Переделкино: посторонний проект')
        buildings.add(str(row.get('building')))
        if (str(row.get('building')) != str(building) or row.get('type') not in ('офис', 'office')
                or str(row.get('forsale')) != '1' or row.get('salecomment') != 'Y'):
            continue
        if row.get('currency') != 'rub':
            raise ValueError('Переделкино: неизвестная валюта')
        ident = str(row.get('num') or '')
        if not ident or not row.get('id'):
            raise ValueError('Переделкино: нет номера офиса')
        try:
            area = float(row.get('sq') or 0)
            price = float(row.get('real_price_rub') or 0)
            floor = row.get('floor')
            if isinstance(floor, list):
                if len(floor) != 1:
                    raise ValueError('Переделкино: неоднозначный этаж')
                floor = floor[0]
            floor = int(floor)
        except (ValueError, TypeError):
            raise ValueError('Переделкино: неверные параметры офиса') from None
        if not math.isfinite(area) or not math.isfinite(price):
            raise ValueError('Переделкино: неверная площадь или цена')
        if area <= 0 or price <= 0:
            continue
        # Номер сохраняется в исходном виде. Суффиксы могут обозначать
        # разные помещения, даже когда площади и цены совпадают.
        if ident in rows:
            raise ValueError('Переделкино: конфликт номера офиса')
        rows[ident] = dict(lot_id=ident, area=area, floor=floor,
                                price_total=price, price_m2=price / area,
                                finish=row.get('finishing'))
    if str(building) not in buildings:
        raise ValueError('Переделкино: корпус отсутствует в каталоге')
    return list(rows.values())


def run(target):
    result = Result(target)
    try:
        # Все страницы визуального выбора содержат общий каталог.
        # Номер корпуса берётся из отдельного subid, подтверждённого классификатором.
        building = str(target['sub_id']).lstrip('0')
        url = CATALOG.replace('building-1', 'building-' + building)
        rows = parse_catalog(get(url, timeout=25, retries=2).text, building)
        for row in rows:
            result.add(**row, lot_name='Офис', status='В продаже',
                       flags='Проверить пересечения альтернативных планировок',
                       url=url)
        result.notes.append('выгрузка неполная: Переделкино содержит альтернативные планировки; '
                            'пересечения целых блоков и частей требуют проверки')
    except Exception as exc:  # noqa: BLE001
        result.error = str(exc)
    return result
