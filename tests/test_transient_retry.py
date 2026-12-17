import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from snapshot_history import retryable_error


class TransientRetryTests(unittest.TestCase):
    def test_network_failures_are_retryable(self):
        for detail in ('таймаут 90 с', 'ConnectionError: connection refused',
                       'HTTP 429', 'HTTP 503', 'net::ERR_CONNECTION_RESET'):
            with self.subTest(detail=detail):
                self.assertTrue(retryable_error(detail))

    def test_other_failures_are_not_retried(self):
        for detail in (None, '', 'HTTP 403', 'HTTP 404', 'invalid lot identity'):
            with self.subTest(detail=detail):
                self.assertFalse(retryable_error(detail))
