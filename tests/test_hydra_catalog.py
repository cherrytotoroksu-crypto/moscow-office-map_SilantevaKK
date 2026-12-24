import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lot_scraper'))
sys.path.insert(0, str(ROOT / 'lot_scraper' / 'sites'))
import hydra


class HydraCatalogTest(unittest.TestCase):
    def test_invalid_response_is_error(self):
        target = dict(project_id=165, sub_id='01', project='Opus', corpus='Opus',
                      url='https://opus-bc.ru/api/hydra/data')
        with patch.object(hydra, 'get', return_value=Mock(json=lambda: {'error': 'timeout'})):
            result = hydra.run(target)
        self.assertTrue(result.error)
        self.assertFalse(result.lots)

    def test_missing_identity_is_not_string_none(self):
        target = dict(project_id=165, sub_id='01', project='Opus', corpus='Opus',
                      url='https://opus-bc.ru/api/hydra/data')
        data = {'apartments': {'a': {'t': 'Офис', 'st': 1, 'sq': 100, 'tc': 50000000}}}
        with patch.object(hydra, 'get', return_value=Mock(json=lambda: data)):
            result = hydra.run(target)
        self.assertIsNone(result.lots[0]['lot_id'])
