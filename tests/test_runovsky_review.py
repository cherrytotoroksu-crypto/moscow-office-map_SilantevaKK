import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from runovsky_review import compare


class RunovskyReviewTests(unittest.TestCase):
    def test_reference_never_creates_current_offers(self):
        rows = compare([dict(lot_id='R-03', floor=1, area=66, price_total=83112500)],
                       [dict(lot_id='R-03', floor='1', area_m2='66.49'),
                        dict(lot_id='R-02', floor='1', area_m2='31.23')])
        self.assertIn('Совпали', rows[0]['status'])
        self.assertIsNone(rows[1]['current_price'])

    def test_floor_mismatch_requires_review(self):
        rows = compare([dict(lot_id='R-03', floor=2, area=66, price_total=1)],
                       [dict(lot_id='R-03', floor='1', area_m2='66.49')])
        self.assertEqual(rows[0]['status'], 'Расхождение параметров')
