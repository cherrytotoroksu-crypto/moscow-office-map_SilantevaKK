"""Upside Tech: опубликованные карточки и статусы помещений из данных Nuxt."""
import json
import re
from collections import Counter
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from core import Result, get, num
from finishes import finish_fields


def parse_catalog(html, url):
    soup = BeautifulSoup(html, 'lxml')
    script = soup.select_one('script#__NUXT_DATA__')
    if script is None or not script.string:
        raise ValueError('Upside Tech: отсутствуют данные о статусах')
    data = json.loads(script.string)
    identity_fields = ('projectCode', 'building', 'number', 'roomType', 'status')
    units = {}
    for entry in data:
        if not isinstance(entry, dict) or not all(key in entry for key in identity_fields):
            continue
        project, building, number, kind, status = (data[entry[key]] for key in identity_fields)
        if project != 'upside-tech':
            continue
        identity = (building, number)
        unit = (kind, status, data[entry['finishing']] if 'finishing' in entry else None)
        if identity in units and units[identity] != unit:
            raise ValueError(f'Upside Tech: противоречивые данные о лоте {building}, {number}')
        units[identity] = unit

    cards = soup.select('article.realty-chooser-lot--list')
    shown = re.search(r'Показано\s+(\d+)\s+из\s+(\d+)', soup.get_text(' ', strip=True))
    if not shown or int(shown[2]) != len(cards):
        raise ValueError(f'Upside Tech: получено {len(cards)} карточек из {shown[2] if shown else "неизвестно"}')

    rows, statuses, seen = {}, Counter(), set()
    for card in cards:
        layout = card.select_one('.realty-chooser-lot__layout')
        detail = card.select_one('a[aria-label^="Открыть лот №"][href]')
        if not layout or not detail:
            raise ValueError('Upside Tech: отсутствуют поля карточки или ссылка на лот')
        parts = list(layout.stripped_strings)
        building = next((text for text in parts if text in ('Корпус Альфа', 'Корпус Бета')), None)
        number = detail['aria-label'].removeprefix('Открыть лот №').strip()
        identity = (building, number)
        if identity not in units or identity in seen:
            raise ValueError(f'Upside Tech: не сопоставлена карточка {building}, {number}')
        seen.add(identity)
        kind, status, finish = units[identity]
        if kind != 'office':
            continue
        statuses[(building, status)] += 1
        if status != 'AVAILABLE':
            continue
        text = layout.get_text(' ', strip=True)
        area = re.search(r'([\d\s.,]+)\s+м²', text)
        floor = re.search(r'Этаж\s+(\d+)\s+из', text)
        if not area or not floor or not num(area[1]):
            raise ValueError(f'Upside Tech: нет этажа или площади у офиса {building}, {number}')
        price = next((num(value) for value in parts if re.fullmatch(r'[\d\s]+\s*(?:₽|руб\.?)', value)), None)
        lot_url = urljoin(url, detail['href'].split('?', 1)[0])
        finishing = finish_fields('Без отделки' if finish == 'Нет' else finish, lot_url)
        if finish == 'Нет':
            finishing['finish_evidence'] = 'Отделка: Нет'
        rows[identity] = dict(lot_id=number, lot_name='Офис', area=num(area[1]), floor=int(floor[1]),
                              price_total=price, status='В продаже', url=lot_url,
                              flags='цена по запросу' if 'Цена по запросу' in parts else None, **finishing)
    if not statuses:
        raise ValueError('Upside Tech: в подборе не распознаны офисные карточки')
    return rows, statuses


def run(t):
    result = Result(t)
    building = t['upside_tech_building']
    try:
        rows, statuses = parse_catalog(get(t['url']).content, t['url'])
        counts = {status: count for (house, status), count in statuses.items() if house == building}
        if not counts:
            raise ValueError(f'Upside Tech: корпус {building} отсутствует в каталоге')
        for (house, _), row in rows.items():
            if house == building:
                result.add(**row)
        # The complete catalogue contains office cards for this building.
        # Unknown statuses must remain subject to review.
        result.complete_empty = not result.lots and set(counts) <= {'UNAVAILABLE', 'SOLD', 'RESERVED', 'BOOKED'}
        result.notes.append('Статусы офисных карточек в каталоге: ' +
                            ', '.join(f'{status} — {count}' for status, count in sorted(counts.items())))
    except (RuntimeError, ValueError, TypeError, KeyError, IndexError) as exc:
        result.error = str(exc)
    return result
