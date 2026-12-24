"""stone.ru: GET /api/lots (JSON, без куки). Один запрос на набор проектов, корпус выбирается по полю housing.
status=1 в фильтре = свободно. Цена selling_price уже со скидкой застройщика; цена до скидки идёт в пометку."""
import json
import math
import os
import re
import threading
import time
from concurrent.futures import Future

from bs4 import BeautifulSoup

from core import get, num, terr, Result
from targets import T
from finishes import from_fields

_cache = {}
_inflight = {}
_inflight_guard = threading.Lock()
_api_semaphore = threading.Semaphore(2)
PAGE = 12                      # сайт сам ходит по 12; per_page=100 даёт HTTP 422


def _housing_key(value):
    value = str(value or '').casefold().strip()
    value = re.sub(r'^(?:башня|tower|корпус)\s*', '', value)
    value = value.translate(str.maketrans({'k': 'к', 'c': 'с', 'h': 'н', 'm': 'м', 'p': 'р',
                                         'b': 'в', 't': 'т', 'a': 'а', 'e': 'е', 'o': 'о',
                                         'y': 'у', 'x': 'х'}))
    return re.sub(r'[\s\-‐‑–—]+', '', value)


def _load_uncached(projects, direction):
    key = (projects, direction)
    if key not in _cache:
        lots, seen, page, expected, skipped = [], set(), 1, None, []
        consecutive_failures = 0
        started = time.monotonic()
        retry = os.environ.get('OFFICE_SNAPSHOT_RETRY')
        if os.environ.get('OFFICE_SNAPSHOT_SLOW') == '1':
            budget = 210 if retry else 150
        else:
            budget = 75 if retry else (45 if os.environ.get('OFFICE_SNAPSHOT_ACTIVE') else None)
        while True:
            if expected is not None and budget is not None and time.monotonic() - started >= budget:
                break
            url = (f'https://stone.ru/api/lots?filter[direction]={direction}&filter[status]=1&sort=lots.selling_price'
                   f'&filter[projects]={projects}&per_page={PAGE}')
            if page > 1:
                url += f'&from={(page - 1) * PAGE}'
            # STONE иногда сбрасывает чтение при нескольких одновременных запросах.
            # Ограничиваем нагрузку на общий API и даём ему второй шанс на длинном ответе.
            try:
                with _api_semaphore:
                    d = get(url, retries=2, timeout=25,
                            headers={'Accept': 'application/json', 'Referer': 'https://stone.ru/'}).json()
            except RuntimeError as exc:
                transient = any(s in str(exc).casefold() for s in
                                ('timeout', 'connectionerror', 'connection refused', 'name resolution'))
                circuit_open = 'три сетевых таймаута' in str(exc).casefold()
                transient = transient or circuit_open
                if page == 1 and transient and os.environ.get('OFFICE_SNAPSHOT_SLOW') == '1':
                    try:
                        from browser import stone_catalog_page
                        with _api_semaphore:
                            d = stone_catalog_page(url)
                    except Exception as browser_exc:
                        reason = str(browser_exc).splitlines()[0][:240]
                        raise RuntimeError(f'{exc}; Chrome: {type(browser_exc).__name__}: {reason}') from exc
                else:
                    if expected is None or not transient:
                        raise
                    skipped.append(page)
                    consecutive_failures += 1
                    if circuit_open or page >= math.ceil(expected / PAGE) or consecutive_failures >= 3:
                        break
                    page += 1
                    continue
            consecutive_failures = 0
            batch = d.get('data', [])
            if any(x.get('id') is None for x in batch):
                raise RuntimeError('STONE: у лота отсутствует идентификатор')
            new = [x for lid, x in {x['id']: x for x in batch}.items() if lid not in seen]
            seen.update(x.get('id') for x in new)
            lots += new
            total = (d.get('meta') or {}).get('total')
            if type(total) is not int or total < 0 or (expected is not None and total != expected):
                raise RuntimeError('STONE: отсутствует или изменилось число лотов каталога')
            expected = total
            if len(lots) > total:
                raise RuntimeError('STONE: число уникальных лотов превышает размер каталога')
            if len(lots) >= total:
                break
            if skipped and page >= math.ceil(expected / PAGE):
                break
            if not new or page >= 500:
                raise RuntimeError(f'STONE: получено {len(lots)} уникальных лотов из {total}; страница {page} пустая или повторяется')
            page += 1
        # Revisit only the pages that failed. A partial response must never be
        # promoted to a complete catalogue without the advertised unique count.
        recovery_seconds = 90 if retry and os.environ.get('OFFICE_SNAPSHOT_SLOW') == '1' else 30
        recovery_deadline = time.monotonic() + recovery_seconds
        if budget is not None:
            recovery_deadline = min(recovery_deadline, started + budget + recovery_seconds)
        for missing_page in skipped:
            if time.monotonic() >= recovery_deadline:
                break
            url = (f'https://stone.ru/api/lots?filter[direction]={direction}&filter[status]=1&sort=lots.selling_price'
                   f'&filter[projects]={projects}&from={(missing_page - 1) * PAGE}&per_page={PAGE}')
            try:
                with _api_semaphore:
                    recovered = get(url, retries=1, timeout=12,
                                    headers={'Accept': 'application/json', 'Referer': 'https://stone.ru/'}).json()
            except RuntimeError as exc:
                transient = any(s in str(exc).casefold() for s in
                                ('timeout', 'connectionerror', 'connection refused', 'name resolution', 'сетевых таймаутов'))
                if not transient or os.environ.get('OFFICE_SNAPSHOT_SLOW') != '1':
                    continue
                try:
                    from browser import stone_catalog_page
                    with _api_semaphore:
                        recovered = stone_catalog_page(url)
                except Exception:
                    continue
            if (recovered.get('meta') or {}).get('total') != expected:
                continue
            batch = recovered.get('data', [])
            if any(not isinstance(x, dict) or x.get('id') is None for x in batch):
                continue
            for lot in batch:
                if lot['id'] not in seen:
                    seen.add(lot['id'])
                    lots.append(lot)
            if len(lots) > expected:
                raise RuntimeError('STONE: число уникальных лотов превышает размер каталога')
        # A partial catalogue must be fetched again on the next attempt.
        if len(lots) == total:
            _cache[key] = (lots, total)
        return lots, total
    return _cache[key]


def _confirmed_no_offices(t, lots, total):
    """Only confirm an empty office selection from a fully read, identified catalogue."""
    if not t.get('stone_offices_only') or total != len(lots):
        return False
    # Whole buildings may be advertised in a separate catalogue.
    if t.get('stone_project_scan'):
        return False
    housing = _housing_key(t.get('stone_housing'))
    if not housing:
        return False
    relevant = [x for x in lots if _housing_key(x.get('housing')) == housing]
    if not relevant:
        return False
    nonoffice = ('ритейл', 'торгов', 'кладов', 'машино', 'паркинг', 'квартир', 'ресторан')
    return all(any(word in str(x.get('type_name') or '').casefold() for word in nonoffice)
               for x in relevant)


def _confirmed_no_housing(t, lots, total, targets):
    if t.get('stone_project_scan') or t.get('stone_whole') or not lots or total != len(lots):
        return False
    expected = _housing_key(t.get('stone_housing'))
    known = {_housing_key(x.get('stone_housing')) for x in targets
             if x.get('site') == 'stone' and x.get('stone_projects') == t.get('stone_projects')
             and x.get('stone_direction', '1,4') == t.get('stone_direction', '1,4')}
    observed = {_housing_key(x.get('housing')) for x in lots}
    return bool(expected and expected in known and observed and '' not in observed
                and observed <= known and expected not in observed)


def _load(projects, direction):
    key = (projects, direction)
    with _inflight_guard:
        if key in _cache:
            return _cache[key]
        future = _inflight.get(key)
        owner = future is None
        if owner:
            future = Future()
            _inflight[key] = future
    if not owner:
        return future.result()
    try:
        value = _load_uncached(projects, direction)
    except Exception as exc:
        future.set_exception(exc)
        with _inflight_guard:
            _inflight.pop(key, None)
        raise
    future.set_result(value)
    with _inflight_guard:
        _inflight.pop(key, None)
    return value


def _whole_offer(page, target):
    soup = BeautifulSoup(page, 'lxml')
    heading = soup.select_one('h1')
    lot = re.fullmatch(r'Здание\s+([\d\s.,]+)\s+м²,\s*№\s*(.+),\s*[01] этаж',
                       heading.get_text(' ', strip=True) if heading else '')
    if not lot or lot[2] != target['stone_whole']:
        raise ValueError('STONE: не найдена ожидаемая карточка офисного здания')
    features = soup.select_one('[class*="BInfo"][class$="__featuresList"]')
    title = soup.title.get_text(' ', strip=True) if soup.title else ''
    page_text = soup.get_text(' ', strip=True)
    sale_confirmed = (features and 'В продаже' in features.stripped_strings) or re.search(r'\b(?:купить|продажа)\b', title, re.I)
    if not sale_confirmed:
        raise ValueError('STONE: в карточке здания отсутствует подтверждение продажи')
    price = soup.select_one('[data-testid="lot_card_actual_price"]')
    price_text = price.get_text(' ', strip=True) if price else ''
    value = num(price_text) if re.fullmatch(r'[\d\s.,]+\s*(?:₽|руб\.?)', price_text) else None
    by_request = 'цена по запросу' in page_text.casefold()
    return dict(lot_id=lot[2], lot_name='Офисное здание', area=num(lot[1]), price_total=value,
                status='В продаже', record_type='Здание', url=target['url'],
                flags='цена по запросу' if by_request or price_text.casefold() == 'цена по запросу' else None)


def _whole_project_offer(page, target):
    """Project landing page with an explicit whole-building sales offer."""
    soup = BeautifulSoup(page, 'lxml')
    for node in soup.select('script, style, nav, footer'):
        node.decompose()
    text = ' '.join(' '.join(soup.stripped_strings).split())
    if not re.search(r'\bSTONE\s+Белорусская\s*2\b', text, re.I) or not re.search(
            r'на старте продаж в формате отдельно стоящего здания', text, re.I):
        raise ValueError('STONE: нет подтверждения продажи здания целиком')
    area = re.search(r'([\d\s.,]+)\s*м²\s+Полезная площадь', text, re.I)
    if not area or not num(area[1]):
        raise ValueError('STONE: не найдена полезная площадь здания')
    return dict(lot_id=None, lot_name='Офисное здание', area=num(area[1]),
                status='В продаже', record_type='Здание', url=target['url'],
                flags='Продажа здания целиком; площадь полезная; цена не опубликована')


def _terrace_fields(lot):
    terrace = terr(lot.get('terrace'))
    summer_area = terr(num(lot.get('area_summer_premises')))
    if not terrace:
        evidence = 'Площадь летних помещений без подтверждения террасы' if summer_area else None
        return {'terrace': None, 'terrace_evidence': evidence}
    if isinstance(terrace, (int, float)):
        return {'terrace': terrace, 'terrace_evidence': 'Площадь из поля terrace карточки STONE'}
    mixed = any(terr(lot.get(kind)) for kind in ('balcony', 'loggia'))
    if summer_area and not mixed:
        return {'terrace': summer_area,
                'terrace_evidence': 'Терраса указана в поле terrace. Площадь — из летних помещений лота'}
    evidence = 'Терраса указана в поле terrace. Отдельная площадь террасы не опубликована'
    return {'terrace': 'да', 'terrace_evidence': evidence}


def _finish_fields(lot, source):
    """Use explicit finish text; retain STONE's ambiguous decoration bit for review."""
    result = from_fields(lot, source)
    evidence = {}
    if lot.get('repair_type') not in (None, ''):
        evidence['repair_type'] = lot['repair_type']
    if lot.get('is_decoration') is not None:
        evidence['is_decoration'] = lot['is_decoration']
    if evidence:
        result = result or {'finish': None}
        result.update(finish_evidence=json.dumps(evidence, ensure_ascii=False, sort_keys=True),
                      finish_source=source, finish_scope='lot')
    return result


def run(t):
    r = Result(t)
    try:
        if t.get('stone_whole') and t.get('url', '').rstrip('/') == 'https://stone.ru/commercial/belorusskaya2':
            r.add(**_whole_project_offer(get(t['url']).content, t))
            return r
        if t.get('stone_whole'):
            r.add(**_whole_offer(get(t['url']).content, t))
            return r
        lots, total = _load(t['stone_projects'], t.get('stone_direction', '1,4'))
    except Exception as e:                           # noqa: BLE001
        r.error = str(e)
        # A confirmed STONE transport timeout is already handled by the shared
        # stale fallback. Avoid repeating the same slow API wait in every retry pass.
        if any(marker in r.error.casefold() for marker in ('timeout', 'connectionerror', 'connection refused', 'name resolution')):
            r.no_retry = True
        return r
    covered = {_housing_key(x.get('stone_housing')) for x in T if x['site'] == 'stone'}
    other = {}
    for x in lots:
        if not t.get('stone_project_scan') and _housing_key(x.get('housing')) != _housing_key(t['stone_housing']):
            if _housing_key(x.get('housing')) not in covered:  # корпус без строки в реестре: не теряем в диагностике
                other[x.get('housing')] = other.get(x.get('housing'), 0) + 1
            continue
        if t.get('stone_offices_only') and not (x.get('type_name') or '').casefold().startswith('офис'):
            continue
        flags = []
        before, disc = x.get('selling_price_before_discount'), x.get('discount')
        if before and x.get('selling_price') and before != x['selling_price']:
            flags.append(f'цена до скидки {before:,.0f} ₽ (скидка {disc}%)'.replace(',', ' '))
        if not x.get('show_price_flg', True):
            flags.append('сайт скрывает цену')
        r.add(lot_id=x.get('number'), lot_name=x.get('sub_type_name') or x.get('type_name'), area=num(x.get('area')),
              **_finish_fields(x, t['url']),
              floor=num(x.get('floor')), status='В продаже',
              price_total=num(x.get('selling_price')) if x.get('show_price_flg', True) else None,
              price_m2=num(x.get('selling_price_per_meter')) if x.get('show_price_flg', True) else None,
              url=t['url'], flags='; '.join(flags) or None,
              **_terrace_fields(x))
    if other:
        r.notes.append('на сайте есть корпуса вне реестра Q3: ' + ', '.join(f'{k}: {v}' for k, v in sorted(other.items(), key=lambda i: str(i[0]))))
    if total != len(lots):
        r.notes.append(f'сайт заявил {total}, получено {len(lots)}')
        r.notes.append('выгрузка неполная: STONE не все страницы доступны, отсутствие лотов не подтверждено')
    if t.get('stone_offices_only') and not r.lots:
        r.complete_empty = _confirmed_no_offices(t, lots, total)
        if t.get('stone_project_scan'):
            r.notes.append('В API STONE нет опубликованных карточек офисных лотов; страница проекта проверена отдельно')
        else:
            r.notes.append('В официальном каталоге нет опубликованных свободных офисов этого корпуса')
    if not r.lots and _confirmed_no_housing(t, lots, total, T):
        r.complete_empty = True
        r.notes.append('Полный каталог содержит только другие сопоставленные корпуса этого проекта')
    return r
