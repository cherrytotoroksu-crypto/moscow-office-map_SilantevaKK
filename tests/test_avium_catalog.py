import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lot_scraper'))
sys.path.insert(0, str(ROOT / 'lot_scraper' / 'sites'))
import avium


class AviumCatalogTest(unittest.TestCase):
    target = dict(project_id=115, sub_id='02', project='Avium', corpus='Корпус 2',
                  url='https://avium.ru/parametric-choose/?type=office', avium_building=2)

    def run_page(self, html):
        with patch.object(avium, 'get', return_value=Mock(text=html)):
            return avium.run(self.target)

    def test_missing_catalog_is_not_success(self):
        self.assertTrue(self.run_page('<html>Ошибка</html>').error)

    def test_scopes_and_deduplicates(self):
        row = '<div class="table-row-content"><span>Корпус</span><span>2</span><span>№</span><span>20</span><span>100 м²</span></div>'
        other = row.replace('>2<', '>3<')
        result = self.run_page(row + row + other)
        self.assertEqual(len(result.lots), 1)
        self.assertEqual(result.lots[0]['lot_id'], '20')

    def test_unknown_building_marks_partial(self):
        result = self.run_page('<div class="table-row-content">№ <span>20</span><span>100 м²</span></div>')
        self.assertFalse(result.lots)
        self.assertTrue(any('выгрузка неполная' in note for note in result.notes))
