"""«Энтузиаст»: каталог и сведения об офисах с сайта «Объекта Гарант»."""
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode, urljoin, urlparse


def _same_catalog_host(base, url):
    origin, destination = urlparse(base), urlparse(url)
    return destination.scheme == 'https' and destination.netloc == origin.netloc

from bs4 import BeautifulSoup

from core import Result, get, num
from finishes import finish_fields


def catalog_links(base, tower=None):
    filters = {'msoption|purpose': 'Офисы'}
    if tower:
        filters['msoption|tower'] = tower
    url = base + '?' + urlencode(filters)
    pages, links = set(), {}
    while url:
        if not _same_catalog_host(base, url):
            raise ValueError('Энтузиаст: страница каталога ведёт на другой сайт')
        if url in pages or len(pages) >= 100:
            raise ValueError('Энтузиаст: цикл или превышен лимит страниц')
        pages.add(url)
        soup = BeautifulSoup(get(url).text, 'lxml')
        grid = soup.select_one('#mse2_results')
        if grid is None:
            raise ValueError('Энтузиаст: не найден список помещений')
        for card in grid.select('.card'):
            link = card.select_one('a.card-btn[href]')
            title = card.select_one('.card-title')
            office = re.fullmatch(r'Офис\s*№\s*(.+)', title.get_text(strip=True) if title else '')
            if not link or not office:
                raise ValueError(f'Энтузиаст: некорректная карточка в выдаче {url}')
            detail = urljoin(base, link['href'])
            if not _same_catalog_host(base, detail):
                raise ValueError('Энтузиаст: карточка ведёт на другой сайт')
            if detail in links:
                raise ValueError(f'Энтузиаст: повторная карточка {detail}')
            links[detail] = office.group(1)
        next_control = soup.select_one('.pagination-list li.control:last-child a[href]')
        next_href = next_control['href'] if next_control else ''
        url = urljoin(base, next_href) if next_href else None
    return links


def parse_detail(html, url, expected_number, tower):
    soup = BeautifulSoup(html, 'lxml')
    description = soup.select_one('main .block-desc')
    name = soup.select_one('main h1.title')
    title = soup.title.get_text(strip=True) if soup.title else ''
    office = re.fullmatch(r'Офис\s*№\s*(.+)', title)
    canonical = soup.select_one('link[rel=canonical][href]')
    if not description or not office or office.group(1) != expected_number or not canonical or canonical['href'] != url:
        raise ValueError(f'Энтузиаст: не открылась карточка офиса №{expected_number}: {url}')
    fields = {}
    for item in description.select('li'):
        label = item.select_one('.products-page-subtitle')
        value = item.select_one('.products-page-desc')
        if label and value:
            fields[label.get_text(' ', strip=True)] = value.get_text(' ', strip=True)
    if fields.get('Башня') != tower:
        raise ValueError(f'Энтузиаст: карточка №{expected_number} не относится к секции {tower}')
    status = fields.get('Статус', '').casefold()
    if not status:
        raise ValueError(f'Энтузиаст: отсутствует статус офиса №{expected_number}')
    if status != 'свободно':
        return None
    area = num(fields.get('Площадь', '').split('м', 1)[0])
    floor = fields.get('Этаж', '')
    if not area or area < 0 or not re.fullmatch(r'-?\d+', floor):
        raise ValueError(f'Энтузиаст: нет корректной площади или этажа офиса №{expected_number}')
    price = num(fields.get('Цена') or fields.get('Стоимость'))
    flags = []
    if not price:
        flags.append('цена на сайте не опубликована')
    if name and name.get_text(strip=True) != title:
        flags.append(f'заголовок карточки «{name.get_text(strip=True)}» расходится с номером в каталоге и <title>')
    return dict(lot_id=expected_number, lot_name='Офис', area=area, floor=int(floor),
                status='В продаже', price_total=price, url=url,
                flags='; '.join(flags) or None,
                **finish_fields(fields.get('Состояние помещения'), url),
                object_metadata={'Адрес': 'Москва, шоссе Энтузиастов, 12', 'Класс': 'B+'})


def run(target):
    result = Result(target)
    tower = target['enthusiast_tower']

    def load(entry):
        url, number = entry
        try:
            response = get(url, timeout=15, status_codes=(200, 404, 410))
            if response.status_code != 200:
                return None, f'№{number} (HTTP {response.status_code})'
            return parse_detail(response.text, url, number, tower), None
        except Exception as exc:  # noqa: BLE001
            return None, f'№{number}: {exc}'

    try:
        links = catalog_links(target['url'], tower)
        with ThreadPoolExecutor(max_workers=3) as pool:
            rows = list(pool.map(load, links.items()))
        for row, _ in rows:
            if row is not None:
                result.add(**row)
        result.notes.append(f'Проверены все карточки секции {tower}: {len(links)}, свободно {len(result.lots)}')
        missing = [label for _, label in rows if label]
        if missing:
            result.notes.append('выгрузка неполная: карточки сняты или недоступны: ' + ', '.join(missing))
    except (RuntimeError, ValueError) as exc:
        result.error = str(exc)
    return result
