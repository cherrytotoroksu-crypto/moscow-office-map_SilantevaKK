import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import upside_business


class UpsideBusinessCompletenessTests(unittest.TestCase):
    def tearDown(self):
        upside_business._cache.clear()

    def test_incomplete_or_duplicate_pages_are_rejected(self):
        row = dict(PROPERTIES=dict(BUILDING='1', NUM='A1'))
        for pages in ([dict(FLATS=[row], COUNT_FILTERED=2), dict(FLATS=[], COUNT_FILTERED=2)],
                      [dict(FLATS=[row], COUNT_FILTERED=2), dict(FLATS=[row], COUNT_FILTERED=2)]):
            upside_business._cache.clear()
            responses = [SimpleNamespace(json=lambda d=d: d) for d in pages]
            with patch.object(upside_business, 'get', side_effect=responses):
                with self.assertRaises(ValueError):
                    upside_business._load()
