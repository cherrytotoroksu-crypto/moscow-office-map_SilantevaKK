"""lightcity.moscow/catalog: список «Списком» отдаётся сервером прямо в HTML (JSON-запросов нет). Карточка: «№ 01-05-10 | цена ₽ |
Площадь | 202,91 м2 | Этаж | 5 / 17 | Цена за м2 | 459 000₽». Каждый лот в разметке встречается дважды — по номеру схлопываем.
Контроль: «Подходящих помещений: N»."""
import re, html
from core import get, num, Result


def parse(page):
    t = re.sub(r'<script.*?</script>|<style.*?</style>|<svg.*?</svg>', '', page, flags=re.S)
    t = html.unescape(re.sub(r'<[^>]+>', '\n', t)).replace('\xa0', ' ')
    t = re.sub(r'\s*\n\s*', '|', t)
    claimed = re.search(r'Подходящих помещений:\|(\d+)', t)
    lots = {}
    for p in re.split(r'(?=№ \d\d-\d\d-\d\d[ |(])', t)[1:]:
        p = p[:300]
        n = re.match(r'№ (\d\d-\d\d-\d\d)', p).group(1)
        price = re.search(r'^№ \d\d-\d\d-\d\d(?:\s*\([^)]*\))?\s*\|\s*([\d ]{6,}?)\s*₽', p)
        area = re.search(r'Площадь\|\s*([\d ]+[.,]?\d*)\s*м', p)
        fl = re.search(r'Этаж\|\s*(-?\d+)\s*/\s*\d+', p)
        pm = re.search(r'Цена за м\|2\|\s*([\d ]+?)\s*₽', p)
        if n in lots and not area:
            continue
        if area:
            lots[n] = dict(number=n, price=num(price.group(1)) if price else None, area=num(area.group(1)), floor=int(fl.group(1)) if fl else None,
                           price_m2=num(pm.group(1)) if pm else None)
    return list(lots.values()), int(claimed.group(1)) if claimed else None


def run(t):
    r = Result(t)
    try:
        lots, claimed = parse(get(t['url'], timeout=40).text)
    except Exception as e:                           # noqa: BLE001
        r.error = str(e)
        return r
    for x in lots:
        r.add(lot_id=x['number'], lot_name='Офис', area=x['area'], floor=x['floor'], status='В продаже', price_total=x['price'],
              price_m2=x['price_m2'], url=t['url'])
    if claimed is not None and claimed != len(lots):
        r.notes.append(f'выгрузка неполная: сайт заявил {claimed}, разобрано {len(lots)}')
    elif not lots and claimed != 0:
        r.error = 'Light City: каталог не распознан, отсутствие лотов не подтверждено'
    elif claimed is None:
        r.notes.append('выгрузка неполная: счётчик каталога не найден')
    r.complete_empty = claimed == 0 and not lots
    return r
