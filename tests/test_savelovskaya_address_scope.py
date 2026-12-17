import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_site_classifier import build


class SavelovskayaAddressScopeTests(unittest.TestCase):
    def test_project_address_does_not_assign_unverified_tower_coordinates(self):
        rows = [r for r in build()["records"] if str(r.get("canonical_project_id")) == "289"]
        self.assertEqual({r["subid"] for r in rows}, {"01", "02"})
        for row in rows:
            self.assertIn("Сущёвский Вал", row["address"])
            for field in ("latitude", "longitude", "geo_ao", "geo_raion", "geo_zone",
                          "geo_submarket", "geo_bizFormed", "geo_bizForming"):
                self.assertIsNone(row.get(field), field)
