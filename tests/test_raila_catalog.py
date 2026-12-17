import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import raila


def card(identity, number, floor, area, price):
    return f"""<a href="/premises/{identity}">
    <div class="x__title">Офис , {area} м²</div>
    <div class="x__currentPrice">{price} ₽</div>
    <div class="x__pricePerSquareMeter">377 000 ₽/м²</div>
    <div class="x__details">№ {number} {floor} этаж</div></a>"""


class RailaTests(unittest.TestCase):
    def test_combined_floor_is_not_counted_twice(self):
        html = (card(1, '4.4', '4', '838,1', '315 963 700')
                + card(2, '5.5', '5', '838,1', '315 963 700')
                + card(3, '4.5', '4-5', '1676,2', '631 927 400'))
        rows = raila.parse_catalog(html)
        self.assertEqual([x['lot_id'] for x in rows], ['4.4', '5.5'])

    def test_unverified_combination_rejected(self):
        with self.assertRaises(ValueError):
            raila.parse_catalog(card(3, '4.5', '4-5', '1676,2', '631 927 400'))


if __name__ == '__main__':
    unittest.main()
