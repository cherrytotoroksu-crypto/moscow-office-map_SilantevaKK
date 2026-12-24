"""Проверка видимых предложений RUNOVSKY 14 по карточкам и деталям."""
import re
from bs4 import BeautifulSoup

from core import Result, get, num


def _fields(atoms, detail=False):
    ids = [a for a in atoms if re.fullmatch(r'R-\d+(?:-\d+)?', a)]
    areas = [a for a in atoms if re.fullmatch(r'[\d.,]+\s*м\s*2', a)]
    floors = [a for a in atoms if re.fullmatch(r'\d+', a)]
    if detail:
        prices = [atoms[i + 1] for i, a in enumerate(atoms[:-1]) if a == 'Цена']
    else:
        prices = [a for a in atoms if re.fullmatch(r'[\d\s]+\s*₽', a)]
    if not (len(ids) == len(areas) == len(floors) == len(prices) == 1):
        raise ValueError('RUNOVSKY: неоднозначная карточка')
    return dict(lot_id=ids[0], area=num(re.match(r'[\d.,]+', areas[0])[0]),
                floor=int(floors[0]), price_total=num(prices[0]))


def parse(html):
    soup = BeautifulSoup(html, 'lxml')
    cards, details = {}, {}
    for group in soup.select('.tn-group'):
        atoms = [a.get_text(' ', strip=True) for a in group.select('.tn-atom')]
        atoms = [a for a in atoms if a]
        if 'Увидеть детали' in atoms:
            row = _fields(atoms)
            if row['lot_id'] in cards and cards[row['lot_id']] != row:
                raise ValueError('RUNOVSKY: конфликт карточек')
            cards[row['lot_id']] = row
        elif 'Заказать звонок' in atoms and 'Цена' in atoms:
            record = group.find_parent(id=re.compile(r'^rec\d+$'))
            if not record:
                raise ValueError('RUNOVSKY: не найдена запись деталей')
            atoms = [a.get_text(' ', strip=True) for a in record.select('.tn-atom')]
            row = _fields([a for a in atoms if a], detail=True)
            details.setdefault(row['lot_id'], []).append(row)
    # Some collection buttons and their card fields belong to different Tilda
    # groups. Follow each published button to its explicitly linked popup.
    popups = {p.get('data-tooltip-hook'): p for p in soup.select('[data-tooltip-hook^="#zeropopup"]')
              if re.fullmatch(r'#zeropopup\d+', p.get('data-tooltip-hook', ''))}
    for button in soup.select('a[href^="#zeropopup"]'):
        if button.get_text(' ', strip=True) != 'Увидеть детали':
            continue
        popup = popups.get(button.get('href'))
        if not popup:
            raise ValueError('RUNOVSKY: нет деталей для кнопки коллекции')
        record_ids = popup.get('data-popup-rec-ids', '').split(',')
        records = [soup.find(id=rid.strip()) for rid in record_ids if rid.strip()]
        if not records or any(record is None for record in records):
            raise ValueError('RUNOVSKY: запись деталей отсутствует')
        atoms = [a.get_text(' ', strip=True) for record in records for a in record.select('.tn-atom')]
        row = _fields([a for a in atoms if a], detail=True)
        ident = row['lot_id']
        if ident in cards and cards[ident] != row:
            raise ValueError(f'RUNOVSKY: конфликт карточки и деталей {ident}')
        cards[ident] = row
        details.setdefault(ident, []).append(row)
    if not cards:
        raise ValueError('RUNOVSKY: видимые предложения не найдены')
    for ident, card in cards.items():
        if not any(detail == card for detail in details.get(ident, [])):
            raise ValueError(f'RUNOVSKY: детали {ident} не совпадают с карточкой')
        if not card['area'] or not card['price_total']:
            raise ValueError(f'RUNOVSKY: нет площади или цены {ident}')
    return list(cards.values())


def run(target):
    result = Result(target)
    try:
        try:
            rows = parse(get(target['url'], retries=1, timeout=20).content)
        except Exception as exc:
            # JS-каталог может отсутствовать в исходном HTML.
            from browser import render
            html = render(target['url'], 'a[href^="#zeropopup"]')
            rows = parse(html)
            result.notes.append(f'Использован Chrome/Chromium после сбоя HTML: {type(exc).__name__}')
        for row in rows:
            result.add(**row, lot_name='Офис', status='В продаже', url=target['url'])
        result.notes.append('Выгрузка неполная: подтверждены видимые карточки RUNOVSKY; '
                            'полный текущий остаток не раскрыт')
    except Exception as exc:  # noqa: BLE001
        result.error = str(exc)
    return result
