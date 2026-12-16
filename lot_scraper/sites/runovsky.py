"""Карточки офисов RUNOVSKY 14 на публичной странице."""
import re
from bs4 import BeautifulSoup
from core import get, num, Result


def parse(html):
    soup = BeautifulSoup(html, 'lxml')
    lots = {}
    for group in soup.select('.tn-group'):
        atoms = [a.get_text(' ', strip=True) for a in group.select('.tn-atom')]
        if 'Увидеть детали' not in atoms:
            continue
        ids = [a for a in atoms if re.fullmatch(r'R-\d+(?:-\d+)?', a)]
        prices = [a for a in atoms if re.fullmatch(r'[\d\s]+\s*₽', a)]
        areas = [a for a in atoms if re.fullmatch(r'[\d.,]+\s*м\s*2', a)]
        floors = [a for a in atoms if re.fullmatch(r'\d+', a)]
        if not (len(ids) == len(prices) == len(areas) == len(floors) == 1):
            raise ValueError('Неоднозначная карточка RUNOVSKY')
        area = re.match(r'[\d.,]+', areas[0])[0]
        row = dict(lot_id=ids[0], price_total=num(prices[0]), area=num(area), floor=int(floors[0]))
        if ids[0] in lots and lots[ids[0]] != row:
            raise ValueError('Конфликт карточек RUNOVSKY')
        lots[ids[0]] = row
    return list(lots.values())


def run(t):
    result = Result(t)
    try:
        rows = parse(get(t['url'], retries=1, timeout=20).content)
        if not rows:
            raise ValueError('Карточки RUNOVSKY не найдены')
        for row in rows:
            result.add(**row, lot_name='Офис', status='В продаже', url=t['url'])
        result.notes.append('Выгрузка неполная: страница содержит подборку карточек, полный каталог не подтверждён')
    except Exception as exc:
        result.error = str(exc)
    return result
