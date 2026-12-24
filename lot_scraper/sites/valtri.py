"""Каталог продаж VÁLTRI из серверных данных сайта проекта."""
import json
import math
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from core import Result, get

BASE = 'https://valtri.moscow'
CATALOG = BASE + '/offices'


def _chunks(html):
    soup = BeautifulSoup(html, 'lxml')
    prefix = 'self.__next_f.push('
    for tag in soup.select('script'):
        text = tag.string or ''
        if not text.startswith(prefix) or not text.endswith(')'):
            continue
        try:
            data = json.loads(text[len(prefix):-1])
        except ValueError:
            continue
        if isinstance(data, list) and len(data) > 1 and isinstance(data[1], str):
            yield data[1]


def _objects(html, marker):
    decoder = json.JSONDecoder()
    for chunk in _chunks(html):
        start = 0
        while (pos := chunk.find(marker, start)) >= 0:
            pos += len(marker)
            value, end = decoder.raw_decode(chunk[pos:])
            yield value
            start = pos + end


def parse_catalog(html):
    lists = list(_objects(html, '"data":{"list":'))
    if len(lists) != 1 or not isinstance(lists[0], list) or not lists[0]:
        raise ValueError('VÁLTRI: список офисов не найден')
    by_id = {}
    for row in lists[0]:
        if not isinstance(row, dict):
            raise ValueError('VÁLTRI: некорректная запись')
        ident = row.get('id')
        if not isinstance(ident, int) or ident <= 0 or not row.get('number'):
            raise ValueError('VÁLTRI: отсутствует номер предложения')
        for key in ('square', 'price', 'priceM'):
            value = row.get(key)
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ValueError('VÁLTRI: отсутствует площадь или цена')
        if ident in by_id:
            previous = by_id[ident]
            if any(previous.get(k) != row.get(k) for k in ('number', 'square', 'price', 'priceM', 'terrace')):
                raise ValueError('VÁLTRI: противоречивые данные одного предложения')
        else:
            by_id[ident] = row
    return list(by_id.values())


def parse_detail(html, row):
    # В каталоге многоэтажный блок повторён по этажам. Диапазон берём из карточки.
    details = [obj for obj in _objects(html, '"data":')
               if isinstance(obj, dict) and obj.get('number') == row['number']
               and 'square' in obj and 'price' in obj and 'floor' in obj]
    if len(details) != 1:
        raise ValueError('VÁLTRI: карточка предложения не подтверждена')
    detail = details[0]
    if any(detail.get(k) != row.get(k) for k in ('square', 'price', 'priceM', 'terrace')):
        raise ValueError('VÁLTRI: каталог и карточка расходятся')
    return detail


def run(target):
    result = Result(target)
    try:
        rows = parse_catalog(get(CATALOG, timeout=15, retries=1).text)
    except Exception as exc:  # noqa: BLE001
        result.error = str(exc)
        return result
    offers = []
    failures = []
    for row in rows:
        url = CATALOG + '/' + str(row['id'])
        try:
            page = get(url, timeout=15, retries=1)
            if urlparse(page.url).netloc != 'valtri.moscow' or page.url.rstrip('/') != url:
                raise ValueError('VÁLTRI: перенаправление с карточки')
            detail = parse_detail(page.text, row)
        except Exception as exc:  # noqa: BLE001
            failures.append(f'{row["number"]}: {exc}')
            continue
        offers.append((row, detail, url))
    if failures:
        result.notes.append('выгрузка неполная: карточки не подтверждены ' + '; '.join(failures))
    for row, detail, url in offers:
        result.add(lot_id=str(row['number']), lot_name='Офис', area=row['square'],
                   floor=detail['floor'], price_total=row['price'], price_m2=row['priceM'],
                   status='В продаже', url=url, terrace=row.get('terrace'),
                   terrace_evidence='Площадь террасы в карточке VÁLTRI' if row.get('terrace') else None)
    result.notes.append(f'VÁLTRI: подтверждено предложений {len(offers)}')
    return result
