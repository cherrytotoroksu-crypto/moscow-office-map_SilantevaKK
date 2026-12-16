"""Проверка сопоставления квартальных срезов."""
import datetime as dt
import sys
import unittest
from pathlib import Path

SCRAPER = Path(__file__).resolve().parents[1] / 'lot_scraper'
sys.path.insert(0, str(SCRAPER))

from lot_matching import MATCHED, NOT_CHECKED, NOT_FOUND, ONLY_Q4, REVIEW, comparison_rows
from quarter_slice import duplicates_and_scope


def prior(lot_id, area=100):
    return {'ID лота': lot_id, 'Площадь лота': area, 'Этаж': 5, 'Стоимость лота с НДС': 100}


def current(lot_id, area=100, **data):
    return {'lot_id': lot_id, 'area': area, 'floor': '5.0', 'price_total': 110,
            'slice_date': dt.date(2026, 12, 3), **data}


class QuarterSliceTests(unittest.TestCase):
    def test_duplicate_lot_features_do_not_force_a_match(self):
        rows = list(comparison_rows('125|01', [prior('A'), prior('B')],
                                    [current('X'), current('Y')], False))
        self.assertEqual([row.status for row in rows], [NOT_CHECKED] * 2 + [ONLY_Q4] * 2)
        self.assertTrue(all(row.price_change is None for row in rows))

    def test_unique_id_is_required_even_if_area_and_floor_match(self):
        rows = list(comparison_rows('125|01', [prior('A'), prior('B', 200)],
                                    [current(' C ', 200), current('№ a')], True))
        self.assertEqual([row.status for row in rows], [MATCHED, NOT_FOUND, ONLY_Q4])
        self.assertEqual((rows[0].project_id, rows[0].sub_id, rows[0].q3_id, rows[0].q4_id),
                         (125, '01', 'A', '№ a'))
        self.assertAlmostEqual(rows[0].price_change, 0.1)
        self.assertIsNone(rows[1].q4_id)
        self.assertIsNone(rows[2].q3_id)

    def test_conflicting_or_repeated_ids_remain_as_separate_rows(self):
        rows = list(comparison_rows('125|02', [prior('A'), prior('B'), prior('B')],
                                    [current('A', 200), current('B')], True))
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(row.status == REVIEW and row.price_change is None for row in rows))
        self.assertTrue(all(bool(row.q3_id) != bool(row.q4_id) for row in rows))

    def test_id_preserves_leading_zeros_and_spaces_within_identifier(self):
        rows = list(comparison_rows('125|03', [prior('007'), prior('AB C')],
                                    [current('7'), current('ABC')], True))
        self.assertEqual([row.status for row in rows], [NOT_FOUND, NOT_FOUND, ONLY_Q4, ONLY_Q4])

    def test_rendered_duplicate_is_removed_but_conflicting_id_is_quarantined(self):
        source = [current('A'), current('A'), current('B'), current('B', 200),
                  current('shop', lot_name='Ресторан')]
        kept, dropped = duplicates_and_scope(source)
        self.assertEqual([row['lot_id'] for row in kept], ['A'])
        self.assertEqual(dict(dropped), {'повторы': 1, 'противоречивый ID лота': 2, 'другое назначение': 1})


if __name__ == '__main__':
    unittest.main()
