import sys
import unittest
import json
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_market_quality as quality


def building(name="B", project="1", sub="01"):
    return dict(name=name, canonical_project_id=project, subid=sub, cls="A")


class MarketQualityTests(unittest.TestCase):
    def test_reviewed_coordinates_have_matching_districts(self):
        from recompute_geo import compute_geo
        data = Path(__file__).resolve().parents[1] / "data" / "site_unified_classifier.json"
        records = json.loads(data.read_text(encoding="utf-8"))["records"]
        row = next(r for r in records if r.get("canonical_building_id") == "877:01")
        geo = compute_geo(row["latitude"], row["longitude"])
        self.assertEqual(row.get("geo_bizFormed") or "", geo["bizFormed"] or "")
        self.assertEqual(row.get("geo_bizForming") or "", geo["bizForming"] or "")
        self.assertIsNone(row.get("cls"))

    def test_identity_normalizes_subid_and_alias(self):
        self.assertEqual(quality.identity(building(project="1", sub=1)), ("1", "01"))
        self.assertEqual(quality.identity(building(project="proj-add-split-20260917"))[0], "861")
        self.assertIsNone(quality.identity(building(sub=None)))
        self.assertIsNone(quality.identity(building(project=" ")))

    def test_weighted_price_excludes_unpriced_area(self):
        result, ids = quality.summarize([building()], {"B": [
            dict(area=10, total=1000, lot_id="1"),
            dict(area=30, total=6000, lot_id="2"),
            dict(area=60, total=None, lot_id="3"),
        ]})
        totals = result["totals"]
        self.assertEqual(totals["area"], 100)
        self.assertEqual(totals["priced_area"], 40)
        self.assertEqual(totals["weighted_price"], 175)
        self.assertEqual(len(ids), 3)

    def test_duplicate_ids_excluded_from_matching(self):
        _, ids = quality.summarize([building()], {"B": [
            dict(lot_id="1", area=2), dict(lot_id="1", area=3)]})
        self.assertEqual(ids, {})
        result, _ = quality.summarize([building()], {"B": [
            dict(lot_id="1"), dict(lot_id="1")]})
        self.assertEqual(result["totals"]["duplicate_id_rows"], 2)

    def test_snapshot_statuses_count_only_linked_rows(self):
        result, _ = quality.summarize([building()], {
            "B": [dict(status="Ранее в Q4"), dict(status="Снимок / прайс"), {}],
            "Unknown": [dict(status="В продаже")],
        })
        self.assertEqual(result["totals"]["status_counts"], {
            "Ранее в Q4": 1, "Снимок / прайс": 1, "Статус не указан": 1,
        })

    def test_ambiguous_names_and_wrong_identity_are_unlinked(self):
        result, _ = quality.summarize([building(), building(project="2")], {"B": [dict(area=1)]})
        self.assertEqual(result["totals"]["unlinked_lots"], 1)
        result, _ = quality.summarize([building()], {"B": [
            dict(canonical_project_id="2", subid="01", area=1)]})
        self.assertEqual(result["totals"]["lots"], 0)
        self.assertEqual(result["totals"]["unlinked_lots"], 1)

    def test_matching_requires_same_building_and_unique_ids(self):
        old = {"B": [dict(lot_id="1", price=100), dict(lot_id="2", price=90)]}
        new = {"B": [dict(lot_id="1", price=120), dict(lot_id="2", price=95),
                     dict(lot_id="2", price=95)]}
        result = quality.compare_quarters([building()], old, [building()], new)
        self.assertEqual(result["matching"]["exact_id_matches"], 1)
        self.assertEqual(result["matching"]["price_changed"], 1)
        result = quality.compare_quarters([building()], old, [building(sub="02")], new)
        self.assertEqual(result["matching"]["exact_id_matches"], 0)

    def test_lot_ids_match_history_case_normalization(self):
        old = {"B": [dict(lot_id=" К1-А ", price=100)]}
        new = {"B": [dict(lot_id="к1-а", price=120)]}
        result = quality.compare_quarters([building()], old, [building()], new)
        self.assertEqual(result["matching"]["exact_id_matches"], 1)
        duplicate = {"B": [dict(lot_id="К1-А"), dict(lot_id="к1-а")]}
        self.assertEqual(quality.summarize([building()], duplicate)[1], {})
        self.assertIn("Q4:lot_duplicate_id", [f["kind"] for f in quality.lot_findings([building()], duplicate, "Q4")])

    def test_missing_lot_ids_are_reported_for_q4(self):
        lots = {"B": [dict(lot_id=None, area=10, total=1000)]}
        self.assertIn("Q4:lot_id_missing", [f["kind"] for f in quality.lot_findings([building()], lots, "Q4")])
        self.assertNotIn("Q3:lot_id_missing", [f["kind"] for f in quality.lot_findings([building()], lots, "Q3")])

    def test_missing_ids_do_not_imply_price_changes(self):
        lots = {"B": [dict(area=10, price=100)]}
        result = quality.compare_quarters([building()], lots, [building()], lots)
        self.assertEqual(result["matching"]["priced_matches"], 0)
        self.assertIsNone(result["Q3"]["totals"]["weighted_price"])

    def test_history_no_runs_and_available(self):
        self.assertEqual(quality.history_health({"last_run": None})["state"], "no_runs")
        result = quality.history_health({"last_run": {"key": "42", "counts": {"ok": 2}}})
        self.assertEqual(result["last_run"], "42")
        self.assertEqual(result["counts"], {"ok": 2})

    @patch.object(quality, "compute_geo", return_value={"bizFormed": "A", "bizForming": ""})
    def test_geo_checks_only_recorded_districts(self, compute):
        rows = [dict(building(), latitude=55.75, longitude=37.6, geo_bizFormed="B"),
                dict(building("C"), latitude=None, longitude=None),
                dict(building("D"), latitude=100, longitude=37.6)]
        findings = quality.geo_findings(rows)
        self.assertEqual([f["kind"] for f in findings],
                         ["geo_bizFormed_mismatch", "coordinates_missing", "coordinates_outside_check"])
        compute.assert_called_once_with(55.75, 37.6)


if __name__ == "__main__":
    unittest.main()
