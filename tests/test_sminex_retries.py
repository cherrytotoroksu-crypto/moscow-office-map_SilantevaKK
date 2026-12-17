import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.sminex_cards import fetch_cards


class SminexRetryTests(unittest.TestCase):
    def test_only_transient_card_errors_are_retried(self):
        calls = []

        def fetch(url):
            calls.append(url)
            if url == 'timeout' and calls.count(url) == 1:
                return None, 'https://sminex.com/card: ReadTimeout'
            if url == 'forbidden':
                return None, 'https://sminex.com/card: HTTP 403'
            if url == 'invalid':
                return None, 'не найдена цена'
            return {'lot_id': url}, 'в продаже'

        with patch('sites.sminex_cards.time.sleep') as sleep:
            results = fetch_cards(fetch, ['timeout', 'forbidden', 'invalid'], 1)
        self.assertEqual(calls.count('timeout'), 2)
        self.assertEqual(calls.count('forbidden'), 1)
        self.assertEqual(calls.count('invalid'), 1)
        self.assertEqual(results[0][0]['lot_id'], 'timeout')
        sleep.assert_called_once()
