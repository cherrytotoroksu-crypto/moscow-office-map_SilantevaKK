import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_site_classifier import build


class SiteSourceReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = build(apply_workbook=False)["records"]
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

    def test_lavin_project_and_second_phase_areas_are_distinct(self):
        first, second = self.by_id["141:01"], self.by_id["141:02"]
        self.assertEqual(second["gba"], 37827)
        self.assertEqual(second["office_area"], 16140)
        self.assertEqual(first["office_area"] + second["office_area"], 29869)
        self.assertEqual(second["project_total_area"], 69339)
        self.assertIsNone(first["gba"])

    def test_qoob_address_mapping_is_marked_provisional(self):
        for key in ("171:01", "171:02"):
            self.assertIn("требует проверки", self.by_id[key]["address"])
            self.assertIn("address", self.by_id[key]["reviewed_fields"])

    def test_report_duplicate_uses_one_project_and_reviewed_coordinates(self):
        row = self.by_id["288:01"]
        self.assertNotIn("110:01", self.by_id)
        self.assertIn("110", row["legacy_ids"])
        self.assertEqual((row["latitude"], row["longitude"]), (55.864363, 37.461145))
        self.assertEqual(row["project_total_area"], 51292)
        self.assertIsNone(row["gla"])
        self.assertNotIn("source_field_conflicts", row)
        self.assertTrue(row["previous_source_field_conflicts"])

    def test_unconfirmed_phase_duplicates_are_not_counted_as_projects(self):
        for old, candidate in (("387", "115"),):
            self.assertNotIn(old + ":01", self.by_id)
            pending = [r for r in self.rows if r.get("source_project_id") == old]
            self.assertTrue(pending)
            self.assertEqual(pending[0]["candidate_project_id"], candidate)
            self.assertIsNone(pending[0]["canonical_project_id"])
        self.assertEqual(self.by_id["115:01"]["project_office_area"], 76989.08)
        self.assertIsNone(self.by_id["115:01"]["gba"])

    def test_reviewed_fields_have_sources(self):
        for row in self.rows:
            if row.get("reviewed_fields"):
                self.assertTrue(row.get("review_sources"), row.get("name"))


if __name__ == "__main__":
    unittest.main()
