import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import geolog


class GeologOfficeFilterTests(unittest.TestCase):
    def test_retail_without_number_is_excluded(self):
        html = ('<div class="offices__row">Офис № 12 | 2 этаж | 100 м²</div>'
                '<div class="offices__row">Ритейл с ГАБ | 2 этаж | 532,7 м²</div>')
        target = dict(project_id=128, sub_id='01', project='G', corpus='G', url='https://geolog2.moscow/')
        with patch.object(geolog, 'render', return_value=html):
            result = geolog.run(target)
        self.assertEqual(len(result.lots), 1)
        self.assertEqual(result.lots[0]['lot_id'], '12')
        self.assertIn('Исключён ритейл: 1', result.notes)
