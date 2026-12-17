import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import git_snapshot as export
import snapshot_history as history


class GitSnapshotTests(unittest.TestCase):
    def test_public_labels_preserve_project_punctuation(self):
        self.assertEqual(export.public_label('БЦ «РЕ:ПОРТ»'), 'БЦ «РЕ:ПОРТ»')
        self.assertEqual(export.public_label('https://example.org'), '')
        self.assertEqual(export.public_label('x\ny'), '')

    def test_public_details_reject_untrusted_fields(self):
        self.assertEqual(export.public_details(dict(floor='17-24', finish='Предчистовая', terrace=177.5,
                                                    url='https://example.org/?token=secret')),
                         dict(floor='17-24', finish='Предчистовая', finish_scope=None, terrace=177.5))
        self.assertEqual(export.public_details(dict(floor='https://example.org', finish='secret', terrace='secret')),
                         dict(floor=None, finish=None, finish_scope=None, terrace=None))
        self.assertEqual(export.public_details(dict(finish='Предчистовая', finish_scope='building'))['finish_scope'], 'building')
        self.assertEqual(export.public_details(dict(floor=5.0))['floor'], 5)
        self.assertEqual(export.public_details(dict(floor=0))['floor'], 0)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.public = self.root / 'public'
        self.connect = history.connect
        self.patch = patch.object(history, 'connect', side_effect=lambda: self.connect(self.root / 'db.sqlite3'))
        self.patch.start()
        self.target = dict(project_id=1, sub_id='01', project='Project', corpus='Tower', site='test')

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def collect(self, price=None, error=None):
        db = history.connect()
        run = db.execute('INSERT INTO runs(started,finished) VALUES(?,?)',
                         ('2026-12-16T06:00:00+00:00', '2026-12-16T06:01:00+00:00')).lastrowid
        lots = [dict(lot_id='A', status='В продаже', price_total=price, price_m2=10, area=10,
                     floor=7, finish='Предчистовая', terrace=12.5)] if price else []
        history.record(db, run, self.target, False, dict(lots=lots, error=error))
        db.commit()
        db.close()

    def test_roundtrip_and_failed_collection(self):
        export.seed(self.public)
        self.collect(100)
        export.publish('one', self.public)
        state = export.read(self.public / 'state.json', {})
        self.assertEqual(state['lots'][0]['price'], 100)
        self.assertEqual(state['lots'][0]['details'], dict(floor=7, finish='Предчистовая', finish_scope=None, terrace=12.5))
        (self.root / 'db.sqlite3').unlink()
        export.seed(self.public)
        self.collect(120)
        export.publish('two', self.public)
        events = export.read(self.public / 'events/2026-12.json', [])
        self.assertEqual([e['kind'] for e in events], ['baseline', 'price_changed'])
        self.assertEqual(events[-1]['old_price'], 100)
        with self.assertRaises(ValueError):
            export.publish('two', self.public)

    def test_no_reliable_results_cannot_publish(self):
        export.seed(self.public)
        self.collect(error='timeout')
        with self.assertRaises(ValueError):
            export.publish('failed', self.public)
        self.assertFalse((self.public / 'index.json').exists())

    def test_verified_duplicate_seed_requires_matching_evidence(self):
        old = dict(target='297|01', lot_id='old', area=71.5, price=41291250, absent=1)
        new = dict(target='297|01', lot_id='new', area=71.5, price=41291250, absent=0)
        correction = dict(target='297|01', old_id='old', new_id='new', area=71.5, price=41291250)
        self.assertEqual(export.corrected_seed_lots([old, new], [correction]), [new])
        self.assertEqual(export.corrected_seed_lots([old], [correction]), [old])
        self.assertEqual(export.corrected_seed_lots([old, {**new, 'price': 1}], [correction]),
                         [old, {**new, 'price': 1}])

    def test_seed_rejects_nonempty_database(self):
        export.seed(self.public)
        self.collect(100)
        with self.assertRaises(ValueError):
            export.seed(self.public)

    def test_urls_are_not_public_lot_ids(self):
        self.assertTrue(history.public_lot_id('@building'))
        self.assertFalse(history.public_lot_id('https://example.org/?token=secret'))
        self.assertFalse(history.public_lot_id('x\ny'))

    def test_low_coverage_cannot_publish(self):
        export.seed(self.public)
        self.collect(100)
        db = history.connect()
        run = db.execute('SELECT MAX(id) FROM runs').fetchone()[0]
        for i in range(2, 8):
            db.execute('INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?)',
                       (run, f'{i}|01', 'P', 'C', 'test', 'error', 0, '[]', '{}'))
        db.commit()
        db.close()
        with self.assertRaises(ValueError):
            export.publish('partial', self.public)

    def test_twenty_percent_coverage_is_rejected(self):
        export.seed(self.public)
        self.collect(100)
        db = history.connect()
        run = db.execute('SELECT MAX(id) FROM runs').fetchone()[0]
        for i in range(2, 6):
            db.execute('INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?)',
                       (run, f'{i}|01', 'P', 'C', 'test', 'error', 0, '[]', '{}'))
        db.commit()
        db.close()
        with self.assertRaises(ValueError):
            export.publish('partial', self.public)

    def test_empty_target_then_new_after_restore(self):
        export.seed(self.public)
        db = history.connect()
        run = db.execute('INSERT INTO runs(started,finished) VALUES(?,?)',
                         ('2026-12-16T06:00:00+00:00', '2026-12-16T06:01:00+00:00')).lastrowid
        history.record(db, run, self.target, False, dict(lots=[], complete_empty=True))
        db.commit()
        db.close()
        export.publish('empty', self.public)
        (self.root / 'db.sqlite3').unlink()
        export.seed(self.public)
        self.collect(100)
        export.publish('new', self.public)
        events = export.read(self.public / 'events/2026-12.json', [])
        self.assertEqual([e['kind'] for e in events], ['new'])


if __name__ == '__main__':
    unittest.main()
