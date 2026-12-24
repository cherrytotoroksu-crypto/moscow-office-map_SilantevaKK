"""Извлечь публичные лоты STONE из HAR без заголовков и cookies."""
import argparse
import csv
import json
from pathlib import Path
from urllib.parse import urlsplit

FIELDS = ('id', 'project_id', 'housing', 'number', 'type_name', 'sub_type_name',
          'area', 'floor', 'selling_price', 'selling_price_per_meter', 'repair_type',
          'is_decoration', 'terrace', 'area_summer_premises', 'balcony', 'loggia',
          'show_price_flg', 'updated_at')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('har', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    entries = json.loads(args.har.read_text(encoding='utf-8-sig'))['log']['entries']
    lots = {}
    for entry in sorted(entries, key=lambda e: e.get('startedDateTime', '')):
        url = urlsplit(entry['request']['url'])
        if url.hostname != 'stone.ru' or url.path != '/api/lots' or entry['response']['status'] != 200:
            continue
        content = entry['response'].get('content', {})
        if content.get('encoding') or not content.get('text'):
            continue
        try:
            data = json.loads(content['text']).get('data', [])
        except (ValueError, AttributeError):
            continue
        for lot in data:
            if not isinstance(lot, dict) or lot.get('id') is None:
                continue
            row = {field: lot.get(field) for field in FIELDS}
            row['captured_at'] = entry.get('startedDateTime')
            lots[lot['id']] = row
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=[*FIELDS, 'captured_at'], delimiter=';')
        writer.writeheader()
        writer.writerows(lots.values())
    print('Уникальных лотов:', len(lots))


if __name__ == '__main__':
    main()
