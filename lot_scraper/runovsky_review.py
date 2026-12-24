"""Сверка текущих карточек RUNOVSKY с архивным справочником Ziggurat."""
import csv
from pathlib import Path

from core import get
from sites.runovsky_catalog import parse

HERE = Path(__file__).resolve().parent
SOURCE = 'https://runovsky14.ru/'
REFERENCE = 'https://www.ziggurat.group/projects/gorod/runovsky14/'


def compare(current, reference):
    by_id = {}
    for row in current:
        if row['lot_id'] in by_id:
            raise ValueError('Повтор номера в текущем каталоге')
        by_id[row['lot_id']] = row
    result = []
    reference_ids = set()
    for ref in reference:
        reference_ids.add(ref['lot_id'])
        row = by_id.get(ref['lot_id'])
        area = float(ref['area_m2'])
        if row and row['floor'] == int(ref['floor']) and abs(row['area'] - area) <= 1:
            status = 'Совпали номер, этаж и округлённая площадь'
        elif row:
            status = 'Расхождение параметров'
        else:
            status = 'В текущем каталоге не найдено'
        result.append(dict(lot_id=ref['lot_id'], reference_floor=ref['floor'], reference_area=area,
                           current_area=row['area'] if row else None,
                           current_price=row['price_total'] if row else None, status=status,
                           current_source=SOURCE, reference_source=REFERENCE))
    for ident, row in by_id.items():
        if ident not in reference_ids:
            result.append(dict(lot_id=ident, reference_floor=None, reference_area=None,
                               current_area=row['area'], current_price=row['price_total'],
                               status='Нет в справочнике Ziggurat', current_source=SOURCE,
                               reference_source=REFERENCE))
    return result


def main():
    with (HERE / 'reference/runovsky_ziggurat.csv').open(encoding='utf-8', newline='') as f:
        reference = list(csv.DictReader(f, delimiter=';'))
    rows = compare(parse(get(SOURCE).content), reference)
    path = HERE / 'snapshots/runovsky_review.csv'
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys(), delimiter=';')
        writer.writeheader()
        writer.writerows(rows)
    print(path, 'строк', len(rows))


if __name__ == '__main__':
    main()
