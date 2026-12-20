import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_site_classifier import build


class RamenkiAreaScopeTests(unittest.TestCase):
    def test_single_building_project_and_office_area(self):
        data = build(apply_workbook=False)
        rows = [r for r in data["records"] if str(r.get("canonical_project_id")) == "252"]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["subid"], "01")
        self.assertEqual(row["project_total_area"], 81800)
        self.assertEqual(row["gba"], 81800)
        self.assertEqual(row["project_office_area"], 48900)
        self.assertEqual(row["office_area"], 48900)
        self.assertIsNone(row.get("gla"))
        self.assertIsNone(row.get("project_gla"))
        summary = data["project_area_summaries"]["252"]
        for field, value in (("gba", 81800), ("office_area", 48900)):
            self.assertEqual(summary[field]["reported_values"], [value])
            self.assertEqual(summary[field]["known_count"], 1)
            self.assertEqual(summary[field]["status"], "consistent")
        self.assertEqual(summary["gla"]["known_count"], 0)
        self.assertEqual(summary["gla"]["status"], "incomplete")


if __name__ == "__main__":
    unittest.main()
