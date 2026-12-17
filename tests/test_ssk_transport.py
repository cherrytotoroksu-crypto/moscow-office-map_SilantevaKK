import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import ssk


class SSKTransportTests(unittest.TestCase):
    def test_timeout_is_bounded(self):
        with patch.object(ssk.requests, 'post', side_effect=ssk.requests.ReadTimeout('timed out')) as post, \
             patch.object(ssk.time, 'sleep'):
            with self.assertRaisesRegex(ssk.SSKTransportError, 'тайм-аут ожидания ответа'):
                ssk._post({})
        self.assertEqual(post.call_count, 2)
        self.assertEqual(post.call_args.kwargs['timeout'], 15)

    def test_bad_request_is_not_retried(self):
        response = Mock(status_code=400)
        error = ssk.requests.HTTPError(response=response)
        with patch.object(ssk.requests, 'post', side_effect=error) as post:
            with self.assertRaisesRegex(RuntimeError, 'HTTP 400'):
                ssk._post({})
        self.assertEqual(post.call_count, 1)

    def test_schema_error_is_not_retried(self):
        response = Mock()
        response.json.return_value = {'data': {}}
        with patch.object(ssk.requests, 'post', return_value=response) as post:
            with self.assertRaises(ValueError):
                ssk._post({})
        self.assertEqual(post.call_count, 1)

    def test_transport_failure_stops_outer_retry(self):
        target = dict(ssk_city=22, ssk_project='Сити Строгино', ssk_project_id=128)
        with patch.object(ssk, '_load', side_effect=ssk.SSKTransportError('API unavailable')):
            result = ssk.run(target)
        self.assertTrue(result.no_retry)
        self.assertEqual(result.error, 'API unavailable')
