import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.peredelkino_park import parse_catalog


def fixture(rows, count=None):
    data = []

    def add(value):
        data.append(value)
        return len(data) - 1

    indices = []
    for row in rows:
        indices.append(add({key: add(value) for key, value in row.items()}))
    units = add(indices)
    total = add(len(rows) if count is None else count)
    add({'units': units, 'count': total})
    return '<script id="__NUXT_DATA__">' + json.dumps(data) + '</script>'


def office(**kw):
    return dict(id='official-id', project='Переделкино', building='1', type='офис',
                forsale='1', salecomment='Y', num='1.2.03', floor='2', sq='50',
                real_price_rub='10000000', currency='rub', finishing='без отделки') | kw


class PeredelkinoParkTests(unittest.TestCase):
    def test_building_status_type_and_distinct_layout_numbers(self):
        html = fixture([office(), office(num='1.2.03_1'), office(num='1.2.03.1'),
                        office(building='2'), office(forsale=''), office(type='ритейл'),
                        office(num='1.2.04', real_price_rub='0')])
        rows = parse_catalog(html, '1')
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[2]['lot_id'], '1.2.03.1')
        self.assertEqual(rows[0]['price_m2'], 200000)
        self.assertEqual(len(parse_catalog(html, '2')), 1)

    def test_english_type_and_floor_array(self):
        rows = parse_catalog(fixture([office(type='office', floor=['2'])]), '1')
        self.assertEqual(rows[0]['floor'], 2)

    def test_reject_incomplete_catalog(self):
        with self.assertRaises(ValueError):
            parse_catalog(fixture([office()], count=2), '1')
        with self.assertRaises(ValueError):
            parse_catalog(fixture([office()]), '4')
        with self.assertRaises(ValueError):
            parse_catalog(fixture([office()]), '2')
