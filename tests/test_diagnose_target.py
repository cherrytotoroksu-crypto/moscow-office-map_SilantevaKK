import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import diagnose_target as diagnostic


class DiagnosticTests(unittest.TestCase):
    def test_error_summary_omits_raw_url(self):
        target = dict(project_id=1, sub_id='01', site='test')
        result = SimpleNamespace(error='https://example.test/?token=secret: HTTP 503', lots=[])
        with patch.object(diagnostic.history, 'targets', return_value=[(target, False)]), \
             patch.object(diagnostic.importlib, 'import_module', return_value=SimpleNamespace(run=lambda _: result)):
            data = diagnostic.diagnose('1|01')
        self.assertEqual(data['http_status'], 503)
        self.assertEqual(data['reason'], 'http')
        self.assertNotIn('secret', str(data))

    def test_only_registered_target_and_limited_fields(self):
        target = dict(project_id=1, sub_id='01', site='test')
        result = SimpleNamespace(error=None, lots=[dict(lot_id=None, status='В продаже',
                                  lot_name='Office', area=10, floor=2, private='secret')])
        with patch.object(diagnostic.history, 'targets', return_value=[(target, False)]), \
             patch.object(diagnostic.importlib, 'import_module', return_value=SimpleNamespace(run=lambda _: result)):
            data = diagnostic.diagnose('1|01')
            self.assertEqual(data['identity']['missing'], 1)
            self.assertNotIn('private', str(data))
            with self.assertRaises(ValueError):
                diagnostic.diagnose('2|01')
