"""bc-sirenevyj-park.ru (БЦ «Сиреневый парк», AFI2B): POST /ajax/getSelection.php (AJAX=Y&TYPE=floor-plan&INDEX=<n>&PRE_FILTER=offices)
возвращает фрагмент страницы с карточками офисов выбранного этажа. Индексы перебираем, пока приходят новые офисы.
Карточка: ссылка /office/<id>/, № помещения, «этаж/этажей», площадь м², цена (с учётом скидки) и ₽/м², «-N%» — скидка."""
import re, html, time
import requests
from urllib.parse import urljoin, urlparse, parse_qs
from bs4 import BeautifulSoup
from core import HEAD, num, Result, get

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


def parse_official_catalog(content, expected):
    soup = BeautifulSoup(content, 'lxml')
    cards = soup.select('a.product-card__header-link')
    if not expected or len(cards) != expected:
        raise ValueError(f'AFI: получено {len(cards)} карточек из {expected}')
    rows, seen = [], set()
    for link in cards:
        card = link.find_parent(class_='product-card')
        heading = link.select_one('.product-name h6')
        price = link.select_one('.block h5')
        href = link.get('href', '')
        identity = re.fullmatch(r'/commerce/([0-9a-fA-F-]{36})', href)
        title = heading.get_text(' ', strip=True) if heading else ''
        area = re.fullmatch(r'Офис,\s*([\d.,]+)\s*м²', title, re.I)
        text = card.get_text(' ', strip=True) if card else ''
        floor = re.search(r'Этаж\s*(\d+)\s*/\s*\d+', text, re.I)
        number = re.search(r'№\s*([\w-]+)', text)
        ppm = re.search(r'([\d\s]+)\s*₽/м²', text)
        value = num(price.get_text(' ', strip=True)) if price else None
        if (not identity or identity[1] in seen or not area or not floor or not number or not value
                or 'Бизнес-центр Сиреневый парк' not in text):
            raise ValueError('AFI: карточка не соответствует офисному каталогу проекта')
        seen.add(identity[1])
        rows.append(dict(lot_id=number[1], lot_name='Офис', area=num(area[1]), floor=int(floor[1]),
                         status='В продаже', price_total=value, price_m2=num(ppm[1]) if ppm else None,
                         url=urljoin('https://afi-development.com', href)))
    if len({r['lot_id'] for r in rows}) != len(rows):
        raise ValueError('AFI: повторяющиеся номера офисов')
    return rows


def _official_catalog():
    project = 'https://afi-development.com/project/bc-sirenevij-park'
    soup = BeautifulSoup(get(project).content, 'lxml')
    link = next((a for a in soup.select('a[href]')
                 if re.search(r'Смотреть\s+\d+\s+офис', a.get_text(' ', strip=True), re.I)), None)
    if not link:
        raise ValueError('AFI: не найден счётчик офисов проекта')
    count = int(re.search(r'Смотреть\s+(\d+)\s+офис', link.get_text(' ', strip=True), re.I)[1])
    url = urljoin(project, link['href'])
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    if (parsed.hostname != 'afi-development.com' or parsed.path != '/commerce'
            or query.get('type') != ['Офис'] or not query.get('project')):
        raise ValueError('AFI: изменился адрес офисного каталога')
    return parse_official_catalog(get(url).content, count)


def run(t):
    r = Result(t)
    try:
        rows = _official_catalog()
    except Exception as e:                           # noqa: BLE001
        r.error = str(e)
        return r
    for x in rows:
        r.add(**x)
    return r
