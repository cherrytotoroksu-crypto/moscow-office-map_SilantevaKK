import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.twist import parse_catalog


class TwistCatalogTests(unittest.TestCase):
    def test_only_unsold_offices(self):
        rows = [dict(num='706', type='Офис', sq=163.3, sold='N'),
                dict(num='707', type='Офис', sq=50, sold='Y'),
                dict(num='P1', type='Паркинг', sq=15, sold=False)]
        self.assertEqual(parse_catalog(dict(data=rows, count=3)), rows[:1])

    def test_incomplete_or_duplicate_catalog_is_rejected(self):
        row = dict(num='706', type='Офис', sq=163.3)
        for data in (dict(data=[row], count=2), dict(data=[row, row], count=2),
                     dict(data=[dict(row, sold='unknown')], count=1)):
            with self.assertRaises(ValueError):
                parse_catalog(data)
