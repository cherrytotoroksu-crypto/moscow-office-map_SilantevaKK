import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from audit_classifier_sync import audit
from classifier_identity_resolutions import apply_resolutions
from recompute_geo import compute_geo


class ClassifierSyncTests(unittest.TestCase):
    def test_corrected_identities_survive_export(self):
        rules = json.loads((ROOT / "data/classifier_identity_resolutions.json").read_text(encoding="utf-8"))
        for rule in rules:
            row = dict(name=rule["name"], name_orig=rule["name"], project_name=rule["name"],
                       canonical_project_id=rule["previous_project_id"], subid=rule["subid"])
            lots = {rule["name"]: [dict(canonical_project_id=rule["previous_project_id"], subid=rule["subid"])]}
            reviews = [dict(canonical_project_id=rule["previous_project_id"], project_name=rule["name"])]
            apply_resolutions([row], lots, reviews)
            self.assertEqual(row["canonical_project_id"], rule["project_id"])
            self.assertEqual(lots[rule["name"]][0]["canonical_project_id"], rule["project_id"])
            self.assertEqual(reviews[0]["canonical_project_id"], rule["project_id"])

    def test_published_links_and_areas_have_no_invalid_ids(self):
        counts = audit()["issue_counts"]
        for issue in ("duplicate_site_id", "invalid_building_id", "missing_target",
                      "stale_layer_link", "multiple_buildings_one_id", "invalid_area"):
            self.assertEqual(counts.get(issue, 0), 0, issue)

    def test_map_fields_follow_coordinates(self):
        rows = json.loads((ROOT / "data/site_unified_classifier.json").read_text(encoding="utf-8"))["records"]
        for row in rows:
            lat, lng = row.get("latitude"), row.get("longitude")
            if not row.get("geo_source") or lat is None or lng is None:
                continue
            geo = compute_geo(lat, lng)
            for key, field in (("bizFormed", "geo_bizFormed"), ("bizForming", "geo_bizForming")):
                self.assertEqual(row.get(field) or "", geo[key] or "", row.get("canonical_building_id"))


if __name__ == "__main__":
    unittest.main()
