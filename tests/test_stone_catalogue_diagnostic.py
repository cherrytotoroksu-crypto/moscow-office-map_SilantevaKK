import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import diagnose_stone_catalogue as diagnostic


class StoneCatalogueDiagnosticTests(unittest.TestCase):
    def test_registered_targets_only(self):
        target = dict(project_id=1, sub_id='01', site='stone', stone_projects='617', stone_housing='A')
        with patch.object(diagnostic.history, 'targets', return_value=[(target, False)]), \
             patch.object(diagnostic.stone, '_load', return_value=([
                 dict(housing='A', type_name='Офис', id='private')], 1)):
            data = diagnostic.inspect(['1|01'])
            self.assertEqual(data[0]['scopes'][0]['count'], 1)
            self.assertNotIn('private', str(data))
            with self.assertRaises(ValueError):
                diagnostic.inspect(['2|01'])
