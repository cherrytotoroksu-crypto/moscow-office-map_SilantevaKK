import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lot_scraper'))
sys.path.insert(0, str(ROOT / 'lot_scraper' / 'sites'))
import lightcity


class LightCityCatalogTest(unittest.TestCase):
    target = dict(project_id=147, sub_id='01', project='Light City', corpus='Корпус 1',
                  url='https://lightcity.moscow/catalog')

    def run_page(self, page):
        with patch.object(lightcity, 'get', return_value=Mock(text=page)):
            return lightcity.run(self.target)

    def test_price_on_request_is_retained(self):
        page = '<div>Подходящих помещений:</div><b>1</b><div>№ 01-05-10</div><div>Площадь</div><b>202,91 м²</b>'
        result = self.run_page(page)
        self.assertEqual(len(result.lots), 1)
        self.assertIsNone(result.lots[0]['price_total'])

    def test_count_mismatch_is_partial(self):
        result = self.run_page('<div>Подходящих помещений:</div><b>4</b>')
        self.assertTrue(any('выгрузка неполная' in note for note in result.notes))

    def test_blocked_page_is_error(self):
        self.assertTrue(self.run_page('<html>Access denied</html>').error)

    def test_zero_requires_counter(self):
        result = self.run_page('<div>Подходящих помещений:</div><b>0</b>')
        self.assertTrue(result.complete_empty)
