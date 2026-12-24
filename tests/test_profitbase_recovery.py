import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import profitbase as pb


def response(status=200, **body):
    return SimpleNamespace(status_code=status, json=lambda: body)


class ProfitbaseRecoveryTests(unittest.TestCase):
    def test_short_pages_without_count_continue_until_empty(self):
        with patch.object(pb, '_token', return_value='token'), patch.object(pb.requests, 'get', side_effect=[
            response(data={'properties': [{'id': 1}]}),
            response(data={'properties': [{'id': 2}]}),
            response(data={'properties': []})
        ]) as fetch:
            rows, total, complete = pb._props('example', 'https://example.com', 1)
        self.assertEqual(([row['id'] for row in rows], total, complete), ([1, 2], None, True))
        self.assertEqual([call.kwargs['params']['offset'] for call in fetch.call_args_list], [0, 1, 2])

    def test_repeated_page_without_count_is_partial(self):
        with patch.object(pb, '_token', return_value='token'), patch.object(pb.requests, 'get', side_effect=[
            response(data={'properties': [{'id': 1}]}),
            response(data={'properties': [{'id': 1}]})
        ]):
            rows, total, complete = pb._props('example', 'https://example.com', 1)
        self.assertEqual((len(rows), total, complete), (1, None, False))

    def test_late_failure_preserves_partial_rows_without_token_in_error(self):
        with patch.object(pb, '_token', return_value='private-token'), patch.object(pb.requests, 'get', side_effect=[
            response(data={'properties': [{'id': 1}], 'filteredCount': 2}),
            pb.requests.ReadTimeout('url?access_token=private-token'),
            pb.requests.ReadTimeout(), pb.requests.ReadTimeout()
        ]), patch.object(pb.time, 'sleep'):
            rows, total, complete = pb._props('example', 'https://example.com', 1)
        self.assertEqual((len(rows), total, complete), (1, 2, False))

    def test_refreshes_expired_token_once(self):
        with patch.object(pb, '_token', side_effect=['old', 'new']), patch.object(pb, '_tok', {}), \
             patch.object(pb.requests, 'get', side_effect=[response(401),
                 response(data={'properties': [{'id': 1}], 'filteredCount': 1})]) as fetch:
            rows, total, complete = pb._props('example', 'https://example.com', 1)
        self.assertEqual((len(rows), total, complete), (1, 1, True))
        self.assertEqual(fetch.call_args.kwargs['params']['access_token'], 'new')

    def test_error_does_not_expose_url(self):
        with patch.object(pb.time, 'sleep'), self.assertRaisesRegex(RuntimeError, 'Profitbase: ReadTimeout') as err:
            pb._request(lambda *a, **k: (_ for _ in ()).throw(pb.requests.ReadTimeout('secret-token')),
                        'https://example.com/?access_token=secret-token')
        self.assertNotIn('secret-token', str(err.exception))
