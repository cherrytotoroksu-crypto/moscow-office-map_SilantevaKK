import json
import unittest
from pathlib import Path


class ValtriSnapshotAnchorsTests(unittest.TestCase):
    def test_verified_numbers_and_sources(self):
        path = Path(__file__).resolve().parents[1] / 'data' / 'lots_202612.json'
        rows = json.loads(path.read_text(encoding='utf-8'))['Valtri']
        expected = {
            (8, 1209.3, 855960679): ('8', 'https://valtri.moscow/offices/2'),
            (9, 1209.3, 863518804): ('9', 'https://valtri.moscow/offices/3'),
            (16, 1245.9, 944161708): ('16', 'https://valtri.moscow/offices/82'),
            (17, 9009.3, 7184916750): ('17', 'https://valtri.moscow/offices/6'),
        }
        for key, (number, url) in expected.items():
            with self.subTest(key=key):
                matches = [row for row in rows if (row['floor'], row['area'], row['total']) == key]
                self.assertEqual(len(matches), 1)
                self.assertEqual(matches[0]['lot_id'], number)
                self.assertEqual(matches[0]['source_url'], url)
