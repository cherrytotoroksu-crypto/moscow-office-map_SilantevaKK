import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
import snapshot_history


class SourceTimeoutTests(unittest.TestCase):
    def test_sminex_card_catalogs_allow_individual_requests(self):
        for source, minimum in [('sminex_cards', 180), ('sminex_tishinskiy', 180),
                                ('sminex_luzhnetskiy', 240)]:
            with self.subTest(source=source), patch.object(snapshot_history, 'run_group') as run:
                snapshot_history.run_source_group((source,), [1], Path('unused'), 90, False, None)
                self.assertEqual(run.call_args.args[2], minimum)
