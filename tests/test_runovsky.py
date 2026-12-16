import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.runovsky import parse


class RunovskyTests(unittest.TestCase):
    def test_card_units_and_price(self):
        atoms = ['83 112 500 ₽', 'Цена', 'Увидеть детали', 'R-03', 'этаж', 'площадь', '66 м 2', '1']
        html = '<div class="tn-group">' + ''.join(
            '<div class="tn-atom">' + a + '</div>' for a in atoms) + '</div>'
        self.assertEqual(parse(html), [dict(lot_id='R-03', price_total=83112500, area=66, floor=1)])

    def test_unrelated_content_is_ignored(self):
        self.assertEqual(parse('<div class="tn-group">Цена по запросу</div>'), [])


if __name__ == '__main__':
    unittest.main()
