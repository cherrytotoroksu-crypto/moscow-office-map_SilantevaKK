"""Публичный каталог коммерческих помещений Гранель."""
from urllib.parse import quote

from core import get, num, Result
from finishes import finish_fields

API = 'https://granelle.ru/api/commercials/'
FINISH = {
    'shellcore': 'Без отделки',
    'without_finish': 'Без отделки',
}


def fetch_catalog():
    rows, seen, expected = [], set(), None
    for _ in range(100):
        data = get(API, params={'limit': 100, 'offset': len(rows)}, timeout=40).json()
        if not isinstance(data, dict) or not isinstance(data.get('results'), list):
            raise ValueError('неверная структура каталога Гранель')
        count = data.get('count')
        if not isinstance(count, int) or count < 0 or (expected is not None and count != expected):
            raise ValueError('изменилось количество помещений')
        expected = count
        for item in data['results']:
            key = item.get('id')
            if not key or key in seen:
                raise ValueError('нет ID или повтор ID в каталоге')
            seen.add(key)
            rows.append(item)
        if len(rows) == expected and not data.get('next'):
            return rows
        if len(rows) >= expected or not data['results'] or not data.get('next'):
            raise ValueError('неполный каталог Гранель')
    raise ValueError('превышен лимит страниц Гранель')


def run(t):
    r = Result(t)
    try:
        rows = fetch_catalog()
        matching = [x for x in rows if x.get('project') == t['granelle_name']]
        if not matching:
            r.error = 'проект не найден в полном каталоге Гранель'
            return r
        for x in matching:
            # Статус 1 соответствует карточкам в публичном каталоге продаж.
            if x.get('status') != 1 or x.get('type') != 'nonresidential_premise':
                continue
            slug = x.get('project_slug')
            if not slug or not x.get('area'):
                r.error = 'нет проекта или площади в карточке'
                continue
            url = f'https://granelle.ru/offices/{quote(str(slug), safe="")}/{x["id"]}/'
            raw_finish = x.get('finish_type')
            finishing = finish_fields(FINISH.get(raw_finish) or raw_finish, url)
            if raw_finish:
                finishing['finish_evidence'] = raw_finish
            r.add(lot_id=str(x['id']), lot_name='Офис', area=num(x['area']), floor=x.get('floor'),
                  **finishing, status='В продаже', price_total=num(x.get('current_price')),
                  price_m2=num(x.get('price_per_meter')), url=url)
    except Exception as e:
        r.error = str(e)
    return r
