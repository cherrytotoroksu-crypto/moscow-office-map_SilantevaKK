import contextlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import source_recovery as recovery


class StoneRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.target = dict(project_id=1, sub_id='01', project='P', corpus='A', site='stone',
                           stone_projects='1', stone_housing='A')
        original = recovery.history.connect
        self.patches = [patch.object(recovery.history, 'targets', return_value=[(self.target, False)]),
                        patch.object(recovery.history, 'connect', side_effect=lambda: original(self.root / 'db.sqlite')),
                        patch.object(recovery.history, 'collection_lock', side_effect=contextlib.nullcontext)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def test_export_filters_private_fields_and_merge_validates(self):
        lot = dict(lot_id='A1', status='В продаже', area=10, private='secret')
        path = self.root / 'recovery.json'
        with patch.object(recovery.history, 'run_group', return_value={0: dict(lots=[lot])}):
            recovery.export(path)
        self.assertNotIn('secret', path.read_text(encoding='utf-8'))
        db = recovery.history.connect()
        run = db.execute("INSERT INTO runs(started,finished) VALUES('start','end')").lastrowid
        recovery.history.record(db, run, self.target, False, dict(error='timeout', lots=[]))
        db.commit()
        db.close()
        recovery.merge(path)
        db = recovery.history.connect()
        self.assertEqual(db.execute('SELECT status FROM attempts').fetchone()[0], 'ok')
        self.assertEqual(db.execute('SELECT COUNT(*) FROM observations').fetchone()[0], 1)
        db.close()

    def test_invalid_recovery_does_not_replace_failure(self):
        db = recovery.history.connect()
        run = db.execute("INSERT INTO runs(started,finished) VALUES('start','end')").lastrowid
        recovery.history.record(db, run, self.target, False, dict(error='timeout', lots=[]))
        db.commit()
        db.close()
        path = self.root / 'bad.json'
        path.write_text(json.dumps({'1|01': {'lots': [{'status': 'В продаже'}]}}), encoding='utf-8')
        recovery.merge(path)
        db = recovery.history.connect()
        self.assertEqual(db.execute('SELECT status FROM attempts').fetchone()[0], 'error')
        db.close()
