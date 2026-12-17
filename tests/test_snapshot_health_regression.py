import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import snapshot_history as history


class SnapshotHealthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = history.connect(Path(self.tmp.name) / 'history.sqlite3')
        self.target = dict(project_id=10, sub_id='01', project='P', corpus='A', site='test')

    def tearDown(self):
        self.db.close()
        self.tmp.cleanup()

    def record(self, **result):
        run = self.db.execute('INSERT INTO runs(started) VALUES(?)', (history.now(),)).lastrowid
        return history.record(self.db, run, self.target, False, result)

    def test_published_office_number_formats_are_preserved(self):
        ids = ['№6.11', 'Офис №808', '17.1+17.4', '17.1–17.5']
        self.assertEqual(self.record(lots=[dict(lot_id=i, status='В продаже') for i in ids]), 'ok')
        for unsafe in ('https://example.com', 'a\nb', 'x' * 121):
            self.assertFalse(history.public_lot_id(unsafe))

    def test_manual_source_failure_remains_visible_and_never_updates_history(self):
        run = self.db.execute('INSERT INTO runs(started) VALUES(?)', (history.now(),)).lastrowid
        target = dict(self.target, site='mr_api')
        status = history.record(self.db, run, target, False, dict(error='missing file', lots=[]))
        self.assertEqual(status, 'manual_error')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM lot_state').fetchone()[0], 0)

    def test_identity_diagnostics_separate_missing_invalid_and_duplicate(self):
        self.assertEqual(history.identity_issues([None, 'A', 'a', 'https://example.com']),
                         dict(missing=1, invalid=1, duplicates=1))

    def test_partial_empty_cannot_trigger_disappearance(self):
        lots = [dict(lot_id=str(i), status='В продаже') for i in range(5)]
        self.assertEqual(self.record(lots=lots), 'ok')
        for _ in range(2):
            self.assertEqual(self.record(lots=[], complete_empty=True,
                                         notes=['Выгрузка неполная']), 'partial_review')
        self.assertEqual(self.db.execute('SELECT SUM(absent) FROM lot_state').fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM events WHERE kind='not_seen_twice'").fetchone()[0], 0)

    def test_confirmed_empty_needs_two_observations(self):
        self.record(lots=[dict(lot_id='A', status='В продаже')])
        self.assertEqual(self.record(lots=[], complete_empty=True), 'ok_empty')
        self.assertEqual(self.db.execute('SELECT absent FROM lot_state').fetchone()[0], 0)
        self.record(lots=[], complete_empty=True)
        self.assertEqual(self.db.execute('SELECT absent FROM lot_state').fetchone()[0], 1)

    def test_sharp_drop_preserves_last_good_state(self):
        lots = [dict(lot_id=str(i), status='В продаже') for i in range(10)]
        self.record(lots=lots)
        self.assertEqual(self.record(lots=lots[:2]), 'partial_review')
        self.assertEqual(self.db.execute('SELECT SUM(missing) FROM lot_state').fetchone()[0], 0)

    def test_auto_is_skipped_unless_explicitly_requested(self):
        connect = history.connect
        entries = [(dict(self.target, site='auto'), False),
                   (dict(self.target, project_id=11, site='real'), False)]
        for include in (False, True):
            db_path = Path(self.tmp.name) / f'collect-{include}.sqlite3'
            calls = []

            def run(indices, *args):
                calls.extend(indices)
                return {i: dict(lots=[dict(lot_id='A', status='В продаже')]) for i in indices}

            with patch.object(history, 'STORE', Path(self.tmp.name)), \
                    patch.object(history, 'connect', side_effect=lambda: connect(db_path)), \
                    patch.object(history, 'targets', return_value=entries), \
                    patch.object(history, 'run_group', side_effect=run):
                history.collect_locked(SimpleNamespace(workers=1, timeout=1, include_auto=include))
            self.assertEqual(set(calls), {0, 1} if include else {1})
            db = connect(db_path)
            self.assertEqual(db.execute("SELECT status FROM attempts WHERE target='10|01'").fetchone()[0], 'auto_review')
            self.assertEqual(db.execute("SELECT COUNT(*) FROM lot_state WHERE target='10|01'").fetchone()[0], 0)
            db.close()


if __name__ == '__main__':
    unittest.main()
