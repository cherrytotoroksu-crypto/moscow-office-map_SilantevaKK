import sys
import unittest
from pathlib import Path

from bs4 import BeautifulSoup

SCRAPER = Path(__file__).resolve().parents[1] / 'lot_scraper'
sys.path.insert(0, str(SCRAPER))
from lot_attributes import card_fields, structured_fields
from core import Result
from sites.ahead import parse_detail
from autodetect import to_lots
from sites.riverpark import _terrace_fields


class LotAttributesTests(unittest.TestCase):
    def test_explicit_fields_and_source(self):
        attrs = structured_fields({'FINISHING': 'White box', 'TERRACE_SIZE': '12,5',
                                   'LOGGIA_SIZE': 4}, 'https://example.org/1')
        self.assertEqual(attrs['finish'], 'Предчистовая')
        self.assertEqual(attrs['terrace'], 12.5)
        self.assertEqual(attrs['terrace_source'], 'https://example.org/1')
        self.assertIn('TERRACE_SIZE', attrs['terrace_evidence'])

    def test_no_inference_from_loggia_or_project_description(self):
        self.assertEqual(structured_fields({'loggia': 10, 'description': 'есть террасы'}, 'url'), {})
        card = BeautifulSoup('<div><span>Лоджия</span><span>10 м²</span></div>', 'lxml').div
        self.assertEqual(card_fields(card, 'url'), {})

    def test_explicit_negative_and_conflict(self):
        self.assertEqual(structured_fields({'has_terrace': 0}, 'url')['terrace'], 'нет')
        attrs = structured_fields({'has_terrace': False, 'terrace_area': 12}, 'url')
        self.assertIsNone(attrs['terrace'])
        self.assertIn('противоречивые', attrs['flags'])

    def test_label_value_pairs_are_scoped_to_card(self):
        html = '<div id="card"><dl><dt>Отделка</dt><dd>Без отделки</dd><dt>Площадь террасы</dt><dd>18 м²</dd></dl></div>'
        attrs = card_fields(BeautifulSoup(html, 'lxml').select_one('#card'), 'url')
        self.assertEqual(attrs['finish'], 'Без отделки')
        self.assertEqual(attrs['terrace'], 18)
        result = Result(dict(project_id=1, sub_id='01', project='Тест', corpus='1', url='url'))
        result.add(area=100, price_total=100000, **attrs)
        self.assertEqual(result.lots[0]['finish_source'], 'url')

    def test_conflicting_card_labels_remain_unresolved(self):
        card = BeautifulSoup('<div><dl><dt>Отделка</dt><dd>Без отделки</dd><dt>Отделка</dt><dd>White box</dd></dl></div>', 'lxml').div
        attrs = card_fields(card, 'url')
        self.assertIsNone(attrs['finish'])
        self.assertIn('White box', attrs['finish_evidence'])

    def test_ahead_detail_is_bound_to_exact_office(self):
        html = ('<div><b class="lot2-top__info-label">№ офиса</b><i class="lot2-top__info-value">14</i></div>'
                '<div><b class="lot2-top__info-label">отделка</b><i class="lot2-top__info-value">shell&core</i></div>')
        self.assertEqual(parse_detail(html, '14', 'url')['finish'], 'Без отделки')
        with self.assertRaises(ValueError):
            parse_detail(html, '17', 'url')

    def test_auto_preserves_explicit_finish(self):
        schema = dict(id='number', area='area', floor=None, price='price', price_m2=None, status=None)
        row = to_lots([dict(number='1', area=80, price=1000000, finishing='White box')], schema)[0]
        self.assertEqual(row['finish'], 'Предчистовая')
        self.assertIn('White box', row['finish_evidence'])

    def test_riverpark_only_active_private_terrace(self):
        data = {'advantages': [{'name': 'Общая терраса', 'active': 'Y'},
                               {'name': 'Терраса', 'active': 'N'},
                               {'name': 'Лоджия', 'active': 'Y'}]}
        self.assertEqual(_terrace_fields(data, 'url'), {})
        data['advantages'].append({'name': 'Терраса 12,5 м 2', 'active': 'Y'})
        attrs = _terrace_fields(data, 'url')
        self.assertEqual(attrs['terrace'], 12.5)
        self.assertEqual(attrs['terrace_source'], 'url')

    def test_terrace_area_with_spaced_unit(self):
        self.assertEqual(structured_fields({'terrace_area': '12,5 м 2'}, 'url')['terrace'], 12.5)


if __name__ == '__main__':
    unittest.main()
