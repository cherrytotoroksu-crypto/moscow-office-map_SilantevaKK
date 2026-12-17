import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from classifier_timeline import attach_timeline, apply_layer_date_reviews


class TimelineTests(unittest.TestCase):
    def test_building_and_project_scopes(self):
        rows = [dict(canonical_project_id="216", subid="03", commission_year=2025),
                dict(canonical_project_id="216", subid="04", commission_year=2025),
                dict(canonical_project_id="216", subid="02", commission_year=2025)]
        attach_timeline(rows)
        self.assertEqual((rows[0]["commission_year"], rows[0]["commission_quarter"]), (2026, 2))
        self.assertEqual((rows[1]["commission_year"], rows[1]["commission_quarter"]), (2027, 2))
        self.assertEqual(rows[2]["commission_year"], 2025)
        self.assertNotIn("reviewed_timeline", rows[2])

    def test_project_events_do_not_replace_building_dates(self):
        row = dict(canonical_project_id="171", subid="01", commission_year=2025)
        attach_timeline([row])
        self.assertTrue(row["reviewed_timeline"])
        self.assertEqual(row["commission_year"], 2025)
        self.assertTrue(all(e["source"].startswith("https://") for e in row["reviewed_timeline"]))

    def test_zvenigorodskaya_keeps_previous_and_current_plans(self):
        row = dict(canonical_project_id="97", subid="01", commission_year=2029)
        attach_timeline([row])
        plans = [e["quarter"] for e in row["reviewed_timeline"] if e["kind"] == "commission_planned"]
        self.assertEqual(plans, [4, 2])
        self.assertEqual((row["commission_year"], row["commission_quarter"]), (2029, 2))

    def test_layer_review_is_idempotent(self):
        review = json.loads((ROOT / "data/classifier_layer_date_reviews.json").read_text(encoding="utf-8"))[0]
        row = dict(canonical_project_id=review["layer_project_id"], canonical_name=review["canonical_name"],
                   input_year=2028, input_quarter=4, input_date_kind="planned")
        apply_layer_date_reviews([row])
        apply_layer_date_reviews([row])
        self.assertEqual(row["input_year"], 2029)
        self.assertEqual(row["previous_input_date"]["year"] if "year" in row["previous_input_date"]
                         else row["previous_input_date"]["input_year"], 2028)
