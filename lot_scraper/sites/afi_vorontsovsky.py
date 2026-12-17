"""AFI Park Воронцовский: офисный корпус 2, официальный каталог AFI."""
import re
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from core import Result, get, num

PROJECT_URL = 'https://afi-development.com/project/bc-afi-park'
PROJECT_ID = '00000000-0000-0000-0000-000000071159'


def catalog_link(content):
    soup = BeautifulSoup(content, 'lxml')
    for link in soup.select('a[href]'):
        match = re.search(r'Смотреть\s+(\d+)\s+офис', link.get_text(' ', strip=True), re.I)
        if not match:
            continue
        url = urljoin(PROJECT_URL, link['href'])
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        if (parsed.hostname != 'afi-development.com' or parsed.path != '/commerce'
                or query.get('project') != [PROJECT_ID] or query.get('type') != ['Офис']):
            raise ValueError('AFI Park: изменился адрес каталога')
        return url, int(match[1])
    raise ValueError('AFI Park: не найден счётчик офисов')


def parse_catalog(content, expected):
    soup = BeautifulSoup(content, 'lxml')
    cards = soup.select('a.product-card__header-link')
    if not expected or len(cards) != expected:
        raise ValueError(f'AFI Park: получено {len(cards)} карточек из {expected}')
    rows, seen = [], set()
    for link in cards:
        card = link.find_parent(class_='product-card')
        heading = link.select_one('.product-name h6')
        price = link.select_one('.block h5')
        identity = re.fullmatch(r'/commerce/([0-9a-fA-F-]{36})', link.get('href', ''))
        title = heading.get_text(' ', strip=True) if heading else ''
        area = re.fullmatch(r'Офис,\s*([\d.,]+)\s*м²', title, re.I)
        text = card.get_text(' ', strip=True) if card else ''
        floor = re.search(r'Этаж\s*(\d+)\s*/\s*21\b', text, re.I)
        number = re.search(r'№\s*([\w/-]+)', text)
        ppm = re.search(r'([\d\s]+)\s*₽/м²', text)
        value = num(price.get_text(' ', strip=True)) if price else None
        if (not identity or identity[1] in seen or not area or not floor or not number
                or not value or 'Бизнес-центр AFI PARK 2' not in text):
            raise ValueError('AFI Park: карточка не соответствует офисному корпусу')
        seen.add(identity[1])
        rows.append(dict(lot_id=number[1], lot_name='Офис', area=num(area[1]), floor=int(floor[1]),
                         status='В продаже', price_total=value, price_m2=num(ppm[1]) if ppm else None,
                         url=urljoin(PROJECT_URL, link['href'])))
    if len({r['lot_id'] for r in rows}) != len(rows):
        raise ValueError('AFI Park: повторяющиеся номера офисов')
    return rows


def run(target):
    result = Result(target)
    try:
        url, count = catalog_link(get(PROJECT_URL).content)
        rows = parse_catalog(get(url).content, count)
        for row in rows:
            result.add(**row)
    except Exception as exc:
        result.error = str(exc)
    return result
