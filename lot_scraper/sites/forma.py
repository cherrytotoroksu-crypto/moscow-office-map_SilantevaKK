"""workplace.forma.ru: каталог грузится POST-ом на manager.forma.ru/api/v2/marketplace (JSON, без куки), 21 лот на странице, page=1..countPage.
Страница списка с &page=N на сервере всегда отдаёт первые 21 лот, поэтому читаем API напрямую. Фильтр floor.min=2 — как у сайта по умолчанию: первый этаж там розница, в Q3 офисов на 1 этаже нет (кроме 1 лота Lakes 2).
price — цена, которую показывает сайт; «Выгодная цена N%» (benefits.cash) — акция при полной оплате, идёт в пометки.
Забронированные (status=reserve) берём, но помечаем."""
import time, threading, requests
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
    page, pages = 1, 1
    while page <= min(pages, MAX_PAGES):
        d = _post(project, page)
        total, pages = d.get('total') or total, d.get('countPage') or 1
        new = [x for x in d.get('flats', []) if x['id'] not in seen]
        if not new:
            notes.append(f'страница {page} пустая или повторяет предыдущие')
            break
        seen.update(x['id'] for x in new)
        flats += new
        page += 1
    _cache[project] = (flats, total, notes)
    return _cache[project]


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
