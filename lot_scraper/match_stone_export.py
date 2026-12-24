"""Сопоставить выгрузку STONE с ID проектов и корпусов."""
import argparse
import csv
from pathlib import Path

from sites.stone import _housing_key
from stone_browser_export import matching_targets


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    targets = matching_targets()
    with args.source.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream, delimiter=';')
        fields = reader.fieldnames
        rows = list(reader)
    unmatched = 0
    for row in rows:
        matches = targets.get((row['ID STONE проекта'], _housing_key(row['Корпус STONE'])), [])
        if len(matches) != 1:
            unmatched += 1
            continue
        t = matches[0]
        row.update({'ID проекта': t['project_id'], 'SubID корпуса': t['sub_id'],
                    'Проект': t['project'], 'Корпус': t['corpus'], 'Сопоставление': 'сопоставлен'})
    output = args.source.with_name(args.source.stem + '_сопоставлено.csv')
    with output.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, delimiter=';')
        writer.writeheader()
        writer.writerows(rows)
    print(f'Строк: {len(rows)}, требуют проверки: {unmatched}. {output}')


if __name__ == '__main__':
    main()
