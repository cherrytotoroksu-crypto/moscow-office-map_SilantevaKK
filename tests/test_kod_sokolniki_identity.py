import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_site_classifier import build


class KodSokolnikiIdentityTests(unittest.TestCase):
    def test_announced_office_center_does_not_take_stone_id(self):
        rows = build()["records"]
        office = next(r for r in rows if str(r.get("canonical_project_id")) == "878")
        stone = next(r for r in rows if str(r.get("canonical_project_id")) == "289")
        self.assertEqual(office["status"], "Анонсированный")
        self.assertEqual(office["project_total_area"], 74500)
        self.assertIsNone(office.get("project_gla"))
        self.assertEqual(office["verified_project_aliases"][0]["source_id"], "OBJ-0306")
        self.assertIn("STONE", stone["project_name"])
        self.assertFalse(any(r.get("name") == "Митьково грузовой двор" for r in rows))
