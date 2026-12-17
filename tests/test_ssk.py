import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "lot_scraper"), str(ROOT / "lot_scraper" / "sites")]
import ssk


class SskTransportTests(unittest.TestCase):
    def test_timeout_is_reported_without_proxy_details(self):
        error = requests.ReadTimeout("https://user:secret@example.test")
        with patch.object(ssk.requests, "post", side_effect=error) as post, patch.object(ssk.time, "sleep"):
            with self.assertRaises(ssk.SSKTransportError) as caught:
                ssk._post({})
        self.assertEqual(post.call_count, 2)
        self.assertIn("тайм-аут ожидания ответа", str(caught.exception))
        self.assertNotIn("secret", str(caught.exception))

    def test_no_http_response_and_forbidden_are_distinct(self):
        no_response = Mock(status_code=0)
        forbidden = Mock(status_code=403)
        forbidden.raise_for_status.side_effect = requests.HTTPError(response=forbidden)
        with patch.object(ssk.requests, "post", return_value=no_response), patch.object(ssk.time, "sleep"):
            with self.assertRaisesRegex(ssk.SSKTransportError, "без HTTP-ответа"):
                ssk._post({})
        with patch.object(ssk.requests, "post", return_value=forbidden) as post:
            with self.assertRaisesRegex(ssk.SSKTransportError, "HTTP 403"):
                ssk._post({})
        self.assertEqual(post.call_count, 1)

    def test_invalid_json_and_valid_catalog(self):
        response = Mock(status_code=200)
        response.json.side_effect = ValueError("not JSON")
        with patch.object(ssk.requests, "post", return_value=response):
            with self.assertRaisesRegex(ValueError, "JSON"):
                ssk._post({})
        response.json.side_effect = None
        response.json.return_value = {"data": {"data": [], "total": 0}}
        with patch.object(ssk.requests, "post", return_value=response):
            self.assertEqual(ssk._post({})["total"], 0)


if __name__ == "__main__":
    unittest.main()
