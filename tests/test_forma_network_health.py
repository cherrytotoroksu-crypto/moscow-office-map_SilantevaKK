import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import forma


class FormaNetworkHealthTests(unittest.TestCase):
    def setUp(self):
        forma._network_failures = 0
        forma._network_open_until = 0.0

    def tearDown(self):
        forma._network_failures = 0
        forma._network_open_until = 0.0

    def test_repeated_timeouts_open_circuit_and_recover(self):
        with patch.object(forma.requests, 'post', side_effect=forma.requests.exceptions.Timeout) as post, \
             patch.object(forma.time, 'sleep'), patch.object(forma.time, 'monotonic', return_value=100):
            for _ in range(3):
                with self.assertRaises(RuntimeError):
                    forma._post(1, 1)
            self.assertEqual(post.call_count, 3)
        response = Mock(status_code=200)
        response.json.return_value = {'total': 0}
        with patch.object(forma.requests, 'post', return_value=response), \
             patch.object(forma.time, 'monotonic', return_value=161):
            self.assertEqual(forma._post(1, 1), {'total': 0})

    def test_incomplete_pagination_is_an_error(self):
        target = dict(project_id=1, sub_id='01', project='P', corpus='C', url='', forma_project=1)
        with patch.object(forma, '_load', return_value=([], 10, [])):
            self.assertIn('из 10', forma.run(target).error)
