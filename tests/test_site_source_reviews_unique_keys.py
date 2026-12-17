import json
import unittest
from pathlib import Path


class SourceReviewKeysTests(unittest.TestCase):
    def test_no_duplicate_keys(self):
        def unique_object(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    self.fail(f"Duplicate review key: {key}")
                result[key] = value
            return result

        path = Path(__file__).resolve().parents[1] / "data" / "site_source_reviews.json"
        json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
