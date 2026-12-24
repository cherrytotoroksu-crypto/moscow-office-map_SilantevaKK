import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper/sites')]
import korp_nagatinskaya as korp


class KorpNagatinskayaTest(unittest.TestCase):
    def test_original_price_and_finish(self):
        item = dict(number='О13', building_number=korp.BUILDING, purpose='office',
                    total_area='70.850', floor_number=2, has_discount=True,
                    price='26977652.25', old_price='35970203.00', finishing_type='finished')
        target = dict(project_id=878, sub_id='01', project='КОРП.Нагатинская',
                      corpus='П1', url='https://korp-akvilon.ru/commercial/nagatinskaya')
        lot = korp.parse_catalog([item], target).lots[0]
        self.assertEqual(lot['price_total'], 35970203)
        self.assertEqual(lot['finish'], 'Готовая отделка')
        self.assertEqual(lot['price_m2'], round(35970203 / 70.85))

    def test_missing_original_price_is_not_discounted_price(self):
        item = dict(number='О13', building_number=korp.BUILDING, purpose='office',
                    total_area=70.85, has_discount=True, price=100)
        with self.assertRaises(ValueError):
            korp.parse_catalog([item], {})


if __name__ == '__main__':
    unittest.main()
