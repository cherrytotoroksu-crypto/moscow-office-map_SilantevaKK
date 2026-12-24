"""Виджет Profitbase на сайте застройщика (pbNNNN.profitbase.ru): токен выдаётся любому посетителю сайта
(POST /api/v4/json/authentication с referrer сайта), затем GET /api/v4/json/property?houseId=... Дом = корпус.
Параметры цели: pb_domain, pb_referer, pb_house. price.value — цена, которую показывает виджет; prevValue — до скидки."""
import time, requests
from core import HEAD, num, Result
from lot_attributes import structured_fields
from timeout_policy import request_timeout

_tok = {}
PAGE = 100


def _request(method, url, *, attempts=3, **kwargs):
    """Не выводим URL запроса: в query Profitbase передаётся токен."""
    kwargs['timeout'] = request_timeout(kwargs.get('timeout', 25))
    last = 'ошибка соединения'
    for attempt in range(attempts):
        try:
            response = method(url, **kwargs)
        except requests.RequestException as exc:
            last = type(exc).__name__
        else:
            if response.status_code not in (429, 500, 502, 503, 504):
                return response
            last = f'HTTP {response.status_code}'
        if attempt + 1 < attempts:
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f'Profitbase: {last}') from None


def _token(domain, referer):
    k = (domain, referer)
    if k not in _tok:
        r = _request(requests.post, f'https://{domain}/api/v4/json/authentication',
                     headers={**HEAD, 'Accept': 'application/json'},
                     json={'type': 'external-site-widget', 'credentials': {'referrer': referer, 'referer': referer}}, timeout=25)
        if r.status_code != 200:
            raise RuntimeError(f'Profitbase: авторизация HTTP {r.status_code}')
        try:
            _tok[k] = r.json()['access_token']
        except (ValueError, KeyError, TypeError):
            raise RuntimeError('Profitbase: токен виджета не получен') from None
    return _tok[k]


def _props(domain, referer, house):
    out, seen, offset, total = [], set(), 0, None
    for _ in range(500):
        try:
            params = {'houseId': house, 'status[0]': 'AVAILABLE', 'returnFilteredCount': 'true', 'limit': PAGE,
                      'offset': offset, 'access_token': _token(domain, referer)}
            r = _request(requests.get, f'https://{domain}/api/v4/json/property', params=params,
                         headers={**HEAD, 'Accept': 'application/json'}, timeout=25)
            if r.status_code in (401, 403):
                _tok.pop((domain, referer), None)
                params['access_token'] = _token(domain, referer)
                r = _request(requests.get, f'https://{domain}/api/v4/json/property', params=params,
                             headers={**HEAD, 'Accept': 'application/json'}, timeout=25)
            if r.status_code != 200:
                raise RuntimeError(f'Profitbase: каталог HTTP {r.status_code}')
            d = r.json()['data']
            rows = d['properties']
            if not isinstance(rows, list) or any(not isinstance(x, dict) or x.get('id') is None for x in rows):
                raise ValueError('неверный формат карточек')
            reported = d.get('filteredCount')
            if reported is not None:
                if total is not None and total != reported:
                    raise ValueError('число лотов изменилось при выгрузке')
                total = reported
        except (RuntimeError, ValueError, KeyError, TypeError) as exc:
            if out:
                return out, total, False
            reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
            raise RuntimeError(f'Profitbase: каталог недоступен ({reason})') from None
        new = []
        for x in rows:
            if x['id'] not in seen:
                seen.add(x['id'])
                new.append(x)
        out += new
        offset += len(rows)
        if total is not None and len(out) >= total:
            return out, total, len(out) == total
        if not new:
            return out, total, total is None and not rows
        # Без счётчика сервер может ограничивать размер страницы ниже limit.
        # Продолжаем до пустой страницы, сохраняя защиту от повторов выше.
    return out, total, False


def run(t):
    r = Result(t)
    try:
        rows, total, complete = _props(t['pb_domain'], t['pb_referer'], t['pb_house'])
    except Exception as e:                           # noqa: BLE001
        r.error = str(e)
        return r
    for x in rows:
        if x.get('status') != 'AVAILABLE' or x.get('propertyType') not in (None, 'office', 'commercial'):
            continue
        pr = x.get('price') or {}
        flags = []
        if pr.get('prevValue') and pr.get('value') and pr['prevValue'] != pr['value']:
            flags.append(f"цена до скидки {pr['prevValue']:,.0f} ₽".replace(',', ' '))
        attrs = structured_fields(x, t['url'])
        if attrs.get('flags'):
            flags.append(attrs.pop('flags'))
        r.add(lot_id=x.get('number'), lot_name='Офис', area=num((x.get('area') or {}).get('area_total')), floor=num(x.get('floor')),
              **attrs, status='В продаже', price_total=num(pr.get('value')), price_m2=num(pr.get('pricePerMeter')),
              url=t['url'], flags='; '.join(flags) or None)
    if total is not None and total != len(rows):
        r.notes.append(f'сайт заявил {total}, получено {len(rows)}')
    if not complete:
        r.notes.append('выгрузка неполная: Profitbase')
    r.complete_empty = complete and total == 0 and not rows
    return r
