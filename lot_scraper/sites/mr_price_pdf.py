"""Официальный прайс MR из публичной папки, опубликованной каналом MR Office."""
import datetime
import io
import re
from urllib.parse import urlencode

from core import Result, get, num


def _file_date(name):
    match = re.search(r'(\d{2})\.(\d{2})\.(\d{4}|\d{2})(?!\d)', name)
    if not match:
        raise ValueError('В имени прайс-листа нет даты')
    day, month, year = map(int, match.groups())
    return datetime.date(year + 2000 if year < 100 else year, month, day)


def parse_pdf(content):
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(content))
    rows, seen, table_pages = [], set(), 0
    for page in reader.pages:
        text = page.extract_text(extraction_mode='layout') or ''
        if 'Статус' not in text or 'Цена с НДС' not in text:
            continue
        table_pages += 1
        for line in text.splitlines():
            cells = re.split(r'\s{2,}', line.strip())
            if not cells or not re.fullmatch(r'\d{1,2}\.\d{2}', cells[0]):
                continue
            if len(cells) != 5:
                raise ValueError(f'Изменилась структура прайса: {line.strip()}')
            lot, status, area, ppm, total = cells
            if status.lower() != 'свободно':
                continue
            area, ppm, total = num(area), num(ppm), num(total)
            if not all((area, ppm, total)) or abs(total / area - ppm) / ppm > 0.03:
                raise ValueError(f'Не сходятся площадь и цена лота {lot}')
            if lot in seen:
                raise ValueError(f'Повтор лота {lot} в прайсе')
            seen.add(lot)
            rows.append(dict(lot_id=lot, lot_name='Офис ' + lot, area=area,
                             floor=int(lot.split('.')[0]), price_total=total, price_m2=ppm))
    if not table_pages or not rows:
        raise ValueError('В прайс-листе не найдена таблица свободных офисов')
    return rows


def run(t):
    result = Result(t)
    try:
        params = urlencode({'public_key': t['mr_public_folder'], 'limit': 100})
        data = get('https://cloud-api.yandex.net/v1/disk/public/resources?' + params).json()
        listing = data.get('_embedded') or {}
        items = listing.get('items') or []
        if listing.get('total', len(items)) > len(items):
            raise ValueError('Папка прайсов больше одной страницы: требуется проверка')
        candidates = [item for item in items if item.get('type') == 'file'
                      and item.get('name', '').lower().endswith('.pdf')
                      and 'прайс' in item.get('name', '').lower()]
        if not candidates:
            raise ValueError('В официальной папке не найден PDF-прайс')
        item = max(candidates, key=lambda x: _file_date(x['name']))
        date = _file_date(item['name'])
        if not item.get('file'):
            raise ValueError('Публичный прайс недоступен для скачивания')
        pdf = get(item['file'], timeout=60).content
        if not pdf.startswith(b'%PDF'):
            raise ValueError('Вместо PDF получен другой документ')
        rows = parse_pdf(pdf)
        for row in rows:
            result.add(**row, status='В продаже', url=t['mr_public_folder'],
                       flags=f'официальный PDF-прайс от {date:%d.%m.%Y}; актуальность статуса ограничена датой прайса')
        result.notes.append(f'{item["name"]}: {len(rows)} свободных офисов; источник — официальный канал MR Office')
    except Exception as exc:
        result.error = str(exc)
    return result
