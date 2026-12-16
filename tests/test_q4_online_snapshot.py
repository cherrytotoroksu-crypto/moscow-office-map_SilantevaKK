import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from export_q4_online import is_excluded_project


class Q4OnlineSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.buildings = json.loads((ROOT / 'data/buildings_202612.json').read_text(encoding='utf-8'))
        cls.lots = json.loads((ROOT / 'data/lots_202612.json').read_text(encoding='utf-8'))

    def test_building_lot_links_and_prices(self):
        self.assertEqual(len(self.buildings), len(self.lots))
        self.assertEqual(len({(b['canonical_project_id'], b['subid']) for b in self.buildings}), len(self.buildings))
        for b in self.buildings:
            cards = self.lots[b['name']]
            self.assertEqual(b['lots'], len(cards))
            self.assertTrue(all(c['canonical_project_id'] == b['canonical_project_id'] and c['subid'] == b['subid'] for c in cards))
            priced = [c for c in cards if c['price'] is not None]
            area = sum(c['area'] for c in priced)
            if area:
                self.assertAlmostEqual(b['price'], sum(c['total'] for c in priced) / area)
            else:
                self.assertIsNone(b['price'])

    def test_secondary_smola_excluded(self):
        self.assertTrue(is_excluded_project('БЦ SMOLA', 'Смольная, 2'))
        self.assertFalse(any(is_excluded_project(b['project_name'], b['address']) for b in self.buildings))
        self.assertFalse(any(t.get('tpi_project') == 172 for t in self._targets()))

    @staticmethod
    def _targets():
        sys.path.insert(0, str(ROOT / 'lot_scraper'))
        import targets
        return targets.T + targets.RESEARCH_TARGETS

    def test_snapshot_is_labelled(self):
        self.assertTrue(all(b.get('snapshot_status') and b.get('snapshot_as_of') for b in self.buildings))
        self.assertTrue(all(c.get('status') for cards in self.lots.values() for c in cards))


if __name__ == '__main__':
    unittest.main()
