import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import upside_business as upside


def row(building, num, rent, **extra):
    return {'PROPERTIES': dict(BUILDING=building, NUM=num, RENT=rent, SOLD='N',
                               STATUS='AVAILABLE', SQ='100', PRICE='70000000', **extra)}


def target(building):
    return dict(project_id='138', sub_id='01', project='Upside', corpus='Корпус',
                url='https://upside.ru/ofisy/kuntsevo/', ub_building=building)


class UpsideCatalogTests(unittest.TestCase):
    def setUp(self):
        upside._cache.clear()

    def tearDown(self):
        upside._cache.clear()

    def test_complete_catalog_distinguishes_rent_and_buildings(self):
        rows = [row('korpus-1', 'r1', 'Y'), row('korpus-2', 's1', 'N'),
                row('korpus-2', 'r2', 'Y')]
        response = Mock()
        response.json.return_value = dict(FLATS=rows, COUNT_FILTERED=3, COUNT_ALL=3)
        with patch.object(upside, 'get', return_value=response):
            first = upside.run(target('korpus-1'))
            second = upside.run(target('korpus-2'))
            missing = upside.run(target('korpus-3'))
        self.assertTrue(first.complete_empty)
        self.assertEqual(first.lots, [])
        self.assertEqual([x['lot_id'] for x in second.lots], ['s1'])
        self.assertFalse(missing.complete_empty)

    def test_incomplete_catalog_cannot_confirm_empty(self):
        response = Mock()
        response.json.return_value = dict(FLATS=[row('korpus-1', 'r1', 'Y')],
                                          COUNT_FILTERED=1, COUNT_ALL=2)
        with patch.object(upside, 'get', return_value=response):
            result = upside.run(target('korpus-1'))
        self.assertTrue(result.error)
        self.assertFalse(getattr(result, 'complete_empty', False))

    def test_unknown_flags_cannot_confirm_empty(self):
        rows = [row('korpus-1', 'r1', '?')]
        with patch.object(upside, '_load', return_value=(rows, 1, 1)):
            self.assertFalse(upside.run(target('korpus-1')).complete_empty)
