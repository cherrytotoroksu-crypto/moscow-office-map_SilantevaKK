"""Офисный каталог Rail.A. Комбинации этажей исключаются при доказанном пересечении."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from core import Result, get, num

CATALOG = 'https://raila.ru/params'


def parse_catalog(content):
    soup = BeautifulSoup(content, 'lxml')
    cards = soup.select('a[href^="/premises/"]')
    if not cards:
        raise ValueError('Rail.A: карточки не найдены')
    rows, seen = [], set()
    for card in cards:
        href = card.get('href', '')
        if not re.fullmatch(r'/premises/\d+', href) or href in seen:
            raise ValueError('Rail.A: неверная или повторная ссылка')
        seen.add(href)
        title = card.select_one('[class$="__title"]')
        price = card.select_one('[class$="__currentPrice"]')
        ppm = card.select_one('[class$="__pricePerSquareMeter"]')
        details = card.select_one('[class$="__details"]')
        heading = title.get_text(' ', strip=True) if title else ''
        detail = details.get_text(' ', strip=True) if details else ''
        area = re.fullmatch(r'Офис\s*,\s*([\d.,]+)\s*м²', heading, re.I)
        number = re.search(r'№\s*([\d.]+)', detail)
        floor = re.search(r'(\d+)(?:\s*[-–]\s*(\d+))?\s*этаж', detail)
        total = num(price.get_text(' ', strip=True)) if price else None
        if not (area and number and floor and total):
            raise ValueError('Rail.A: неполная карточка офиса')
        rows.append(dict(lot_id=number[1], lot_name='Офис', area=num(area[1]),
                         floor=int(floor[1]), last_floor=int(floor[2] or floor[1]),
                         price_total=total, price_m2=num(ppm.get_text(' ', strip=True)) if ppm else None,
                         status='В продаже', url=urljoin(CATALOG, href)))
    singles = {r['floor']: r for r in rows if r['floor'] == r['last_floor']
               and r['lot_id'] == f"{r['floor']}.{r['floor']}"}
    filtered = []
    for row in rows:
        start, end = row['floor'], row['last_floor']
        if start != end:
            parts = [singles.get(f) for f in range(start, end + 1)]
            if (not all(parts) or abs(sum(x['area'] for x in parts) - row['area']) > .01
                    or abs(sum(x['price_total'] for x in parts) - row['price_total']) > 1):
                raise ValueError('Rail.A: пересечение составного лота требует проверки')
            continue
        row.pop('last_floor')
        filtered.append(row)
    if len({r['lot_id'] for r in filtered}) != len(filtered):
        raise ValueError('Rail.A: повторяющиеся номера')
    return filtered


def run(target):
    result = Result(target)
    try:
        for row in parse_catalog(get(CATALOG).content):
            result.add(**row)
    except Exception as exc:
        result.error = str(exc)
    return result
