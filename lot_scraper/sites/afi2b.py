"""bc-sirenevyj-park.ru (БЦ «Сиреневый парк», AFI2B): POST /ajax/getSelection.php (AJAX=Y&TYPE=floor-plan&INDEX=<n>&PRE_FILTER=offices)
возвращает фрагмент страницы с карточками офисов выбранного этажа. Индексы перебираем, пока приходят новые офисы.
Карточка: ссылка /office/<id>/, № помещения, «этаж/этажей», площадь м², цена (с учётом скидки) и ₽/м², «-N%» — скидка."""
import re, html, time
import requests
from core import HEAD, num, Result

URL = 'https://bc-sirenevyj-park.ru/ajax/getSelection.php'
_cache = {}


def parse(fragment):
    out = []
    for part in re.split(r'(?=<a href="/office/\d+/")', fragment)[1:]:
        part = part[:3000]
        oid = re.match(r'<a href="/office/(\d+)/"', part).group(1)
        t = re.sub(r'<style.*?</style>|<svg.*?</svg>', '', part, flags=re.S)
        t = html.unescape(re.sub(r'<[^>]+>', '\n', t)).replace('\xa0', ' ')
        t = re.sub(r'\s*\n\s*', '|', t)
        prices = re.findall(r'(\d[\d ]{4,}?)\s*₽(?!\|?\s*Цена)', t)
        fl = re.search(r'(-?\d+)\s*/\s*\d+\|Этаж', t)
        ar = re.search(r'([\d]+[.,]?\d*)\s*м²\|Площадь', t)
        nm = re.search(r'№\s*([^|]+)\|', t)
        pm = re.search(r'([\d ]+?)\s*₽\|Цена за м²', t)
        sk = re.search(r'(-\d+)%', t)
        if not (ar and prices):
            continue
        out.append(dict(id=oid, number=nm.group(1).strip() if nm else oid, floor=int(fl.group(1)) if fl else None,
                        area=num(ar.group(1)), price=num(prices[0]), price_m2=num(pm.group(1)) if pm else None,
                        discount=sk.group(1) if sk and sk.group(1) != '-0' else None))
    return out


def _post(index):
    hdr = {**HEAD, 'X-Requested-With': 'XMLHttpRequest', 'Origin': 'https://bc-sirenevyj-park.ru', 'Referer': 'https://bc-sirenevyj-park.ru/'}
    last = None
    for i in range(3):
        try:
            r = requests.post(URL, data={'AJAX': 'Y', 'TYPE': 'floor-plan', 'INDEX': index, 'PRE_FILTER': 'offices'}, headers=hdr, timeout=60)
            if r.status_code == 200:
                if r.history or '/ajax/getSelection.php' not in r.url:
                    raise ValueError(f'AFI: запрос подбора перенаправлен на {r.url}; каталог требует проверки')
                return r.text
            last = f'HTTP {r.status_code}'
        except ValueError:
            raise
        except Exception as e:                       # noqa: BLE001
            last = type(e).__name__
        time.sleep(2 * (i + 1))
    raise RuntimeError(f'{URL} INDEX={index}: {last}')


def _load():
    if 'all' not in _cache:
        seen, rows, empty = set(), [], 0
        for idx in range(0, 41):
            new = [x for x in parse(_post(idx)) if x['id'] not in seen]
            if not new:
                empty += 1
                if empty >= 3 and idx > 0:
                    break
                continue
            empty = 0
            seen.update(x['id'] for x in new)
            rows += new
        _cache['all'] = rows
    return _cache['all']


def run(t):
    r = Result(t)
    try:
        rows = _load()
    except Exception as e:                           # noqa: BLE001
        r.error = str(e)
        return r
    for x in rows:
        r.add(lot_id=x['number'], lot_name='Офис', area=x['area'], floor=x['floor'], status='В продаже', price_total=x['price'],
              price_m2=x['price_m2'], url=f"https://bc-sirenevyj-park.ru/office/{x['id']}/",
              flags=f"скидка на сайте {x['discount']}%" if x['discount'] else None)
    return r
