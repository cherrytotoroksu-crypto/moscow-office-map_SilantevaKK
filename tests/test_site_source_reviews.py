import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SiteSourceReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads((ROOT / "data/site_unified_classifier.json").read_text(encoding="utf-8"))["records"]
        cls.by_id = {r["canonical_building_id"]: r for r in cls.rows if r.get("canonical_building_id")}

    def test_prime_requires_approval(self):
        for key in ("181:01", "180:03"):
            self.assertIn("Prime", self.by_id[key]["class_review_status"])
            self.assertNotEqual(self.by_id[key].get("cls"), "Prime")

    def test_city_towers_have_distinct_areas(self):
        self.assertEqual(self.by_id["245:01"]["gba"], 58800)
        self.assertEqual(self.by_id["245:02"]["gba"], 26200)
        self.assertEqual(self.by_id["245:01"]["gla"], 52034)
        self.assertEqual(self.by_id["245:02"]["gla"], 21273)

    def test_emotion_building_and_section_are_distinct(self):
        row = self.by_id["262:01"]
        self.assertEqual(row["tower_label"], "Корпус 1, секция 3")
        self.assertIn("tower_label", row["reviewed_fields"])

    def test_qoob_is_one_project_with_two_buildings(self):
        self.assertEqual(self.by_id["171:01"]["tower_label"], "Корпус Q")
        self.assertEqual(self.by_id["171:02"]["tower_label"], "Корпус B")
        self.assertIn("600", self.by_id["171:02"]["legacy_ids"])
        self.assertIsNone(self.by_id["171:01"]["gla"])

    def test_project_areas_are_not_building_gla(self):
        row = self.by_id["147:01"]
        self.assertEqual(row["project_total_area"], 174000)
        self.assertIsNone(row["gla"])
        self.assertNotIn("project_gba", row.get("reviewed_fields", []))

    def test_external_project_gla_is_not_copied_to_towers(self):
        for key in ("194:01", "194:02"):
            self.assertEqual(self.by_id[key]["project_gla"], 68300)
            self.assertIsNone(self.by_id[key].get("gla"))
        self.assertEqual(self.by_id["129:02"]["project_gla"], 143000)
        self.assertIsNone(self.by_id["129:02"].get("gla"))

    def test_reviewed_fields_have_sources(self):
        for row in self.rows:
            if row.get("reviewed_fields"):
                self.assertTrue(row.get("review_sources"), row.get("name"))


if __name__ == "__main__":
    unittest.main()
