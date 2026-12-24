"""Резервный сбор брокерских предложений для ручной сверки с каталогом девелопера."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import re
import sys

from bs4 import BeautifulSoup
from core import get, num

SOURCES = {
    'ahead': 'https://estate-legaleagles.ru/catalog/mfk-ahead-/',
    'valtri': 'https://morrowgroup.ru/prodazha-ofisa/valtri/',
}
OFFICIAL_SOURCES = {
    'ahead': 'https://aheadmoscow.ru/shop/apartments/?type=office',
    'valtri': 'https://valtri.moscow/offices',
}


def official_source_reminder():
    projects = ', '.join(OFFICIAL_SOURCES)
    return (f'Напоминание: {projects} — брокерские данные резервные. '
            'При выгрузке проверяйте цены, наличие, отделку и террасы на официальных сайтах. '
            'При недоступности сохраняйте историю и отмечайте необходимость проверки.')


def remind_official_sources():
    print(official_source_reminder(), file=sys.stderr)

FIELDS = ['project', 'broker_id', 'area_m2', 'floor', 'price_rub', 'price_m2',
          'source_url', 'collected', 'review']


def parse_ahead(html):
    soup = BeautifulSoup(html, 'lxml')
    rows = []
    for card in soup.select('.offices-row'):
        values = {el.get('data-label'): el.get_text(' ', strip=True)
                  for el in card.select('[data-label]')}
        area, price = num(values.get('Площадь')), num(values.get('Стоимость'))
        floor = values.get('Этаж', '')
        if not area or not price or not floor:
            continue
        rows.append(dict(broker_id='', area_m2=area, floor=floor, price_rub=price,
                         price_m2=num(values.get('Цена за м²'))))
    return rows


def parse_valtri(html):
    soup = BeautifulSoup(html, 'lxml')
    rows = []
    for card in soup.select('tr.tbl_free_meter[id^="lot-"]'):
        def value(selector):
            el = card.select_one(selector)
            return el.get_text(' ', strip=True) if el else ''
        area, price = num(value('.mgk-pl')), num(value('.mgk-mes'))
        floor = value('.mgk-et')
        ident = card.get('id', '').removeprefix('lot-')
        if not re.fullmatch(r'\d+', ident) or not area or not price or not floor:
            continue
        rows.append(dict(broker_id=ident, area_m2=area, floor=floor, price_rub=price,
                         price_m2=num(value('.mgk-st'))))
    return rows


def collect(project):
    url = SOURCES[project]
    html = get(url, timeout=(12, 60), retries=2).text
    rows = (parse_ahead if project == 'ahead' else parse_valtri)(html)
    if not rows:
        raise ValueError(f'{project}: строки каталога не найдены')
    return [dict(project=project, **row, source_url=url,
                 collected=datetime.now().isoformat(timespec='seconds'),
                 review='Брокерский каталог, актуальность и ID требуют сверки') for row in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path(__file__).parent / 'snapshots' / 'broker_recovery.csv')
    args = parser.parse_args()
    rows = []
    for project in SOURCES:
        try:
            batch = collect(project)
            rows.extend(batch)
            print(project, len(batch))
        except Exception as exc:
            print(project, 'ERROR', exc)
    if not rows:
        raise SystemExit(1)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(args.output)


if __name__ == '__main__':
    main()
