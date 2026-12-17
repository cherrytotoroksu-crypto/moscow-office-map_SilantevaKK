"""workplace.forma.ru: каталог грузится POST-ом на manager.forma.ru/api/v2/marketplace (JSON, без куки), 21 лот на странице, page=1..countPage.
Серверный список возвращает первые 21 лот даже при page=N. Для следующих
порций используем поддерживаемый сайтом фильтр area_min и сортировку по площади.
price — цена, которую показывает сайт; «Выгодная цена N%» (benefits.cash) — акция при полной оплате, идёт в пометки.
Забронированные (status=reserve) берём, но помечаем."""
import time, threading, requests, json, re
from core import HEAD, num, terr, Result
from finishes import forma_finish

_cache = {}
_network_lock = threading.Lock()
_network_failures = 0
_network_open_until = 0.0
NETWORK_COOLDOWN = 60
MAX_PAGES = 40
API = 'https://manager.forma.ru/api/v2/marketplace'
LIMIT = 21


def _catalog_page(project, page, min_area=None):
    """Read the public server-rendered catalogue, including its pagination."""
    url = 'https://workplace.forma.ru/list'
    last = None
    for attempt in range(2):
        try:
            params = {'projects': str(project), 'page': page}
            if min_area is not None:
                params['area_min'] = str(min_area)
            response = requests.get(url, params=params,
                                    headers=HEAD, timeout=(8, 25))
            response.raise_for_status()
            match = re.search(r'<script\b[^>]*\bid=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
                              response.text, re.S | re.I)
            if not match:
                raise ValueError('нет __NEXT_DATA__')
            catalog = json.loads(match.group(1))['props']['pageProps']['initialState']['catalog']
            pagination = catalog['pagination']
            if int(pagination['currentPage']) != page:
                raise ValueError(f"сайт вернул страницу {pagination['currentPage']} вместо {page}")
            flats = catalog['flats']
            if any(str((flat.get('block') or {}).get('id')) != str(project) for flat in flats):
                raise ValueError('в каталоге лоты другого проекта')
            return {'flats': flats, 'total': catalog['total'], 'countPage': pagination['countPage']}
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            last = exc
            if attempt == 0:
                time.sleep(1)
    raise RuntimeError(f'FORMA каталог (projects={project}, page={page}): {last}') from last


def _post(project, page):
    global _network_failures, _network_open_until
    with _network_lock:
        if time.monotonic() < _network_open_until:
            raise RuntimeError('FORMA: сетевой таймаут, повторные запросы временно пропущены')
        if _network_open_until:
            _network_failures = 0
            _network_open_until = 0.0
    body = {'projects': [int(project)], 'price': {}, 'area': {}, 'floor': {'min': 2}, 'attributes': [], 'page': page, 'limit': LIMIT,
            'order': {'key': 'area', 'type': 'asc'}, 'type': 4, 'objectType': 'commercial', 'ceilingHeight': {},
            'sanpinPeopleCount': {}}
    hdr = {**HEAD, 'Accept': 'application/json', 'Origin': 'https://workplace.forma.ru',
           'Referer': f'https://workplace.forma.ru/list?projects={project}'}
    last = None
    for i in range(2):
        try:
            r = requests.post(API, json=body, headers=hdr, timeout=15)
            with _network_lock:
                _network_failures = 0
                _network_open_until = 0.0
            if r.status_code in (200, 201):
                return r.json()
            last = f'HTTP {r.status_code}'
            if 400 <= r.status_code < 500 and r.status_code != 429:
                break
        except requests.exceptions.RequestException as e:
            last = type(e).__name__
            if isinstance(e, (requests.exceptions.Timeout, requests.exceptions.ConnectionError)):
                with _network_lock:
                    _network_failures += 1
                    if _network_failures >= 3:
                        _network_open_until = time.monotonic() + NETWORK_COOLDOWN
                if _network_open_until:
                    break
        if i == 0:
            time.sleep(1.5)
    raise RuntimeError(f'{API} (projects={project}, page={page}): {last}')


def _load(project):
    if project in _cache:
        return _cache[project]
    flats, seen, notes, total = [], set(), [], 0
    page, min_area = 1, None
    while page <= MAX_PAGES:
        d = _catalog_page(project, 1, min_area)
        if page == 1:
            total = d.get('total') or 0
        new = [x for x in d.get('flats', []) if x['id'] not in seen]
        if not new:
            notes.append(f'страница {page} пустая или повторяет предыдущие')
            break
        seen.update(x['id'] for x in new)
        flats += new
        if len(flats) >= total:
            break
        try:
            next_area = max(float(x['area']) for x in new)
        except (KeyError, TypeError, ValueError):
            notes.append('нет площади для продолжения выгрузки')
            break
        if min_area is not None and next_area <= min_area:
            notes.append('слишком много лотов с одинаковой площадью')
            break
        # Include the boundary again so equal-area lots are not silently skipped.
        min_area = next_area
        page += 1
    if len(flats) == total and not notes:
        _cache[project] = (flats, total, notes)
    elif page > MAX_PAGES:
        notes.append(f'достигнут предел {MAX_PAGES} порций')
    return flats, total, notes


def _terrace(x):
    """Признак «Терраса Forma» из флагов лота (attributes.terrasaForma или attributesData.*.terrasaForma.value)."""
    if terr((x.get('attributes') or {}).get('terrasaForma')):
        return True
    return any(isinstance(g, dict) and isinstance(g.get('terrasaForma'), dict)
               and terr(g['terrasaForma'].get('value')) for g in (x.get('attributesData') or {}).values())


def run(t):
    r = Result(t)
    try:
        flats, total, notes = _load(t['forma_project'])
    except Exception as e:                           # noqa: BLE001
        r.error = str(e)
        if any(marker in r.error.casefold() for marker in ('timeout', 'connectionerror', 'connection refused', 'name resolution')):
            r.no_retry = True
        return r
    r.notes += notes
    for x in flats:
        if t.get('forma_bulk') and str(x.get('bulk_id')) != str(t['forma_bulk']):
            continue
        flags = []
        if x.get('status') == 'reserve':
            flags.append('забронирован на сайте')
        for b in (x.get('benefits') or {}).get('cash') or []:
            if b.get('benefitPrice') and b.get('name'):
                flags.append(f"{b['name']}: {b['benefitPrice']:,.0f} ₽ при полной оплате".replace(',', ' '))
        if x.get('redPrice'):
            flags.append('красная цена на сайте')
        terrace = _terrace(x)
        r.add(lot_id=x.get('number') or x.get('id'), lot_name='Офис', area=num(x.get('area')), floor=x.get('floor'),
              **forma_finish(x, f"https://workplace.forma.ru/flat/{x['id']}"),
              status='Забронирован' if x.get('status') == 'reserve' else 'В продаже',
              price_total=num(x.get('price')), price_m2=num(x.get('meterPrice')),
              url=f"https://workplace.forma.ru/flat/{x['id']}", flags='; '.join(dict.fromkeys(flags)) or None,
              terrace='да' if terrace else None,
              terrace_evidence='Признак «Терраса» в карточке лота FORMA' if terrace else None)
    if total and total != len(flats):
        r.notes.append(f'сайт заявил {total}, получено {len(flats)}')
        r.error = f'получено {len(flats)} из {total} лотов' + (f': {notes[0]}' if notes else '')
    return r
