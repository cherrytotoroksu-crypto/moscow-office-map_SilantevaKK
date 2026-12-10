"""ЭОН: официальный Bitrix-каталог eon-bc.ru, PAGEN_N из кнопки подгрузки."""
import re
from urllib.parse import urlencode, urljoin

from bs4 import BeautifulSoup
from core import Result, get, num
from finishes import finish_fields, normalize_finish

_cache = {}


def parse_page(html, base):
    soup = BeautifulSoup(html, 'lxml')
    rows = []
    for card in soup.select('article.office-directory-item'):
        link = card.select_one('a.office-card-link[href]')
        number = card.select_one('.eon-office-number')
        price = card.select_one('.price')
        text = card.get_text(' | ', strip=True)
        area = re.search(r'Офис\s+([\d\s.,]+)\s*м', link.get_text(' ', strip=True) if link else '')
        floor = re.search(r'Этаж\s+(\d+)', text)
        building = re.search(r'(\d+)\s+корпус', text)
        if not link or not number or not area or not floor or not building:
            raise ValueError('ЭОН: изменилась структура карточки, обязательные поля не найдены')
        finish = next((part.strip() for part in text.split('|') if normalize_finish(part)), None)
        rows.append({'lot_id': number.get_text(strip=True), 'lot_name': link.get_text(' ', strip=True),
                     'area': num(area.group(1)), 'floor': int(floor.group(1)), 'building': building.group(1),
                     'price_total': num(price.get_text()) if price else None,
                     'url': urljoin(base, link['href']), **finish_fields(finish, urljoin(base, link['href']))})
    match = re.search(r'Найдено\s+(\d+)\s+офис', soup.get_text(' ', strip=True))
    more = soup.select_one('.office-directory-load-more')
    next_page = None
    if more:
        next_page = ('PAGEN_' + (more.get('data-nav-num') or '1'), more.get('data-next-page'))
        if not str(next_page[1]).isdigit():
            raise ValueError('ЭОН: не найден номер следующей страницы')
    return rows, int(match.group(1)) if match else None, next_page


def _load(base):
    if base in _cache:
        return _cache[base]
    url, rows, seen, pages, total = base, [], set(), set(), None
    while url:
        if url in pages or len(pages) >= 100:
            raise ValueError('ЭОН: цикл пагинации')
        pages.add(url)
        batch, expected, next_page = parse_page(get(url).text, base)
        total = expected if expected is not None else total
        new = [row for lid, row in {row['lot_id']: row for row in batch}.items() if lid not in seen]
        if not new and (next_page or total):
            raise ValueError('ЭОН: пустая или повторная страница каталога')
        seen.update(row['lot_id'] for row in new)
        rows += new
        url = base + ('&' if '?' in base else '?') + urlencode({next_page[0]: next_page[1]}) if next_page else None
    if total is not None and total != len(rows):
        raise ValueError(f'ЭОН: сайт заявил {total}, получено {len(rows)} уникальных лотов')
    _cache[base] = rows
    return rows


def run(t):
    result = Result(t)
    try:
        rows = _load(t['url'])
        for row in rows:
            if row['building'] == str(t['eon_building']):
                result.add(**{key: value for key, value in row.items() if key != 'building'}, status='В продаже')
        result.notes.append(f'Каталог ЭОН: {len(rows)} уникальных офисов по всем корпусам')
    except Exception as exc:
        result.error = str(exc)
    return result
