"""Проверка публичного каталога КОРП.Нагатинская."""
from collections import Counter
import requests

URL = 'https://korp-akvilon.ru/api/commercial/filter/real-estates'
COMPLEX = 'abb13271-9262-4818-9805-462f6366d66b'


def fetch_page(payload):
    response = requests.post(URL, json=payload, timeout=30)
    response.raise_for_status()
    return response.json()


def catalog():
    filters = [
        {'id': 'status', 'type': 'system', 'filter_type': 'select', 'value': ['free']},
        {'id': 'complex_id', 'type': 'system', 'filter_type': 'select', 'value': [COMPLEX]},
        {'id': 'offer_type', 'type': 'system', 'filter_type': 'select', 'value': ['sale']},
    ]
    rows, seen = [], set()
    for offset in range(0, 1600, 16):
        batch = fetch_page({'project_id': '6c794e12-457e-499b-a35a-bc6433474b72',
                            'filters': filters, 'order_by': None, 'limit': 16, 'offset': offset})
        if not isinstance(batch, list) or len(batch) > 16:
            raise ValueError('Некорректная страница')
        for item in batch:
            uid = item.get('id')
            if not uid or uid in seen or item.get('complex_id') != COMPLEX:
                raise ValueError('Повтор ID или другой проект')
            seen.add(uid)
            rows.append(item)
        if len(batch) < 16:
            return rows
    raise ValueError('Превышен предел страниц')


if __name__ == '__main__':
    rows = catalog()
    print('Всего:', len(rows))
    print('Корпуса и назначения:', Counter((r.get('building_number'), r.get('purpose')) for r in rows))
    print('Скидки:', Counter((r.get('has_discount'), bool(r.get('old_price'))) for r in rows))
    print('Отделка:', Counter(r.get('finishing_type') for r in rows))
