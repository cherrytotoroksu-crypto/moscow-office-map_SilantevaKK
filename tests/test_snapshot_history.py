import importlib.util
from pathlib import Path
import tempfile
import unittest

PATH = Path(__file__).resolve().parents[1] / 'lot_scraper' / 'snapshot_history.py'
spec = importlib.util.spec_from_file_location('snapshot_history', PATH)
history = importlib.util.module_from_spec(spec)
spec.loader.exec_module(history)


class SnapshotHistoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = history.connect(Path(self.tmp.name) / 'test.sqlite3')
        self.target = dict(project_id=1, sub_id='01', project='P', corpus='C', site='test')

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def record(self, lots, **extra):
        run = self.db.execute('INSERT INTO runs(started) VALUES(?)', (history.now(),)).lastrowid
        return history.record(self.db, run, self.target, False, dict(lots=lots, **extra))

    def lot(self, id, price=100):
        return dict(lot_id=id, status='В продаже', price_total=price, price_m2=10, area=10)

    def kinds(self):
        return [r[0] for r in self.db.execute('SELECT kind FROM events ORDER BY id')]

    def test_price_absence_and_return(self):
        self.record([self.lot('a'), self.lot('b')])
        self.record([self.lot('a', 120)])
        self.record([], error='timeout')
        self.record([])
        self.assertNotIn('not_seen_twice', self.kinds())
        self.record([self.lot('a', 120)])
        self.record([self.lot('a', 120), self.lot('b')])
        self.assertEqual(self.kinds(), ['baseline', 'baseline', 'price_changed', 'not_seen_twice', 'reappeared'])

    def test_duplicates_and_partial_are_not_departures(self):
        self.record([self.lot(str(i)) for i in range(10)])
        self.assertEqual(self.record([self.lot('a'), self.lot('a')]), 'identity_review')
        self.assertEqual(self.record([self.lot('a')]), 'partial_review')
        self.assertNotIn('not_seen_twice', self.kinds())
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM observations').fetchone()[0], 10)

    def test_confirmed_empty_and_missing_price(self):
        self.record([self.lot('a')])
        self.record([self.lot('a', None)])
        self.record([self.lot('a', 120)])
        self.assertIn('price_changed', self.kinds())
        self.assertEqual(self.record([], complete_empty=True), 'ok_empty')
        self.assertEqual(self.record([], complete_empty=True), 'ok_empty')
        self.assertIn('not_seen_twice', self.kinds())


if __name__ == '__main__':
    unittest.main()
