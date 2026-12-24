import sys
import unittest
import os
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import snapshot_history
import timeout_policy
import core


class SourceTimeoutTests(unittest.TestCase):
    def test_get_applies_slow_profile_to_short_site_timeout(self):
        with patch.dict(os.environ, {'OFFICE_SNAPSHOT_SLOW': '1'}), \
             patch.object(core, '_http_get') as fetch:
            fetch.return_value.status_code = 200
            fetch.return_value.headers = {}
            core.get('https://example.com', timeout=8)
            self.assertEqual(fetch.call_args.kwargs['timeout'], (12, 60))

    def test_recently_failing_sources_use_slow_profile(self):
        for source in ('coldy', 'euler', 'forma', 'lightcity', 'sminex_cards', 'ssk', 'upside_yamskaya'):
            with self.subTest(source=source):
                self.assertGreaterEqual(timeout_policy.process_timeout(source, 90), 300)

    def test_slow_sources_get_longer_process_limits(self):
        self.assertEqual(timeout_policy.process_timeout('stone', 90), 480)
        self.assertEqual(timeout_policy.process_timeout('a101', 90), 360)
        self.assertEqual(timeout_policy.process_timeout('pioneer', 90), 420)
        self.assertEqual(timeout_policy.process_timeout('other', 90), 90)
        self.assertEqual(timeout_policy.process_timeout('stone', 600), 600)

    def test_network_and_browser_limits_only_in_slow_profile(self):
        with patch.dict(os.environ, {'OFFICE_SNAPSHOT_SLOW': '1'}):
            self.assertEqual(timeout_policy.request_timeout(15), (12, 60))
            self.assertEqual(timeout_policy.request_timeout((8, 80)), (12, 80))
            self.assertEqual(timeout_policy.browser_timeout_ms(15000), 120000)
        with patch.dict(os.environ, {'OFFICE_SNAPSHOT_SLOW': '0'}):
            self.assertEqual(timeout_policy.request_timeout(15), 15)
            self.assertEqual(timeout_policy.browser_timeout_ms(15000), 15000)

    def test_sminex_card_catalogs_allow_individual_requests(self):
        for source, minimum in [('sminex_cards', 300), ('sminex_tishinskiy', 300),
                                ('sminex_luzhnetskiy', 480)]:
            with self.subTest(source=source), patch.object(snapshot_history, 'run_group') as run:
                snapshot_history.run_source_group((source,), [1], Path('unused'), 90, False, None)
                self.assertEqual(run.call_args.args[2], minimum)
