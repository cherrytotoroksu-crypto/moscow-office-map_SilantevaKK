"""Офисные предложения ДЦ «Лужнецкий» по официальным карточкам Sminex."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import re
import xml.etree.ElementTree as ET

from core import Result, get
from sites.sminex_cards import SITEMAP, _card_key, parse_card

PROJECT = 'Лужнецкий'


def catalog_urls(xml):
    root = ET.fromstring(xml)
    if not root.tag.endswith('urlset'):
        raise ValueError('Sminex: неизвестный формат карты сайта')
    urls = []
    for node in root.iter():
        if node.tag.endswith('loc') and node.text:
            url = node.text.strip()
            key = _card_key(url)
            if key and re.fullmatch(r'/podbor-nedvizhimosti/luzhnetskiy-ofis-[a-z0-9-]+', key):
                urls.append(url)
    if not urls:
        raise ValueError('Sminex: нет офисных карточек Лужнецкого')
    return list(dict.fromkeys(urls))


def nonoverlapping(lots):
    """Не считать объединённый блок одновременно с его отдельными офисами."""
    parsed = [(lot, set(re.findall(r'О(\d+)', lot['lot_id'], re.I))) for lot in lots]
    singles = set().union(*(ids for _, ids in parsed if len(ids) == 1))
    result, conflicts = [], []
    used = set(singles)
    for lot, ids in parsed:
        if not ids:
            conflicts.append(lot['lot_id'])
        elif len(ids) == 1:
            result.append(lot)
        elif ids & used:
            conflicts.append(lot['lot_id'])
        else:
            result.append(lot)
            used.update(ids)
    return result, conflicts


def run(target):
    result = Result(target)
    if target.get('sminex_project') != PROJECT:
        result.error = 'Sminex: неверный проект Лужнецкий'
        return result
    try:
        urls = catalog_urls(get(SITEMAP, timeout=15, retries=1).content)
    except Exception as exc:  # noqa: BLE001
        result.error = str(exc)
        return result

    # Этажи представлены также отдельными офисами и пересекаются с ними.
    floors = [u for u in urls if '/luzhnetskiy-ofis-etazh-' in u]
    urls = [u for u in urls if u not in floors]

    def fetch(url):
        try:
            page = get(url, timeout=15, retries=1, status_codes=(200, 404, 410))
            if page.status_code in (404, 410):
                return None, 'карточка удалена'
            if _card_key(page.url) != _card_key(url):
                if page.url.rstrip('/') == 'https://www.sminex.com/podbor-nedvizhimosti':
                    return None, 'перенаправлено в общий каталог'
                return None, 'неожиданное перенаправление'
            lot = parse_card(page.content, url, PROJECT)
            return lot, 'в продаже' if lot else 'закрытая карточка'
        except Exception as exc:  # noqa: BLE001
            return None, 'ошибка: ' + str(exc)

    counts, lots = Counter(), []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for lot, status in pool.map(fetch, urls):
            counts[status] += 1
            if lot:
                lots.append(lot)
    lots, conflicts = nonoverlapping(lots)
    for lot in lots:
        result.add(**lot)
    result.notes.append(f'Sminex: офисных ссылок {len(urls)}, альтернативных этажей исключено {len(floors)}')
    result.notes.extend(f'{status}: {count}' for status, count in counts.items())
    if conflicts or any(status.startswith('ошибка:') or status == 'неожиданное перенаправление' for status in counts):
        result.notes.append('выгрузка неполная: проверить пересечения или недоступные карточки')
    if conflicts:
        result.notes.append('Пересечения: ' + ', '.join(conflicts))
    if not result.lots:
        result.error = 'Sminex: нет подтверждённых свободных офисов Лужнецкого'
    return result
