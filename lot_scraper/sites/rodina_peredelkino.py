"""Офисный каталог Родина Переделкино с проверкой детальных страниц."""
from concurrent.futures import ThreadPoolExecutor
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from core import Result, get, num

BASE = 'https://rodina-peredelkino.ru'
CATALOG = BASE + '/offices/'


def _fields(text):
    ident = re.search(r'№\s*([\w/-]+)', text)
    floor = re.search(r'(\d+)\s*этаж', text, re.I) or re.search(r'этаж\s*(\d+)', text, re.I)
    area = re.search(r'([\d.,]+)\s*м²', text)
    price = re.search(r'([\d\s\xa0]+)\s*₽', text)
    if not all((ident, floor, area, price)) or 'Офис' not in text:
        raise ValueError('Родина Переделкино: неполная карточка офиса')
    return dict(lot_id=ident[1], floor=int(floor[1]), area=num(area[1]), price_total=num(price[1]))


def parse_catalog(html):
    soup = BeautifulSoup(html, 'lxml')
    rows = {}
    for card in soup.select('.cards-container a.card'):
        href = urljoin(CATALOG, card.get('href') or '')
        parsed = urlparse(href)
        if parsed.netloc != 'rodina-peredelkino.ru' or not re.fullmatch(r'/offices/[a-z0-9-]+/', parsed.path):
            raise ValueError('Родина Переделкино: неизвестная ссылка офиса')
        row = _fields(card.get_text(' ', strip=True))
        if row['lot_id'] in rows:
            raise ValueError('Родина Переделкино: повтор номера офиса')
        rows[row['lot_id']] = (row, href)
    if not rows:
        raise ValueError('Родина Переделкино: каталог офисов не найден')
    return list(rows.values())


def parse_detail(html):
    soup = BeautifulSoup(html, 'lxml')
    page = soup.select_one('.card-page')
    if not page:
        raise ValueError('Родина Переделкино: страница офиса не найдена')
    selectors = ('.breadcrumb', '.card-unit-title-container', '.card-unit-description-container', '.card-row-price')
    fields = [page.select_one(selector) for selector in selectors]
    if not all(fields):
        raise ValueError('Родина Переделкино: неполная страница офиса')
    crumb, title, description, price = (field.get_text(' ', strip=True) for field in fields)
    floor = re.search(r'этаж\s*(\d+)', description, re.I)
    if not floor:
        raise ValueError('Родина Переделкино: этаж не найден')
    return _fields(f'{crumb} | {title} | этаж {floor[1]} | {price}')


def run(target):
    result = Result(target)
    try:
        rows = parse_catalog(get(CATALOG, timeout=15, retries=1).content)

        def verify(pair):
            row, url = pair
            page = get(url, timeout=15, retries=1)
            if page.url.rstrip('/') != url.rstrip('/') or parse_detail(page.content) != row:
                raise ValueError('Родина Переделкино: каталог и карточка расходятся ' + row['lot_id'])
            return row, url

        with ThreadPoolExecutor(max_workers=4) as pool:
            verified = list(pool.map(verify, rows))
        for row, url in verified:
            result.add(**row, lot_name='Офис', status='В продаже', url=url)
        result.notes.append(f'Родина Переделкино: сверено карточек {len(verified)}')
    except Exception as exc:  # noqa: BLE001
        result.error = str(exc)
    return result
