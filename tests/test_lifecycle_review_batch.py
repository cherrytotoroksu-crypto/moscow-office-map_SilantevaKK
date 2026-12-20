import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from classifier_timeline import attach_timeline


class LifecycleReviewBatchTests(unittest.TestCase):
    def test_announcements_keep_original_scope_and_do_not_change_actual_dates(self):
        rows = [
            {"canonical_project_id": pid, "subid": sub, "commission_year": 2024,
             "commission_quarter": 1}
            for pid, sub in (("141", "01"), ("141", "02"), ("108", "01"), ("252", "01"))
        ]
        attach_timeline(rows)
        for row in rows:
            self.assertEqual((row["commission_year"], row["commission_quarter"]), (2024, 1))
            self.assertTrue(row["reviewed_timeline"])
        self.assertEqual(rows[0]["reviewed_timeline"], rows[1]["reviewed_timeline"])
        self.assertEqual({e["kind"] for e in rows[0]["reviewed_timeline"]},
                         {"sales_announcement", "construction_milestone"})
        self.assertEqual(rows[2]["reviewed_timeline"][0]["kind"], "sales_announcement")

    def test_upside_plan_is_project_scoped(self):
        row = {"canonical_project_id": "154", "subid": "01", "commission_year": 2028,
               "commission_quarter": 1}
        attach_timeline([row])
        event = row["reviewed_timeline"][0]
        self.assertIsNone(event["subid"])
        self.assertEqual((event["kind"], event["year"], event["quarter"]),
                         ("commission_planned", 2030, 2))
        self.assertIn("феврале 2027", event["qualifier"])
        self.assertIn("бронирование", event["qualifier"])
        self.assertEqual(row["commission_year"], 2028)


if __name__ == "__main__":
    unittest.main()
