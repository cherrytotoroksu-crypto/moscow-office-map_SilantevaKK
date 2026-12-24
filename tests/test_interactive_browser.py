import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import core
import interactive_browser as browser
from sites import ryabov


class InteractiveTests(unittest.TestCase):
    def test_challenge_detection(self):
        self.assertTrue(browser.is_challenge(403, 'application/json', b''))
        self.assertTrue(browser.is_challenge(200, 'text/html', b'<title>Just a moment</title>'))
        self.assertFalse(browser.is_challenge(200, 'text/html', b'<p>Office catalog</p>'))
        self.assertFalse(browser.is_challenge(200, 'application/json', b'"showcaptcha"'))

    def test_manual_is_opt_in_and_skip_is_not_retried(self):
        response = SimpleNamespace(status_code=403, headers={}, content=b'')
        with patch.dict(os.environ, {'OFFICE_INTERACTIVE_BROWSER': '0'}), \
             patch.object(core.requests, 'get', return_value=response), \
             patch.object(core, 'interactive_get') as manual:
            with self.assertRaises(RuntimeError):
                core.get('https://example.com', retries=1)
            manual.assert_not_called()
        with patch.dict(os.environ, {'OFFICE_INTERACTIVE_BROWSER': '1'}), \
             patch.object(core.requests, 'get', return_value=response) as fetch, \
             patch.object(core, 'interactive_get', side_effect=RuntimeError('skip')) as manual:
            with self.assertRaisesRegex(RuntimeError, 'skip'):
                core.get('https://example.com')
            self.assertEqual(fetch.call_count, 1)
            manual.assert_called_once()

    def test_browser_navigation_without_interaction(self):
        page = SimpleNamespace(goto=lambda url, **kw: 'response')
        with patch.dict(os.environ, {'OFFICE_INTERACTIVE_BROWSER': '0'}):
            self.assertEqual(browser.goto_with_manual(page, 'https://example.com'), 'response')
            self.assertEqual(browser.launch_options(), {})

    def test_public_post_manual_on_challenge(self):
        response = SimpleNamespace(status_code=429, headers={}, content=b'')
        headers = {'Referer': 'https://example.com/offices'}
        with patch.dict(os.environ, {'OFFICE_INTERACTIVE_BROWSER': '1'}), \
             patch.object(core.requests, 'post', return_value=response), \
             patch.object(core, 'interactive_get', return_value='result') as manual:
            self.assertEqual(core.post('https://example.com/api', headers=headers,
                                       timeout=10, json={'page': 1}), 'result')
            manual.assert_called_once_with('https://example.com/api', headers, {}, post_body={'json': {'page': 1}})

    def test_ryabov_exact_duplicate_only(self):
        row = dict(name='БР-6-4-1', floor=6, area=50, price=100)
        rows, removed = ryabov.deduplicate_catalog([row, row.copy()])
        self.assertEqual(removed, 1)
        self.assertEqual(len(ryabov.parse_catalog(rows)), 1)
        rows, removed = ryabov.deduplicate_catalog([row, dict(row, price=200)])
        self.assertEqual(removed, 0)
        with self.assertRaises(ValueError):
            ryabov.parse_catalog(rows)
