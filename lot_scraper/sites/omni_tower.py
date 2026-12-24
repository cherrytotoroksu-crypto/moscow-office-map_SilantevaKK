"""Официальный каталог Omni Tower. Цены берём из карточек, без округления."""
import json
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from core import get, num, Result
from lot_attributes import structured_fields

CATALOG = 'https://omnitower.moscow/offices/'


def parse_catalog(html, target):
    soup = BeautifulSoup(html, 'html.parser')
    expected = None
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text())
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict) and data.get('@type') == 'ItemList' and 'офис' in str(data.get('name', '')).lower():
            expected = int(data['numberOfItems'])
            break
    if expected is None or expected <= 0:
        raise ValueError('Omni Tower: нет контрольного числа офисов в каталоге')
    result = Result(target)
    seen = set()
    for card in soup.select('div.object.relative'):
        title = card.select_one('.object-title h4')
        match = re.fullmatch(r'Офис\s*№\s*(\d+)', title.get_text(' ', strip=True) if title else '')
        if not match:
            raise ValueError('Omni Tower: неизвестная структура карточки')
        number = match[1]
        if number in seen:
            raise ValueError('Omni Tower: повтор номера ' + number)
        seen.add(number)
        link = card.select_one('a[href*="/offices/"]')
        url = urljoin(CATALOG, link['href']) if link else ''
        if urlparse(url).hostname != 'omnitower.moscow':
            raise ValueError('Omni Tower: неверная ссылка на офис')
        area = num(card.get('data-square'))
        floors = str(card.get('data-floor') or '').split(',')
        floor = num(floors[0]) if len(floors) == 1 else ','.join(floors)
        prices = [num(span.get_text(' ', strip=True)) for span in card.select('span')
                  if re.fullmatch(r'[\d\s\u00a0]+\s*₽', span.get_text(' ', strip=True))]
        on_request = 'Стоимость по запросу' in card.get_text(' ', strip=True)
        if not area or not floor or (not on_request and (len(prices) != 1 or not prices[0])):
            raise ValueError('Omni Tower: нет площади, этажа или точной цены для ' + number)
        attrs = structured_fields({}, url)
        price = None if on_request else prices[0]
        result.add(lot_id=number, lot_name='Офис', area=area, floor=floor,
                   price_total=price, price_m2=round(price / area) if price else None,
                   status='В продаже', url=url, source=CATALOG,
                   record_type='многоэтажный блок' if len(floors) > 1 else None,
                   flags='Цена по запросу' if on_request else None, **attrs)
    if len(seen) != expected:
        raise ValueError(f'Omni Tower: получено {len(seen)} из {expected} офисов')
    return result


def run(target):
    try:
        response = get(CATALOG, timeout=40)
        response.encoding = 'utf-8'
        return parse_catalog(response.text, target)
    except Exception as exc:
        result = Result(target)
        result.error = str(exc)
        return result
