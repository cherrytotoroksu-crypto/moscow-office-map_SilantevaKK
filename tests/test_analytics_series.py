import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from analytics_series import export_run


class AnalyticsSeriesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript("""
          CREATE TABLE runs(id, started, finished);
          CREATE TABLE attempts(run_id,target,project,corpus,status);
          CREATE TABLE observations(run_id,target,lot_id,area,price_m2);
          INSERT INTO runs VALUES(1,'2026-12-20T06:00:00+00:00','done');
          INSERT INTO attempts VALUES(1,'180|01','STONE','К1','ok'),
            (1,'180|02','STONE','К2','error'), (1,'180|03','STONE','К3','ok_empty');
          INSERT INTO observations VALUES(1,'180|01','1',10,100),(1,'180|01','2',30,200);
        """)

    def test_weighted_price_and_failed_target(self):
        path = Path(self.tmp.name)
        self.assertTrue(export_run(self.db, 1, path))
        rows = json.loads((path / '2026-12.json').read_text(encoding='utf-8'))[0]['targets']
        self.assertEqual(rows[0]['price_area_sum'] / rows[0]['priced_area'], 175)
        self.assertIsNone(rows[1]['lots'])
        self.assertEqual(rows[2]['lots'], 0)
        self.assertEqual(rows[2]['area'], 0)
        export_run(self.db, 1, path)
        self.assertEqual(len(json.loads((path / '2026-12.json').read_text(encoding='utf-8'))), 1)

    def test_unfinished_run_is_not_exported(self):
        self.db.execute("INSERT INTO runs VALUES(2,'2026-12-21T06:00:00+00:00',NULL)")
        self.assertFalse(export_run(self.db, 2, Path(self.tmp.name)))


if __name__ == '__main__':
    unittest.main()
