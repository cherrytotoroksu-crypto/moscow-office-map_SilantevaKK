"""Официальный визуальный каталог бизнес-парка Переделкино."""
import json
import math
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from core import Result, get, num

CATALOG = 'https://peredelkino-park.ru/vizualnyj-vybor/building-1'
LIST = 'https://peredelkino-park.ru/vybor-po-parametram/'


def parse_listing(html, building):
    soup = BeautifulSoup(html, 'html.parser')
    cards = soup.select('.table-row-content')
    if not cards:
        raise ValueError('Переделкино: список предложений не найден')
    total = re.search(r'(\d+)\s+помещени[йяе]', soup.get_text(' ', strip=True), re.I)
    if total and int(total[1]) != len(cards):
        raise ValueError('Переделкино: официальный список загружен не полностью')
    result, seen = [], set()
    for card in cards:
        def cell(name):
            tag = card.select_one('.w-cell-' + name)
            return tag.get_text(' ', strip=True).replace('№', '').strip() if tag else ''

        if cell('building') != str(building) or cell('type').casefold() not in ('офис', 'office'):
            continue
        number = cell('num')
        link = card.select_one('a[href]')
        url = urljoin(LIST, link['href']) if link else ''
        parsed = urlparse(url)
        if (not number or number in seen or parsed.scheme != 'https' or parsed.netloc != 'peredelkino-park.ru'
                or not parsed.path.startswith('/vybor-po-parametram/ofis-')):
            raise ValueError('Переделкино: неверная или повторная карточка списка')
        seen.add(number)
        area = re.match(r'[\d\s]+(?:[.,]\d+)?', cell('sq'))
        price_text = cell('price')
        price = num(price_text) if re.search(r'млн|₽', price_text) else None
        if price and 'млн' in price_text:
            price *= 1_000_000
        floor = cell('floor')
        if not area or not floor.isdigit() or not num(area[0]):
            raise ValueError('Переделкино: отсутствуют площадь или этаж списка')
        result.append(dict(number=number, url=url, area=num(area[0]), floor=int(floor),
                           price=price, finish=cell('finishing') or None))
    return result


def parse_detail(html, expected, building):
    tag = BeautifulSoup(html, 'html.parser').select_one('script#__NUXT_DATA__')
    if not tag:
        raise ValueError('Переделкино: данные карточки отсутствуют')
    data = json.loads(tag.string)
    matches = [x for x in data if isinstance(x, dict) and 'real_price_c' in x and 'price_mln_display' in x]
    if len(matches) != 1:
        raise ValueError('Переделкино: карточка не определена однозначно')
    row = {k: data[v] for k, v in matches[0].items() if isinstance(v, int) and 0 <= v < len(data)}
    if (str(row.get('num')) != expected or str(row.get('building')) != str(building)
            or row.get('project') != 'Переделкино' or row.get('type') not in ('офис', 'office')
            or str(row.get('forsale')) != '1' or row.get('salecomment') != 'Y' or row.get('currency') != 'rub'):
        raise ValueError('Переделкино: параметры карточки не совпали со списком')
    floor = row.get('floor')
    if isinstance(floor, list) and len(floor) == 1:
        floor = data[floor[0]]
    try:
        area, price, floor = float(row['sq']), float(row['real_price_rub']), int(floor)
    except (ValueError, TypeError, KeyError):
        raise ValueError('Переделкино: неверная цена, площадь или этаж') from None
    if not math.isfinite(area) or not math.isfinite(price) or area <= 0 or price <= 0:
        raise ValueError('Переделкино: цена или площадь не подтверждены')
    return dict(lot_id=expected, area=area, floor=floor, price_total=price,
                price_m2=price / area, finish=row.get('finishing'))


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
        from browser import public_peredelkino_pages
        building = str(target['sub_id']).lstrip('0')
        if building not in ('1', '2', '3', '4'):
            raise ValueError('Переделкино: неизвестный корпус')
        listing = public_peredelkino_pages([LIST])[0]
        if isinstance(listing, Exception):
            raise listing
        cards = parse_listing(listing, building)
        if not cards:
            result.notes.append('В официальном списке нет офисов выбранного корпуса, остаток требует проверки')
            return result
        pages = public_peredelkino_pages([c['url'] for c in cards])
        failures = 0
        for index, card in enumerate(cards):
            try:
                if index >= len(pages):
                    raise ValueError('Карточка не получена')
                page = pages[index]
                if isinstance(page, Exception):
                    raise page
                row = parse_detail(page, card['number'], building)
                result.add(**row, lot_name='Офис', status='В продаже', url=card['url'],
                           flags='Возможны альтернативные планировки, сверить пересечения')
            except Exception as exc:
                failures += 1
                result.notes.append(f"{card['number']}: {exc}")
                result.add(lot_id=card['number'], area=card['area'], floor=card['floor'],
                           price_total=card['price'], finish=card['finish'], lot_name='Офис',
                           status='В продаже', url=card['url'],
                           flags='Данные списка, цена округлена сайтом; точная карточка требует проверки')
        result.notes.append('Использован официальный список Переделкино')
        result.notes.append('выгрузка неполная: пересечения целых блоков и частей требуют проверки')
    except Exception as exc:  # noqa: BLE001
        result.error = str(exc)
    return result
