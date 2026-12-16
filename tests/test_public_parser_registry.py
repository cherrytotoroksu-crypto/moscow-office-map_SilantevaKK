import csv
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import engine


class PublicParserRegistryTests(unittest.TestCase):
    def test_public_snapshot_has_usable_keys(self):
        with engine.public_registry_reader() as f:
            rows = list(csv.DictReader(f, delimiter=';'))
        self.assertTrue(rows)
        for row in rows:
            self.assertTrue(row['project_id'].isdigit())
            self.assertTrue(row['sub_id'])
            self.assertGreaterEqual(float(row['q3_area']), 0)
            self.assertEqual(row['url'], '')

    def test_missing_private_workbook_uses_public_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(engine, 'HERE', Path(tmp)):
            with patch('make_registry.build', side_effect=FileNotFoundError):
                with patch.object(engine, 'public_registry_reader', return_value='public'):
                    self.assertEqual(engine.open_registry(), 'public')


if __name__ == '__main__':
    unittest.main()
