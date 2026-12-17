import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import stone


class StoneCatalogueCompletenessTests(unittest.TestCase):
    def test_only_identified_nonoffice_inventory_confirms_empty(self):
        target = dict(stone_offices_only=True, stone_housing='Tower D')
        retail = [dict(housing='Tower D', type_name='Ритейл')]
        self.assertTrue(stone._confirmed_no_offices(target, retail, 1))
        self.assertFalse(stone._confirmed_no_offices(target, retail, 2))
        self.assertFalse(stone._confirmed_no_offices(dict(target, stone_housing='Tower E'), retail, 1))
        self.assertFalse(stone._confirmed_no_offices(target, [dict(housing='Tower D', type_name='Помещение')], 1))
        self.assertTrue(stone._confirmed_no_offices(dict(target, stone_project_scan=True), [], 0))

    def test_missing_or_changing_total_is_rejected(self):
        for pages in ([{'data': []}], [
            {'data': [{'id': 1}], 'meta': {'total': 2}},
            {'data': [{'id': 2}], 'meta': {'total': 3}},
        ]):
            responses = [SimpleNamespace(json=lambda d=d: d) for d in pages]
            stone._cache.clear()
            with patch.object(stone, 'get', side_effect=responses):
                with self.assertRaises(RuntimeError):
                    stone._load_uncached('test', '1')
        stone._cache.clear()
