import sys
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from q4_valtri_anchors import apply_valtri_anchors


def offer(**changes):
    return dict(canonical_project_id='209', subid='01', floor=8, area=1209.3,
                total=855960679, lot_id=None) | changes


class ValtriAnchorTests(unittest.TestCase):
    def test_exact_match_only_and_idempotent(self):
        match = offer()
        other = offer(subid='02')
        changed = offer(total=855960680)
        lots = {'Valtri': [match, other, changed]}
        self.assertEqual(apply_valtri_anchors(lots), 1)
        self.assertEqual(match['lot_id'], '8')
        self.assertEqual(match['source_url'], 'https://valtri.moscow/offices/2')
        self.assertIsNone(other['lot_id'])
        self.assertIsNone(changed['lot_id'])
        self.assertEqual(apply_valtri_anchors(lots), 1)

    def test_conflicts_leave_all_rows_unchanged(self):
        for rows in ([offer(), offer(lot_id='99')],
                     [offer(lot_id='99')],
                     [offer(source_url='https://example.com')],
                     [offer(), offer(floor=7, lot_id='8')]):
            with self.subTest(rows=rows):
                original = deepcopy(rows)
                with self.assertRaises(ValueError):
                    apply_valtri_anchors({'Valtri': rows})
                self.assertEqual(rows, original)
