import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from snapshot_history import collection_group, retryable_error, run_source_group
from threading import BoundedSemaphore
from unittest.mock import patch


class TransientRetryTests(unittest.TestCase):
    def test_a101_and_profitbase_share_only_identical_catalogues(self):
        a = dict(site='a101', a101_project='one')
        self.assertEqual(collection_group(a), collection_group(dict(a, sub_id='02')))
        self.assertNotEqual(collection_group(a), collection_group(dict(a, a101_project='two')))
        p = dict(site='profitbase', pb_domain='pb.example', pb_referer='https://example.com')
        self.assertEqual(collection_group(p), collection_group(dict(p, pb_house=2)))
        self.assertNotEqual(collection_group(p), collection_group(dict(p, pb_domain='other.example')))

    def test_stone_catalogues_are_isolated_but_corpora_share_a_query(self):
        a = dict(site='stone', stone_projects='617')
        self.assertEqual(collection_group(a), collection_group(dict(a, sub_id='02')))
        self.assertNotEqual(collection_group(a), collection_group(dict(a, stone_projects='9,581')))
        self.assertNotEqual(collection_group(a), collection_group(dict(a, stone_direction='2')))
        self.assertNotEqual(collection_group(dict(a, stone_whole=True, url='a')),
                            collection_group(dict(a, stone_whole=True, url='b')))
        self.assertEqual(collection_group(dict(site='other')), ('other',))

    def test_stone_group_releases_gate_on_failure(self):
        gate = BoundedSemaphore(1)
        with patch('snapshot_history.run_group', side_effect=ValueError('failed')):
            with self.assertRaises(ValueError):
                run_source_group(('stone',), [1], 'unused', 1, False, gate)
        self.assertTrue(gate.acquire(blocking=False))
        gate.release()

    def test_network_failures_are_retryable(self):
        for detail in ('таймаут 90 с', 'ConnectionError: connection refused',
                       'HTTP 429', 'HTTP 503', 'net::ERR_CONNECTION_RESET'):
            with self.subTest(detail=detail):
                self.assertTrue(retryable_error(detail))

    def test_other_failures_are_not_retried(self):
        for detail in (None, '', 'HTTP 403', 'HTTP 404', 'invalid lot identity'):
            with self.subTest(detail=detail):
                self.assertFalse(retryable_error(detail))
