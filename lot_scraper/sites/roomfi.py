"""roomfi.ru: агрегатор объявлений. Используем только как источник по проектам, у которых нет читаемого сайта застройщика,
и только объявления с пометкой «от собственника» (для QOOB это застройщик Dominanta).
Страница объекта отдаёт карточки обычным HTML (class="off-card"), 30 штук на страницу, дальше ?page=N.
Это объявления, а не номера лотов: lot_id = номер объявления Roomfi, ссылка ведёт на него. Номера лота и этажа плана в карточке нет, этаж берём из «N-й этаж из M».
Цена в объявлении может не совпадать с прайсом застройщика, поэтому в пометки идёт «источник: Roomfi»."""
import re, time, html
import requests
from core import HEAD, num, Result, get

MAX_PAGES = 12
PAUSE = 1.5


def _get(url):
    last = None
    for i in range(3):
        try:
            r = get(url, headers=HEAD, timeout=40, retries=1)
            if r.status_code == 200:
                return r.text
            last = f'HTTP {r.status_code}'
        except Exception as e:                           # noqa: BLE001
            last = type(e).__name__
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f'{url}: {last}')


def parse_cards(page):
    cards = []
    for part in re.split(r'(?=<div class="off-card )', page)[1:]:
        end = part.find('<div class="row off-bottom-btns">')
        p = part[:end] if end > 0 else part
        href = re.search(r'href="(/place/(\d+)/)"', p)
        title = re.search(r'Продажа\s*([\d.,]+)\s*м', p)
        price = re.search(r'<span class="text-bold h4 line-height-md">([\d\s\xa0&nbsp;]+)</span>', p)
        floor = re.search(r'(-?\d+)-й этаж из (\d+)', html.unescape(p))
        own = 'от собственника' in p
        when = re.search(r'<span class="off-time">([^<]+)</span>', p)
        if not (href and title and price):
            continue
        cards.append(dict(id=href.group(2), url='https://roomfi.ru' + href.group(1), area=num(title.group(1)),
                          price=num(re.sub(r'\D', '', html.unescape(price.group(1)))), floor=int(floor.group(1)) if floor else None,
                          own=own, when=when.group(1).strip() if when else None))
    return cards


def run(t):
    r = Result(t)
    base = t['roomfi_url'].split('?')[0]
    seen, claimed = {}, None
    try:
        for p in range(1, MAX_PAGES + 1):
            page = _get(base if p == 1 else f'{base}?page={p}')
            if claimed is None:
                m = re.search(r'Найдено\s*(\d+)\s*предложени', html.unescape(page).replace('\xa0', ' '))
                claimed = int(m.group(1)) if m else None
            new = [c for c in parse_cards(page) if c['id'] not in seen]
            if not new:
                break
            for c in new:
                seen[c['id']] = c
            if claimed and len(seen) >= claimed:
                break
            time.sleep(PAUSE)
    except Exception as e:                               # noqa: BLE001
        r.error = str(e)[:200]
        return r
    skipped = 0
    for c in seen.values():
        if t.get('roomfi_owner_only', True) and not c['own']:
            skipped += 1
            continue
        flags = ['источник: объявление Roomfi от собственника']
        if c['when']:
            flags.append('опубликовано: ' + c['when'])
        r.add(lot_id=c['id'], lot_name='Офис', area=c['area'], floor=c['floor'], status='В продаже', price_total=c['price'],
              price_m2=round(c['price'] / c['area']) if c['price'] and c['area'] else None, url=c['url'], flags='; '.join(flags))
    if skipped:
        r.notes.append(f'пропущено объявлений не от собственника: {skipped}')
    if claimed and claimed != len(seen):
        r.notes.append(f'сайт заявил {claimed} предложений, получено {len(seen)}')
        if len(seen) < claimed:
            r.error = f'получено {len(seen)} из {claimed} предложений'
    return r
