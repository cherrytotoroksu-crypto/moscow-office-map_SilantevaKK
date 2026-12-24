import sys
import unittest
import json
import sqlite3
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from desktop_app import project_groups
from desktop_export import safe_cell, run_summary


class DesktopTests(unittest.TestCase):
    def test_project_groups_keep_corpora_together(self):
        groups = project_groups({'12|01': dict(project_id=12, project='А'),
                                 '12|02': dict(project_id=12, project='А'),
                                 '13|01': dict(project_id=13, project='Б')})
        self.assertEqual(groups['12']['keys'], ['12|01', '12|02'])
        self.assertEqual(groups['13']['keys'], ['13|01'])

    def test_csv_formula_guard_preserves_numbers(self):
        self.assertEqual(safe_cell('=1+1'), "'=1+1")
        self.assertEqual(safe_cell(123.5), 123.5)
        self.assertEqual(safe_cell('Офис'), 'Офис')

    def test_failed_run_is_not_reported_as_success(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            with sqlite3.connect(path / 'lots.sqlite3') as db:
                db.execute('CREATE TABLE attempts(target TEXT, status TEXT, count INTEGER, detail TEXT, run_id INTEGER)')
                db.execute('INSERT INTO attempts VALUES(?,?,?,?,?)',
                           ('283|01', 'error', 0, json.dumps(['ReadTimeout']), 1))
            db.close()
            summary = run_summary(path, 1)
            self.assertEqual(summary['ok'], 0)
            self.assertEqual(summary['review'], 1)
            self.assertEqual(summary['retry_keys'], ['283|01'])
