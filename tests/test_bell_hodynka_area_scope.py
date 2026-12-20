import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_site_classifier import build


class BellHodynkaAreaScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build(apply_workbook=False)

    def rows(self, project_id):
        return {r["subid"]: r for r in self.data["records"] if r.get("canonical_project_id") == project_id}

    def test_bell_single_tower(self):
        rows = self.rows("117")
        self.assertEqual(set(rows), {"01"})
        bell = rows["01"]
        self.assertEqual(bell["project_total_area"], 84790)
        self.assertEqual(bell["project_office_area"], 59994)
        self.assertEqual(bell["office_area"], 59994)
        self.assertIsNone(bell.get("gla"))
        self.assertIsNone(bell.get("project_gla"))

    def test_hodynka_project_and_tower_scopes(self):
        rows = self.rows("197")
        self.assertEqual(set(rows), {"01", "02", "03"})
        for row in rows.values():
            self.assertEqual(row["project_total_area"], 124805.38)
            self.assertEqual(row["project_aboveground_area"], 87000)
            self.assertEqual(row["project_office_area"], 56200)
            self.assertIsNone(row.get("gla"))
            self.assertIsNone(row.get("project_gla"))
        self.assertEqual(rows["01"]["gba"], 37000)
        self.assertEqual(rows["01"]["office_area"], 27000)
        for subid in ("02", "03"):
            self.assertIsNone(rows[subid].get("gba"))
            self.assertIsNone(rows[subid].get("office_area"))
        summary = self.data["project_area_summaries"]["197"]
        self.assertEqual(summary["gba"]["reported_values"], [124805.38])
        self.assertEqual(summary["office_area"]["reported_values"], [56200])
        self.assertEqual(summary["gba"]["known_count"], 1)
        self.assertEqual(summary["office_area"]["known_count"], 1)
        self.assertEqual(summary["gla"]["known_count"], 0)


if __name__ == "__main__":
    unittest.main()
