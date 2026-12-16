"""twist-office.ru: GET /local/ajax/flats/?filter=... (JSON, без куки). real_price — с НДС (поле vat это подтверждает)."""
import json
import re
from urllib.parse import quote
from bs4 import BeautifulSoup
from core import get, num, Result


def run(t):
    r = Result(t)
    try:
        q = quote(json.dumps({'hide_sold': ['Y'], 'hide_reserved': ['Y']}, separators=(',', ':')))
        d = get(f'https://twist-office.ru/local/ajax/flats/?filter={q}', timeout=40, headers={'Accept': 'application/json'}).json()
    except Exception as e:                           # noqa: BLE001
        r.error = str(e)
        return r
    data = d.get('data', []) or []
    if not data and d.get('count') == 0:
        try:
            home = get('https://twist-office.ru/', timeout=12, retries=1).text
            text = BeautifulSoup(home, 'lxml').get_text(' ', strip=True)
        except Exception as e:                       # noqa: BLE001
            r.error = f'каталог Twist вернул 0; главную страницу для сверки не загрузить: {e}'
            r.no_retry = True
            return r
        if re.search(r'\b1\s+офис\s+в\s+продаже\b', text, re.I):
            r.error = 'официальная главная сообщает 1 офис в продаже, а JSON-каталог вернул 0; цену нужно обновить вручную'
            r.no_retry = True
            return r
        if not re.search(r'\b0\s+офис(?:а|ов)?\s+в\s+продаже\b|офисов\s+в\s+продаже\s+нет', text, re.I):
            r.error = 'JSON-каталог Twist вернул 0; главная страница не подтверждает отсутствие предложения'
            r.no_retry = True
            return r
        r.complete_empty = True
    for x in data:
        if x.get('sold'):
            continue
        r.add(lot_id=x.get('num'), lot_name=x.get('type') or 'Офис', area=num(x.get('sq')), floor=num(x.get('floor')),
              finish=x.get('finishing') or None, status='В продаже', price_total=num(x.get('real_price')), url=t['url'])
    if d.get('count') is not None and d['count'] != len(d.get('data', [])):
        r.notes.append(f"сайт заявил {d['count']}, получено {len(d.get('data', []))}")
    return r
