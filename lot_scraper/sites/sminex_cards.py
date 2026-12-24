"""Проверка известных ссылок на офисы Sminex по публичным карточкам застройщика."""
import json
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

import openpyxl
from bs4 import BeautifulSoup

from build_39 import svod_path
from core import Result, get, normalize_sub_id, num
from finishes import finish_fields
from lot_attributes import structured_fields

SITEMAP = 'https://www.sminex.com/sitemap/roompicker/sitemap.xml'
SITEMAP_SLUGS = {'Мануфактура XIX': 'manufaktura-xix'}


def sitemap_root(content):
    """HTTP 200 can contain a protection page instead of the sitemap."""
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        sample = content[:4096].lower()
        if b'gorizontal-vertikal' in sample:
            raise ValueError('Sminex: карта сайта закрыта защитной страницей (HTTP 200)') from exc
        if b'<html' in sample or b'<!doctype html' in sample:
            raise ValueError('Sminex: вместо карты сайта получен HTML') from exc
        raise ValueError('Sminex: некорректный XML карты сайта') from exc
    if not root.tag.endswith('urlset'):
        raise ValueError('Sminex: неизвестный формат карты сайта')
    return root


def fetch_cards(fetch, urls, workers):
    """Повторяем только сетевые сбои, не ошибки разбора и запреты доступа."""
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(fetch, urls))
    transient = re.compile(r': (?:ConnectionError|ReadTimeout|ConnectTimeout|HTTP 5\d\d)$')
    retry = [i for i, (_, status) in enumerate(results) if transient.search(status)]
    if retry:
        time.sleep(2)
        with ThreadPoolExecutor(max_workers=min(3, workers)) as pool:
            for i, result in zip(retry, pool.map(fetch, (urls[i] for i in retry))):
                results[i] = result
    return results


def _card_key(url):
    parsed = urlparse(url)
    if parsed.scheme == 'https' and parsed.netloc in {'sminex.com', 'www.sminex.com'}:
        path = parsed.path.rstrip('/')
        if re.fullmatch(r'/podbor-nedvizhimosti/[^/]+-ofis-[^/]+', path):
            return path
    return None


def _q3_card_urls(target):
    workbook = openpyxl.load_workbook(svod_path(), read_only=True, data_only=True)
    try:
        rows = workbook['Продажа Q3 NEW'].values
        header = next(rows)
        p, b, u = (header.index(name) for name in ('ID проекта', 'SubID корпуса', 'Ссылка'))
        return list(dict.fromkeys(row[u].strip() for row in rows
                                  if row[p] == target['project_id'] and normalize_sub_id(row[b]) == target['sub_id']
                                  and isinstance(row[u], str) and _card_key(row[u].strip())))
    finally:
        workbook.close()


def _sitemap_card_urls(target):
    slug = SITEMAP_SLUGS.get(target.get('sminex_project'))
    if not slug:
        raise ValueError('Sminex: проект не сопоставлен с картой сайта')
    root = sitemap_root(get(SITEMAP).content)
    urls = []
    for node in root.iter():
        if not node.tag.endswith('loc') or not node.text:
            continue
        key = _card_key(node.text.strip())
        if key and re.fullmatch(r'/podbor-nedvizhimosti/' + re.escape(slug) + r'-ofis-[a-z0-9-]+', key):
            urls.append(node.text.strip())
    if not urls:
        raise ValueError('Sminex: в карте сайта нет офисных карточек проекта')
    return list(dict.fromkeys(urls))


def parse_card(html, url, project):
    soup = BeautifulSoup(html, 'lxml')
    title = soup.select_one('h1[class*="header-card_title__"]')
    heading = title.get_text(' ', strip=True) if title else ''
    number = re.fullmatch(r'Офис\s+(?:№\s*)?(.+)', heading, re.I)
    label = soup.select_one('[class*="header-card_uptitle__"]')
    if not number or not label or label.get_text(' ', strip=True) != project:
        raise ValueError('Не найдена карточка офиса проекта')

    fields = {}
    flags = []
    for block in soup.select('[class*="header-card_infoBlock__"]'):
        name = block.select_one('[class*="header-card_infoTitle__"]')
        value = block.select_one('[class*="header-card_infoValue__"]')
        if name and value:
            fields[name.get_text(' ', strip=True)] = value.get_text(' ', strip=True)
        for condition in block.select('[class*="header-card_installmentSubheader__"]'):
            flags.append(condition.get_text(' ', strip=True))
    if fields.get('Стоимость', '').casefold() in {'забронирован', 'забронировано', 'продан', 'продано'}:
        return None

    offers = []
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.get_text())
        except ValueError:
            continue
        if isinstance(data, dict) and data.get('@type') == 'Offer' and _card_key(data.get('url') or '') == _card_key(url):
            offers.append(data)
    if len(offers) != 1:
        raise ValueError('Не найдена публикация этого лота')
    offer = offers[0]
    availability = str(offer.get('availability', '')).rstrip('/').rsplit('/', 1)[-1]
    if availability in {'OutOfStock', 'SoldOut', 'Discontinued'}:
        return None
    if availability != 'InStock':
        raise ValueError('Наличие лота требует сверки')

    area = re.match(r'^([\d\s]+(?:[.,]\d+)?)\s*м', fields.get('Площадь', ''))
    floor_link = soup.select_one('a[class*="detail-card-header_returnButton__"]')
    floor = re.fullmatch(r'(\d+)-й этаж', floor_link.get_text(' ', strip=True)) if floor_link else None
    price = offer.get('price')
    if not area or not num(area[1]) or not floor or not isinstance(price, (int, float)) or price <= 0:
        raise ValueError('В карточке отсутствуют точная площадь, этаж или цена')
    terrace = {}
    for label, key in [('Терраса', 'terrace'), ('Площадь террасы', 'terrace_area')]:
        if fields.get(label):
            terrace[key] = fields[label]
    attributes = structured_fields(terrace, url)
    if attributes.get('flags'):
        flags.append(attributes.pop('flags'))
    return dict(lot_id=number[1], lot_name='Офис', area=num(area[1]), floor=int(floor[1]),
                price_total=price, status='В продаже', url=url, flags='; '.join(dict.fromkeys(flags)) or None,
                **attributes,
                **(finish_fields(fields['Отделка'], url) if fields.get('Отделка') else {}))


def run(target):
    result = Result(target)
    try:
        urls = _sitemap_card_urls(target)
    except Exception as exc:
        result.error = str(exc)
        return result
    if not urls:
        result.error = 'В Q3 нет ссылок на карточки проекта Sminex'
        return result

    def fetch(url):
        try:
            page = get(url, timeout=12, retries=2, status_codes=(200, 404, 410))
            if page.status_code != 200:
                return None, f'{url}: HTTP {page.status_code}'
            if _card_key(page.url) != _card_key(url):
                return None, f'перенаправление с карточки {url} → {page.url}'
            lot = parse_card(page.content, url, target['sminex_project'])
            return lot, 'в продаже' if lot else 'бронь или закрытая карточка'
        except (RuntimeError, ValueError) as exc:
            return None, str(exc)

    counts = Counter()
    for lot, status in fetch_cards(fetch, urls, 4):
        counts[status] += 1
        if lot:
            result.add(**lot)
    result.notes.append(f'Проверены {len(urls)} офисных ссылок из карты сайта Sminex')
    result.notes.extend(f'{status}: {count}' for status, count in counts.items())
    if any(status not in ('в продаже', 'бронь или закрытая карточка') for status in counts):
        result.notes.append('выгрузка неполная: часть карточек карты сайта требует проверки')
    if not result.lots:
        result.error = 'По известным ссылкам не подтверждено ни одного свободного офиса'
    return result
