"""Офисы особняка на Тишинском бульваре по публичным карточкам Sminex."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import re
import xml.etree.ElementTree as ET

from core import Result, get
from sites.sminex_cards import SITEMAP, _card_key, parse_card

PROJECT = 'Тишинский бульвар'


def catalog_urls(xml):
    root = ET.fromstring(xml)
    if not root.tag.endswith('urlset'):
        raise ValueError('Sminex: неизвестный формат карты сайта')
    urls = []
    for node in root.iter():
        if node.tag.endswith('loc') and node.text:
            url = node.text.strip()
            key = _card_key(url)
            if key and re.fullmatch(r'/podbor-nedvizhimosti/tishinskiy-b-ofis-[a-z0-9-]+', key):
                urls.append(url)
    if not urls:
        raise ValueError('Sminex: нет офисных карточек Тишинского в карте сайта')
    return list(dict.fromkeys(urls))


def run(target):
    result = Result(target)
    if target.get('sminex_project') != PROJECT:
        result.error = 'Sminex: неверный проект для особняка на Тишинском'
        return result
    try:
        urls = catalog_urls(get(SITEMAP, timeout=15, retries=1).content)
    except Exception as exc:  # noqa: BLE001
        result.error = str(exc)
        return result

    def fetch(url):
        try:
            page = get(url, timeout=15, retries=1, status_codes=(200, 404, 410))
            if page.status_code != 200 or _card_key(page.url) != _card_key(url):
                return None, 'карточка недоступна или перенаправлена'
            lot = parse_card(page.content, url, PROJECT)
            return lot, 'в продаже' if lot else 'закрытая карточка'
        except Exception as exc:  # noqa: BLE001
            return None, str(exc)

    counts = Counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for lot, status in pool.map(fetch, urls):
            counts[status] += 1
            if lot:
                result.add(**lot)
    result.notes.append(f'Sminex: проверено карточек карты сайта {len(urls)}')
    result.notes.extend(f'{status}: {count}' for status, count in counts.items())
    if any(status not in ('в продаже', 'закрытая карточка') for status in counts):
        result.notes.append('выгрузка неполная: часть карточек Sminex требует проверки')
    if not result.lots:
        result.error = 'Sminex: нет подтверждённых свободных офисов'
    return result
