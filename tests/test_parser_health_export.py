import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import git_snapshot as export
import snapshot_history as history


class ParserHealthExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / 'db.sqlite3'
        self.public = self.root / 'history'
        self.output = self.root / 'parser_health.json'
        self.db_patch = patch.object(history, 'DB', self.db_path)
        self.connect_patch = patch.object(history, 'connect', side_effect=lambda: self.connect(self.db_path))
        self.connect = history.connect
        self.db_patch.start()
        self.connect_patch.start()

    def tearDown(self):
        self.connect_patch.stop()
        self.db_patch.stop()
        self.tmp.cleanup()

    def run_collection(self, statuses, finished=True):
        db = history.connect()
        run = db.execute('INSERT INTO runs(started,finished) VALUES(?,?)',
                         ('2026-12-17T06:00:00+00:00', '2026-12-17T06:01:00+00:00' if finished else None)).lastrowid
        for i, status in enumerate(statuses):
            db.execute('INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?)',
                       (run, f'{i}|01', 'Project', 'Tower', 'site', status, 1, 'secret detail', '{"secret":"value"}'))
        db.commit()
        db.close()

    def test_low_coverage_exports_only_health(self):
        self.run_collection(['ok', 'error', 'error', 'error', 'error'])
        export.publish_with_health('run1', self.output, self.public)
        report = json.loads(self.output.read_text(encoding='utf-8'))
        self.assertFalse(report['published'])
        self.assertFalse(report['coverage']['publishable'])
        self.assertEqual(report['coverage']['required'], 4)
        self.assertEqual(report['counts'], {'ok': 1, 'error': 4})
        self.assertNotIn('secret', self.output.read_text(encoding='utf-8'))
        self.assertFalse((self.public / 'index.json').exists())

    def test_success_exports_health_and_history(self):
        self.run_collection(['ok'])
        export.publish_with_health('run1', self.output, self.public)
        report = json.loads(self.output.read_text(encoding='utf-8'))
        self.assertTrue(report['published'])
        self.assertTrue(report['coverage']['publishable'])
        self.assertTrue((self.public / 'index.json').exists())

    def test_unexpected_error_is_not_swallowed(self):
        self.run_collection(['ok'])
        with patch.object(export, 'publish', side_effect=ValueError('unexpected')):
            with self.assertRaisesRegex(ValueError, 'unexpected'):
                export.publish_with_health('run1', self.output, self.public)
        self.assertFalse(self.output.exists())

    def test_incomplete_run_rejected(self):
        self.run_collection(['ok'], finished=False)
        with self.assertRaisesRegex(ValueError, 'completed'):
            export.read_health(self.public)

    def test_untrusted_labels_and_status_are_redacted(self):
        self.run_collection(['private:https://example.com/token'])
        db = history.connect()
        db.execute("UPDATE attempts SET project='https://example.com/?token=secret'")
        db.commit()
        db.close()
        report = export.read_health(self.public)
        self.assertEqual(report['targets'][0]['project'], '')
        self.assertEqual(report['targets'][0]['status'], 'unknown')

    def test_error_reason_is_public_without_raw_detail(self):
        self.run_collection(['error'])
        db = history.connect()
        db.execute("UPDATE attempts SET detail='Timeout at https://example.com/?token=secret'")
        db.commit()
        db.close()
        report = export.read_health(self.public)
        self.assertEqual(report['targets'][0]['reason'], 'timeout')
        self.assertNotIn('secret', json.dumps(report))

    def test_sminex_protection_is_public_without_raw_detail(self):
        self.run_collection(['error'])
        db = history.connect()
        db.execute("UPDATE attempts SET detail=?", (
            'Sminex: карта сайта закрыта защитной страницей (HTTP 200) https://example.com/?token=secret',))
        db.commit()
        db.close()
        report = export.read_health(self.public)
        self.assertEqual(report['targets'][0]['reason'], 'site_protection')
        self.assertNotIn('secret', json.dumps(report))

    def test_manual_failures_do_not_inflate_automatic_denominator(self):
        coverage = export.coverage({'ok': 4, 'error': 1, 'manual_error': 5}, 10, {})
        self.assertEqual(coverage['required'], 4)
        self.assertTrue(coverage['publishable'])
        self.assertFalse(export.coverage({'manual_error': 5}, 5, {})['publishable'])

    def test_identity_diagnostics_do_not_export_lot_payload(self):
        self.run_collection(['identity_review'])
        db = history.connect()
        raw = {'lots': [{'lot_id': None, 'status': 'В продаже', 'private': 'secret'}]}
        db.execute('UPDATE attempts SET raw_json=?', (json.dumps(raw),))
        db.commit()
        db.close()
        report = export.read_health(self.public)
        self.assertEqual(report['targets'][0]['identity_issues']['missing'], 1)
        self.assertNotIn('secret', json.dumps(report))


if __name__ == '__main__':
    unittest.main()
