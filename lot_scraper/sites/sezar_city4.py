"""Офисы Сити-4. Корпус определяется по карточке, ID лота берётся из URL."""
import re
from functools import lru_cache
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup
from core import get, num, Result
from lot_attributes import card_fields

LIST = 'https://sezar-group.ru/commercial?project=city4'


def parse_card(html, url):
    soup = BeautifulSoup(html, 'html.parser')
    text = soup.get_text(' ', strip=True)
    corpus = re.search(r'Корпус\s*[:№]?\s*([БАBA])(?!\w)', text, re.I)
    area = re.search(r'Офис\s*,\s*([\d\s.,]+)\s*м[²2]', text, re.I)
    if not corpus or not area:
        raise ValueError('нет корпуса или площади офиса')
    block = corpus.group(1).upper().translate(str.maketrans('AB', 'АБ'))
    floor = re.search(r'Этаж\s*[:№]?\s*(\d+)', text, re.I)
    number = re.search(r'Номер\s*[:№]?\s*([\w/-]+)', text, re.I)
    price = re.search(r'([\d\s\u00a0]+)\s*₽', text)
    return block, dict(lot_id=url.rstrip('/').split('/')[-1],
                       area=num(area.group(1)), floor=int(floor.group(1)) if floor else None,
                       price_total=num(price.group(1)) if price else None, status='В продаже',
                       lot_name='Офис' + (' №' + number.group(1) if number else ''), url=url, **card_fields(soup, url))


@lru_cache(maxsize=1)
def catalog():
    response = get(LIST, timeout=35)
    soup = BeautifulSoup(response.text, 'html.parser')
    urls = set()
    for link in soup.select('a[href]'):
        url = urljoin(LIST, link['href'])
        parts = urlsplit(url)
        if parts.hostname == 'sezar-group.ru' and re.fullmatch(r'/projects/city4/commercial/\d+/?', parts.path):
            urls.add('https://sezar-group.ru' + parts.path.rstrip('/'))
    if not urls:
        raise ValueError('Сити-4: ссылки на карточки не найдены')
    cards, errors = [], []
    for url in sorted(urls):
        try:
            cards.append(parse_card(get(url, timeout=35).text, url))
        except Exception as exc:
            errors.append(f'{url}: {exc}')
    return cards, errors


def run(t):
    r = Result(t)
    try:
        cards, errors = catalog()
        for block, row in cards:
            if block == t.get('city4_block', 'Б'):
                r.add(**row)
        if errors:
            r.error = f'Неполная выгрузка Сити-4: {len(errors)} карточек не прочитано. ' + errors[0]
        if not r.lots and not r.error:
            r.error = 'Сити-4: не подтверждены лоты указанного корпуса'
        if r.lots and not r.error:
            r.notes.append('Выгрузка неполная: полнота каталога и статусы требуют проверки на сайте')
    except Exception as exc:
        r.error = str(exc)
    return r
