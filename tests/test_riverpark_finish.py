import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.riverpark import _finish_fields


class RiverParkFinishTests(unittest.TestCase):
    def test_explicit_active_advantage(self):
        lot = {'finishing': 'Y', 'advantages': [
            {'code': 'finishing', 'name': 'Готовая отделка', 'active': 'Y', 'selected': False}]}
        fields = _finish_fields(lot, 'https://river-park.ru/lot/')
        self.assertEqual(fields['finish'], 'Готовая отделка')
        self.assertEqual(fields['finish_scope'], 'lot')
        self.assertEqual(fields['finish_source'], 'https://river-park.ru/lot/')

    def test_boolean_and_inactive_are_not_evidence(self):
        self.assertEqual(_finish_fields({'finishing': 'Y'}, 'url'), {})
        self.assertEqual(_finish_fields({'advantages': [
            {'code': 'finishing', 'name': 'Готовая отделка', 'active': 'N'},
            {'code': 'balcony', 'name': 'Балкон', 'active': 'Y'}]}, 'url'), {})

    def test_conflicting_names_are_not_inferred(self):
        self.assertEqual(_finish_fields({'advantages': [
            {'code': 'finishing', 'name': 'Готовая отделка', 'active': 'Y'},
            {'code': 'finishing', 'name': 'Без отделки', 'active': 'Y'}]}, 'url'), {})
