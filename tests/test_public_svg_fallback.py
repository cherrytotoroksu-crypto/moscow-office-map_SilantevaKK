import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import browser
import interactive_browser
import snapshot_history


class PublicSvgTests(unittest.TestCase):
    def test_rejects_non_tilda_or_parameterized_urls(self):
        for url in ('https://example.com/a.svg', 'http://static.tildacdn.com/a.svg',
                    'https://static.tildacdn.com/a.svg?token=x'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                browser.public_svg(url)

    def test_sminex_protection_is_recognized(self):
        self.assertTrue(interactive_browser.is_challenge(
            200, 'text/html', b'<html><div class="gorizontal-vertikal"></div></html>'))
        self.assertFalse(interactive_browser.is_challenge(200, 'application/xml', b'<urlset/>'))

    def test_failed_retry_keeps_partial_error_result(self):
        previous = {'lots': [{'lot_id': '1'}], 'error': 'partial'}
        self.assertTrue(snapshot_history.preserve_previous_attempt(
            previous, 'error', {'lots': [], 'error': 'timeout'}))
        self.assertFalse(snapshot_history.preserve_previous_attempt(
            previous, 'error', {'lots': [], 'complete_empty': True}))
