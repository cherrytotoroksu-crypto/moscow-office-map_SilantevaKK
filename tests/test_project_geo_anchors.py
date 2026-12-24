import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from build_site_classifier import apply_project_geo_anchors, refresh_territories


class ProjectGeoAnchorsTest(unittest.TestCase):
    def test_final_territories_replace_stale_values(self):
        rows = [{"latitude": 55.747333, "longitude": 37.4840017,
                 "geo_zone": "СК-ТТК", "geo_bizFormed": "Старое значение"},
                {"latitude": None, "longitude": None, "geo_zone": "ТТК-МКАД"}]
        refresh_territories(rows, {"zone": "geo_zone", "bizFormed": "geo_bizFormed"})
        self.assertEqual(rows[0]["geo_zone"], "ТТК-МКАД")
        self.assertIsNone(rows[0]["geo_bizFormed"])
        self.assertIsNone(rows[1]["geo_zone"])

    def test_scoped_and_idempotent(self):
        fields = {"zone": "geo_zone", "submarket": "geo_submarket"}
        rows = [
            {"canonical_project_id": "117", "subid": "01",
             "latitude": 55.69527, "longitude": 37.58495},
            {"canonical_project_id": "117", "subid": "02",
             "latitude": 55.69527, "longitude": 37.58495},
            {"canonical_project_id": "117", "subid": "01",
             "latitude": 55.78, "longitude": 37.58},
        ]
        apply_project_geo_anchors(rows, fields)
        self.assertEqual((rows[0]["latitude"], rows[0]["longitude"]), (55.780818, 37.584241))
        self.assertTrue(rows[0]["geo_anchor_source"])
        self.assertEqual(rows[1]["latitude"], 55.69527)
        self.assertEqual(rows[2]["latitude"], 55.78)
        before = [dict(r) for r in rows]
        apply_project_geo_anchors(rows, fields)
        self.assertEqual(rows, before)


if __name__ == "__main__":
    unittest.main()
