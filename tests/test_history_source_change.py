import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import git_snapshot as export
import snapshot_history as history


class SourceChangeTests(unittest.TestCase):
    def test_catalog_change_with_same_adapter_starts_new_baseline(self):
        self.target['url'] = 'https://example.com/catalog-a'
        self.collect('roomfi', ['A'])
        self.target['url'] = 'https://example.com/catalog-b'
        self.collect('roomfi', ['A'], price=200)
        self.collect('roomfi', ['A'], price=250)
        db = history.connect()
        self.assertEqual(db.execute('SELECT kind FROM events ORDER BY id').fetchall(),
                         [('baseline',), ('baseline',), ('price_changed',)])
        db.close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.connect = history.connect
        self.patch = patch.object(history, 'connect', side_effect=lambda: self.connect(self.root / 'db.sqlite3'))
        self.patch.start()
        self.target = dict(project_id=171, sub_id='01', project='QOOB', corpus='', site='roomfi')

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def collect(self, site, ids=(), price=100, **result):
        db = history.connect()
        run = db.execute("INSERT INTO runs(started,finished) VALUES('2026-12-17','2026-12-17')").lastrowid
        lots = [dict(lot_id=i, status='В продаже', price_total=price, price_m2=10, area=10) for i in ids]
        with db:
            status = history.record(db, run, dict(self.target, site=site), False, dict(lots=lots, **result))
        db.close()
        return status

    def test_change_baselines_without_comparing_or_losing_events(self):
        self.collect('roomfi', list('ABCDEF'))
        self.assertEqual(self.collect('qoob', ['A'], price=200), 'ok')
        db = history.connect()
        self.assertEqual(db.execute('SELECT kind FROM events ORDER BY id').fetchall(), [('baseline',)] * 7)
        self.assertEqual(db.execute('SELECT lot_id,price FROM lot_state').fetchall(), [('a', 200)])
        self.assertEqual(db.execute('SELECT site FROM target_state').fetchone()[0], 'qoob')
        db.close()
        self.collect('qoob', ['A'], price=250)
        db = history.connect()
        self.assertEqual(db.execute('SELECT kind FROM events ORDER BY id DESC LIMIT 1').fetchone()[0], 'price_changed')
        db.close()

    def test_failed_and_partial_do_not_replace_source(self):
        self.collect('roomfi', ['A'])
        self.assertEqual(self.collect('qoob', error='timeout'), 'error')
        self.assertEqual(self.collect('qoob', ['B'], notes=['выгрузка неполная']), 'partial_review')
        db = history.connect()
        self.assertEqual(db.execute('SELECT site FROM target_state').fetchone()[0], 'roomfi')
        self.assertEqual(db.execute('SELECT lot_id FROM lot_state').fetchall(), [('a',)])
        db.close()

    def test_empty_new_source_and_unknown_seed(self):
        public = self.root / 'public'
        export.write(public / 'state.json', dict(version=1, lots=[dict(
            target='171|01', lot_id='a', price=100, price_m2=10, missing=0, absent=0)],
            successful_targets=['171|01']))
        export.seed(public)
        self.assertEqual(self.collect('qoob', complete_empty=True), 'ok_empty')
        self.assertEqual(self.collect('qoob', ['A']), 'ok')
        db = history.connect()
        self.assertEqual(db.execute('SELECT kind FROM events').fetchall(), [('new',)])
        db.close()

    def test_legacy_public_run_recovers_last_successful_source(self):
        public = self.root / 'public'
        export.write(public / 'state.json', dict(version=1, lots=[], successful_targets=['171|01']))
        export.write(public / 'runs/2026-12.json', [
            dict(started='2026-12-15', attempts=[dict(target='171|01', site='roomfi', status='ok')]),
            dict(started='2026-12-16', attempts=[dict(target='171|01', site='qoob', status='error')])])
        export.seed(public)
        db = history.connect()
        self.assertEqual(db.execute('SELECT site FROM target_state').fetchone()[0], 'roomfi')
        db.close()

    def test_published_source_survives_reseed(self):
        public = self.root / 'public'
        self.collect('roomfi', ['A'])
        export.publish('first', public)
        state = export.read(public / 'state.json', {})
        self.assertEqual(state['target_sources'], {'171|01': 'roomfi'})
        (self.root / 'db.sqlite3').unlink()
        export.seed(public)
        self.collect('qoob', ['A'], price=200)
        export.publish('second', public)
        events = export.read(public / 'events/2026-12.json', [])
        self.assertEqual([e['kind'] for e in events], ['baseline', 'baseline'])
        self.assertEqual(export.read(public / 'state.json', {})['target_sources'], {'171|01': 'qoob'})

    def test_catalog_signature_survives_reseed(self):
        public = self.root / 'public'
        self.target['url'] = 'https://example.com/a'
        self.collect('roomfi', ['A'])
        export.publish('first', public)
        (self.root / 'db.sqlite3').unlink()
        export.seed(public)
        self.target['url'] = 'https://example.com/b'
        self.collect('roomfi', ['A'], price=200)
        db = history.connect()
        self.assertEqual(db.execute('SELECT kind FROM events').fetchall(), [('baseline',)])
        db.close()

    def test_legacy_sqlite_schema_upgrades(self):
        path = self.root / 'legacy.sqlite3'
        db = sqlite3.connect(path)
        db.execute('CREATE TABLE target_state(target TEXT PRIMARY KEY,last_run INTEGER NOT NULL)')
        db.execute("INSERT INTO target_state VALUES('171|01',1)")
        db.commit()
        db.close()
        db = self.connect(path)
        self.assertIn('site', [r[1] for r in db.execute('PRAGMA table_info(target_state)')])
        db.close()
