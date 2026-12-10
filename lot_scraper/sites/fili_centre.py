"""Публичная карточка эксклюзивного отдела продаж Fili Centre (NF Group)."""
import re

from bs4 import BeautifulSoup

from core import Result, get, num


def parse_page(html):
    soup = BeautifulSoup(html, 'lxml')
    section = soup.select_one('#catalog.catalog')
    if not section or 'Продажа помещений в БЦ Fili Center' not in section.get_text(' ', strip=True):
        raise ValueError('Fili Centre: раздел продажи не найден')

    offers = []
    for card in section.select('.catalog__card'):
        title = card.select_one('.card__title')
        if not title:
            continue
        heading = ' '.join(title.stripped_strings)
        match = re.fullmatch(r'Офис\s+([\d\s.,]+)\s*м²,\s*[-−]1\s*[-–−]\s*10\s+этаж\s*[-–]\s*Фили Центр',
                             heading, re.I)
        if not match or not card.find(string=lambda text: text.strip() == 'Только в NF GROUP'):
            continue
        price = card.select_one('.card__price')
        price_text = price.get_text(' ', strip=True) if price else ''
        price_total = num(price_text) if re.fullmatch(r'[\d\s.,]+\s*(?:₽|руб\.?)', price_text) else None
        area = num(match[1])
        if not area:
            raise ValueError('Fili Centre: не распознана площадь предложения')
        offers.append(dict(lot_name='Здание целиком', area=area, price_total=price_total,
                           record_type='Здание',
                           flags='Карточка эксклюзивного отдела продаж NF Group, этажи −1–10'))
    if len(offers) != 1:
        raise ValueError(f'Fili Centre: ожидалась одна карточка здания, найдено {len(offers)}')
    return offers[0]


def run(target):
    result = Result(target)
    try:
        result.add(**parse_page(get(target['url']).content), status='В продаже', url=target['url'])
    except Exception as exc:
        result.error = str(exc)
    return result
