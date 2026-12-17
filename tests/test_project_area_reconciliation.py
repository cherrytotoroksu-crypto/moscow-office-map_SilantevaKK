import sys
import unittest
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_project_areas import build_project_area_summaries


class AreaReconciliationTests(unittest.TestCase):
    def test_project_total_is_not_summed(self):
        rows = [dict(canonical_project_id="1", subid="01", gba=10, project_total_area=30),
                dict(canonical_project_id="1", subid="02", gba=20, project_total_area=30)]
        result = build_project_area_summaries(rows)["1"]["gba"]
        self.assertEqual(result["sum_known"], 30)
        self.assertEqual(result["reported_values"], [30])
        self.assertEqual(result["status"], "consistent")

    def test_missing_and_conflicting_buildings(self):
        rows = [dict(canonical_project_id="1", subid="01", gba=10),
                dict(canonical_project_id="1", subid="01", gba=12),
                dict(canonical_project_id="1", subid="02", gba=None)]
        result = build_project_area_summaries(rows)["1"]["gba"]
        self.assertEqual(result["status"], "conflict")
        self.assertIsNone(result["difference"])
        self.assertEqual(result["known_count"], 0)

    def test_partial_sum_is_not_total(self):
        rows = [dict(canonical_project_id="1", subid="01", office_area=10, project_office_area=50),
                dict(canonical_project_id="1", subid="02", gla=25)]
        result = build_project_area_summaries(rows)["1"]["office_area"]
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["sum_known"], 10)
        self.assertIsNone(result["difference"])

    def test_project_aggregate_is_not_a_tower(self):
        rows = [dict(canonical_project_id="1", subid="01", name="Complex", project_name="Complex", gba=100),
                dict(canonical_project_id="1", subid="02", name="Complex Tower A",
                     project_name="Complex", tower_label="A", gba=40)]
        result = build_project_area_summaries(rows)["1"]["gba"]
        self.assertEqual(result["sum_known"], 40)
        self.assertEqual(result["status"], "scope_check_required")
        self.assertIsNone(result["difference"])

    def test_repeated_area_requires_scope_review(self):
        rows = [dict(canonical_project_id="1", subid=s, name="Tower " + s,
                     project_name="Complex", gba=42000) for s in ("01", "02")]
        result = build_project_area_summaries(rows)["1"]["gba"]
        self.assertEqual(result["status"], "scope_check_required")
        self.assertIsNone(result["sum_known"])

    def test_published_icity_preserves_different_scopes(self):
        root = Path(__file__).resolve().parents[1]
        data = json.loads((root / "data/site_unified_classifier.json").read_text(encoding="utf-8"))
        areas = data["project_area_summaries"]["129"]
        self.assertEqual(areas["gba"]["sum_known"], 46467 + 89416)
        self.assertEqual(areas["gba"]["reported_values"], [230000])
        self.assertEqual(areas["gba"]["status"], "scope_check_required")
        self.assertEqual(areas["office_area"]["reported_values"], [136000])

    def test_split_single_building_uses_exact_official_office_area(self):
        root = Path(__file__).resolve().parents[1]
        data = json.loads((root / "data/site_unified_classifier.json").read_text(encoding="utf-8"))
        rows = [r for r in data["records"] if r.get("project_name") == "Сплит"]
        self.assertTrue(rows)
        self.assertEqual({r.get("canonical_project_id") for r in rows}, {"861"})
        self.assertTrue(all(r.get("project_office_area") == 25495 for r in rows))
        self.assertTrue(all(r.get("office_area") == 25495 for r in rows))
        self.assertTrue(all(r.get("gba") == 49181 for r in rows))
