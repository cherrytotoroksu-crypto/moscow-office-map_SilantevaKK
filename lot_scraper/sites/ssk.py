"""Офисы ССК: публичный API, тот же фильтр, что использует ssKuban.ru/msk/lots."""
import time
from collections import Counter

import requests
from core import HEAD, Result, num, post
from finishes import from_fields

API = 'https://apiv2.sskuban.ru/api/v2/objects/filter_objects'


class SSKTransportError(RuntimeError):
    pass


def _transport_reason(exc):
    """Describe transport failures without exposing proxy URLs or credentials."""
    status = getattr(getattr(exc, 'response', None), 'status_code', None)
    if status:
        return f'HTTP {status}'
    if isinstance(exc, requests.exceptions.ConnectTimeout):
        return 'тайм-аут подключения'
    if isinstance(exc, requests.exceptions.Timeout):
        return 'тайм-аут ожидания ответа'
    if 'handshake' in str(exc).lower() and 'tim' in str(exc).lower():
        return 'тайм-аут TLS-рукопожатия'
    if isinstance(exc, requests.exceptions.SSLError):
        return 'ошибка TLS'
    if isinstance(exc, requests.exceptions.ProxyError):
        return 'ошибка прокси'
    if isinstance(exc, requests.exceptions.ConnectionError):
        return 'ошибка соединения без HTTP-ответа'
    return 'транспортная ошибка без HTTP-ответа'


def _post(body):
    last = None
    for attempt in range(2):
        try:
            response = post(API, json=body, headers={**HEAD, 'Accept': 'application/json',
                            'Origin': 'https://sskuban.ru', 'Referer': 'https://sskuban.ru/msk/lots'}, timeout=15)
            if not response.status_code:
                raise requests.ConnectionError('Нет HTTP-ответа')
            response.raise_for_status()
        except requests.RequestException as exc:
            last = _transport_reason(exc)
            status = getattr(getattr(exc, 'response', None), 'status_code', None)
            if status and status != 429 and status < 500:
                raise SSKTransportError(f'ССК: API каталога, {last}') from exc
            if attempt == 0:
                time.sleep(attempt + 1)
            continue
        try:
            document = response.json()
        except ValueError as exc:
            raise ValueError('ССК: API вернул ответ без корректного JSON') from exc
        if not isinstance(document, dict):
            raise ValueError('ССК: изменился формат ответа API')
        payload = document.get('data')
        if not isinstance(payload, dict) or not isinstance(payload.get('data'), list):
            raise ValueError('ССК: изменился формат списка офисов')
        return payload
    raise SSKTransportError(f'ССК: API каталога недоступен после двух попыток: {last}')


def _load(target):
    rows, seen, pages, page, total = [], set(), set(), 1, None
    while page is not None:
        if page in pages or len(pages) >= 100:
            raise ValueError('ССК: цикл пагинации')
        pages.add(page)
        payload = _post({'apartment_type': 6, 'city_id': target['ssk_city'],
                         'projects': [target['ssk_project']], 'page': page,
                         'sorted_type': 'apartment_price~asc'})
        expected = payload.get('total')
        if not isinstance(expected, int) or expected < 0:
            raise ValueError('ССК: не найдено число офисов в каталоге')
        if total is not None and total != expected:
            raise ValueError('ССК: число офисов изменилось во время выгрузки, повторите запуск')
        total = expected
        new = 0
        for row in payload['data']:
            if (row.get('city_id') != target['ssk_city'] or row.get('zhk_id') != target['ssk_project_id']
                    or row.get('apartment_type') != 6):
                raise ValueError('ССК: фильтр вернул другой проект, город или тип помещения')
            identity = row.get('apartment_id')
            if identity is None:
                raise ValueError('ССК: отсутствует идентификатор офиса')
            if identity not in seen:
                rows.append(row)
                seen.add(identity)
                new += 1
        page = payload.get('next_page')
        if page is not None and (not isinstance(page, int) or page < 1):
            raise ValueError('ССК: некорректный номер следующей страницы')
        if not new and page is not None:
            raise ValueError('ССК: повторная или пустая страница каталога')
    if total != len(rows):
        raise ValueError(f'ССК: сайт заявил {total}, получено {len(rows)} уникальных офисов')
    return rows


def run(target):
    result = Result(target)
    skipped = Counter()
    try:
        rows = _load(target)
        for row in rows:
            if row.get('apartment_status') != 0 or row.get('zhk_published') is False:
                skipped[row.get('apartment_status_str') or str(row.get('apartment_status'))] += 1
                continue
            url = f"https://sskuban.ru/msk/lots/{row['apartment_id']}"
            flags = []
            if row.get('apartment_have_repair'):
                flags.append('доступен ремонт как услуга; в отделку лота не включён')
            # На сайте apartment_have_repair подписан «Доступен ремонт» — это услуга,
            # а не состояние передаваемого офиса; ни true, ни false не классифицируем.
            base = num(row.get('apartment_price'))
            for flag, key in (('apartment_have_action', 'apartment_price_action'),
                              ('apartment_have_spacial_action', 'apartment_price_special')):
                value = num(row.get(key))
                if row.get(flag) and value and value > 0:
                    flags.append(f'альтернативная цена по акции {value:,.0f} ₽: проверить условия'.replace(',', ' '))
            attributes = from_fields(row, url)
            attribute_flags = attributes.pop('flags', None)
            if attribute_flags:
                flags.append(attribute_flags)
            result.add(lot_id=str(row['apartment_number']) if row.get('apartment_number') is not None else str(row['apartment_id']),
                       lot_name=row.get('apartment_name') or 'Офис', area=num(row.get('apartment_area_total')),
                       floor=num(row.get('apartment_floor')), price_total=base, status='В продаже', url=url,
                       **attributes, flags='; '.join(flags) or None)
        result.complete_empty = not rows
        result.notes.append(f'ССК: {len(rows)} уникальных офисов, все страницы проверены')
        if skipped:
            result.notes.append('Не взято: ' + ', '.join(f'{status}: {count}' for status, count in skipped.items()))
    except Exception as exc:
        result.error = str(exc)
        # _post already retried transport failures. Let the engine use its
        # marked stale snapshot without repeating the same network wait.
        if isinstance(exc, SSKTransportError):
            result.no_retry = True
    return result
