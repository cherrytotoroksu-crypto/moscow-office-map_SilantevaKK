import json
import unittest
from pathlib import Path


DATA = Path(__file__).resolve().parents[1] / "data"


class ReleaseTishinskyUpsideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads((DATA / "site_unified_classifier.json").read_text(encoding="utf-8"))["records"]

    def test_tishinsky_is_one_office_building(self):
        rows = [r for r in self.rows if str(r.get("canonical_project_id")) == "873"]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["subid"], "01")
        self.assertEqual(row["project_office_area"], 2142)
        self.assertEqual(row["project_total_area"], 2880)
        self.assertTrue(any(e["kind"] == "sales_announcement" for e in row["reviewed_timeline"]))

    def test_upside_booking_is_not_a_confirmed_sales_start(self):
        rows = [r for r in self.rows if str(r.get("canonical_project_id")) == "154"]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["project_total_area"], 62635)
        self.assertEqual(row["project_gla"], 40578)
        self.assertIn("экспертной таблицы", row["review_reason"])
        self.assertFalse(any(e["kind"] == "sales_start" for e in row["reviewed_timeline"]))
        historical = [r for r in self.rows if str(r.get("canonical_project_id")) == "561"]
        self.assertEqual(historical[0]["related_project_id"], "154")
        self.assertEqual(historical[0]["status"], "Замороженный")


if __name__ == "__main__":
    unittest.main()
