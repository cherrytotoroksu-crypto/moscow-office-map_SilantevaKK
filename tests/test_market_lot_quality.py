import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_market_quality import lot_findings


class LotQualityTests(unittest.TestCase):
    def test_duplicates_and_price_mismatch_are_separate(self):
        buildings = [dict(name="A", canonical_project_id="1", subid="1")]
        lots = {"A": [dict(lot_id="X", area=10, total=1000, price=100),
                      dict(lot_id="X", area=10, total=1000, price=200),
                      dict(lot_id="Y", area=None, total=None)]}
        result = {f["kind"]: f for f in lot_findings(buildings, lots, "Q4")}
        self.assertEqual(result["Q4:lot_duplicate_id"]["severity"], "error")
        self.assertEqual(result["Q4:lot_price_inconsistent"]["count"], 1)
        self.assertEqual(result["Q4:lot_area_missing"]["count"], 1)
        self.assertEqual(result["Q4:lot_total_missing"]["subid"], "01")

    def test_ambiguous_building_is_not_assigned_an_id(self):
        buildings = [dict(name="A", canonical_project_id=str(i), subid="01") for i in (1, 2)]
        result = lot_findings(buildings, {"A": [dict(area=None)]}, "Q4")
        self.assertTrue(result)
        self.assertTrue(all(f["project_id"] is None for f in result))


if __name__ == "__main__":
    unittest.main()
