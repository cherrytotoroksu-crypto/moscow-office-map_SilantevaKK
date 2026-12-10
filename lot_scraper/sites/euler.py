"""Выбор помещений на сайте «Эйлера». Площади в SVG частично переведены в контуры."""
import re
from hashlib import sha256
from urllib.parse import urljoin
from xml.etree import ElementTree

from bs4 import BeautifulSoup

from core import Result, get, num


# Номера, площади офисов и террас сверены по отрисованным инфоблокам.
# Если застройщик перерисует карточку, сведения о площади требуют повторной сверки.
CARDS = {
    '/2_floor_205': ('2 205', 83.8, None, 'd7554e324f53459b982a6d904272d074ea58902a2076628ddd96efa854d48508'),
    '/4_floor_202': ('4 202', 119.6, 245, 'ecb05b1a25f4dc5fbf791adbfc4c7d2af1eb5b0fb62749a0da5e904b2e70d513'),
    '/14_floor_201_1': ('14 201.1', 260.26, None, 'fbf590eb42d6e6c660c7a789bc69f6d0b2ffc7cc9407703ac3315cb108cbd81d'),
    '/14_floor_201_2': ('14 201.2', 415.57, None, 'bc4abbd778490cfab457c863408693bce4dee5e83031eb875728484a2ad59236'),
    '/15_floor_201_1': ('15 201.1', 262.23, None, '2f80fe13b83daa016c00eb03d5ba4cd87cd6c6c58c4838a45679fe39f46b150b'),
}
FLOOR_LINK = re.compile(r'/([1-9]\d*)_floor')
LOT_LINK = re.compile(r'/([1-9]\d*)_floor_\d+(?:_\d+)?')
AMOUNT = re.compile(r'\d{1,3}(?:\s\d{3}){2,}')
PRICE_POSITION = re.compile(r'translate\(-?\d+(?:\.\d+)?[ ,]+(-?\d+(?:\.\d+)?)\)')


def _links(page, pattern):
    return list(dict.fromkeys(a['href'] for a in page.select('a[href]') if pattern.fullmatch(a['href'])))


def _price(drawing):
    prices = []
    for element in ElementTree.fromstring(drawing).findall('.//{*}text'):
        value = ' '.join(''.join(element.itertext()).split())
        position = PRICE_POSITION.fullmatch(element.get('transform', ''))
        if AMOUNT.fullmatch(value) and position:
            prices.append((float(position[1]), num(value)))
    if len(prices) not in (1, 2):
        raise ValueError('Не распознана цена на инфографике')
    prices.sort()
    return prices[-1][1], prices[0][1] if len(prices) == 2 else None


def _read_lot(url, path):
    floor = int(LOT_LINK.fullmatch(path)[1])
    number, area, terrace, fingerprint = CARDS[path]
    page = BeautifulSoup(get(url, timeout=12, retries=2).content, 'lxml')
    if not any(a.get_text(' ', strip=True) == 'Условия покупки' for a in page.select('a[href]')):
        raise ValueError('В карточке отсутствуют условия покупки')
    info = page.select_one('.t396__elem[data-field-top-value="115"]'
                           '[data-field-left-value="80"] img[data-original]')
    if not info or not re.fullmatch(r'https://static\.tildacdn\.com/[^?#]+\.svg', info['data-original']):
        raise ValueError('Инфографика с параметрами офиса не найдена')
    source = info['data-original']
    drawing = get(source, timeout=12, retries=2).content
    if sha256(drawing).hexdigest() != fingerprint:
        raise ValueError('Инфографика изменилась, нужно сверить параметры')
    price, previous_price = _price(drawing)
    flags = []
    if previous_price and previous_price > price:
        flags.append(f'Цена до скидки {previous_price:,.0f} ₽'.replace(',', ' '))
    if terrace:
        flags.append(f'Цена за лот с террасой. Площадь офиса {area:g} м², террасы {terrace:g} м²')
    return dict(lot_id=number, lot_name='Офис', area=area, floor=floor, price_total=price,
                terrace=terrace, status='В продаже', url=url, flags='; '.join(flags) or None,
                terrace_source=source if terrace else None,
                terrace_evidence='Площадь террасы на инфографике офиса' if terrace else None)


def run(target):
    result = Result(target)
    try:
        home = BeautifulSoup(get(target['url'], timeout=15, retries=2).content, 'lxml')
        floors = _links(home, FLOOR_LINK)
        if not floors:
            raise ValueError('В выборе помещений не найдены страницы этажей')
    except (RuntimeError, ValueError) as exc:
        result.error = str(exc)
        return result

    for floor in floors:
        try:
            page = BeautifulSoup(get(urljoin(target['url'], floor), timeout=12, retries=2).content, 'lxml')
        except RuntimeError as exc:
            result.notes.append(str(exc))
            continue
        paths = [path for path in _links(page, LOT_LINK) if path.startswith(floor + '_')]
        if not paths:
            result.notes.append(f'{floor}: отсутствуют ссылки на карточки')
        for path in paths:
            if path not in CARDS:
                result.notes.append(f'{path}: требуется сверка назначения и параметров')
                continue
            try:
                result.add(**_read_lot(urljoin(target['url'], path), path))
            except (RuntimeError, ValueError, ElementTree.ParseError) as exc:
                result.notes.append(f'{path}: {exc}')
    if not result.lots:
        result.error = 'Не удалось подтвердить офисы в публичных карточках «Эйлера»'
    return result
