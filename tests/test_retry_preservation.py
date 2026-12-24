import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from snapshot_history import preserve_previous_attempt


class RetryPreservationTests(unittest.TestCase):
    def test_shorter_partial_does_not_replace_previous(self):
        raw = json.dumps({'lots': [1, 2, 3]})
        self.assertTrue(preserve_previous_attempt(raw, 'partial_review', {'lots': [1]}))
        self.assertFalse(preserve_previous_attempt(raw, 'partial_review', {'lots': [1, 2, 3, 4]}))
        self.assertFalse(preserve_previous_attempt(raw, 'partial_review', {'lots': [], 'complete_empty': True}))
        self.assertFalse(preserve_previous_attempt(raw, 'error', {'lots': []}))
