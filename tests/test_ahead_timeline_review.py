import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from classifier_timeline import attach_timeline


class AheadTimelineReviewTests(unittest.TestCase):
    def test_announcement_does_not_replace_commission_date(self):
        row = {
            "canonical_project_id": "109",
            "subid": "01",
            "commission_year": 2026,
            "commission_quarter": 2,
        }
        attach_timeline([row])
        events = {event["kind"]: event for event in row["reviewed_timeline"]}
        self.assertEqual((events["sales_start"]["year"], events["sales_start"]["quarter"]), (2023, 1))
        announcement = events["commission_announcement"]
        self.assertEqual((announcement["year"], announcement["quarter"]), (2026, 4))
        self.assertIn("30.10.2026", announcement["qualifier"])
        self.assertIn("Точная дата выдачи неизвестна", announcement["qualifier"])
        self.assertEqual((row["commission_year"], row["commission_quarter"]), (2026, 2))
        self.assertNotIn("previous_commission", row)
        self.assertIn(announcement["source"], row["source_links"])


if __name__ == "__main__":
    unittest.main()
