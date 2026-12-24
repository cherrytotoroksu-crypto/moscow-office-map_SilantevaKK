import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import core


class SlowTransportTests(unittest.TestCase):
    def tearDown(self):
        core._http_local.session = None

    def test_slow_profile_reuses_session_and_discards_failed_connection(self):
        first, second = Mock(), Mock()
        first.get.side_effect = ['ok', core.requests.ReadTimeout('timeout')]
        second.get.return_value = 'recovered'
        core._http_local.session = None
        with patch.dict(os.environ, {'OFFICE_SNAPSHOT_SLOW': '1'}), \
             patch.object(core.requests, 'Session', side_effect=[first, second]) as factory:
            self.assertEqual(core._http_get('https://example.com'), 'ok')
            with self.assertRaises(core.requests.ReadTimeout):
                core._http_get('https://example.com')
            self.assertEqual(core._http_get('https://example.com'), 'recovered')
        self.assertEqual(factory.call_count, 2)
        first.close.assert_called_once()

    def test_default_profile_keeps_standard_transport(self):
        with patch.dict(os.environ, {'OFFICE_SNAPSHOT_SLOW': '0'}), patch.object(core.requests, 'get', return_value='ok') as get:
            self.assertEqual(core._http_get('https://example.com', timeout=1), 'ok')
        get.assert_called_once_with('https://example.com', timeout=1)
