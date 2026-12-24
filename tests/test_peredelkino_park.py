import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.peredelkino_park import parse_catalog, parse_listing, parse_detail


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
    def test_listing_uses_only_offices_and_valid_links(self):
        html = '''<div class="table-row-content"><span class="w-cell-num">№ 1.2.03</span>
        <span class="w-cell-building">1</span><span class="w-cell-type">офис</span>
        <span class="w-cell-sq">52,8 м 2</span><span class="w-cell-floor">2</span>
        <span class="w-cell-price">19,8 млн ₽</span><span class="w-cell-finishing">Готовая отделка</span>
        <a href="/vybor-po-parametram/ofis-1-2-03/"></a></div>
        <div class="table-row-content"><span class="w-cell-building">1</span>
        <span class="w-cell-type">ритейл</span></div>'''
        self.assertEqual(parse_listing(html, '1'), [dict(number='1.2.03', area=52.8, floor=2,
                         price=19800000, finish='Готовая отделка',
                         url='https://peredelkino-park.ru/vybor-po-parametram/ofis-1-2-03/')])
        self.assertEqual(parse_listing(html, '2'), [])

    def test_detail_checks_identity_and_exact_price(self):
        fields = dict(num='1.2.03', building='1', project='Переделкино', type='office',
                      forsale='1', salecomment='Y', currency='rub', sq='52.8',
                      real_price_rub='19815840', floor='2', finishing='Готовая отделка',
                      real_price_c='x', price_mln_display='x')
        data = list(fields.values())
        data.append({k: i for i, k in enumerate(fields)})
        html = '<script id="__NUXT_DATA__">' + json.dumps(data) + '</script>'
        self.assertEqual(parse_detail(html, '1.2.03', '1')['price_total'], 19815840)
        with self.assertRaises(ValueError):
            parse_detail(html, '1.2.04', '1')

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
