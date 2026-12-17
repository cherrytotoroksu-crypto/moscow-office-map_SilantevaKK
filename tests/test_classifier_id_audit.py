import sys
import json
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_classifier_ids import audit, key
from build_site_classifier import apply_reviewed_display_names


class ClassifierIdAuditTests(unittest.TestCase):
    def test_reviewed_display_name_preserves_original(self):
        rows = [dict(canonical_project_id="90", subid="01", name="Old")]
        rule = dict(project_id="90", display_subid="01", target_name="Old",
                    display_name="New", source="https://example.com/")
        apply_reviewed_display_names(rows, [rule])
        self.assertEqual(rows[0]["name"], "New")
        self.assertEqual(rows[0]["name_aliases"], ["Old"])
        with self.assertRaises(ValueError):
            apply_reviewed_display_names(rows, [rule])

    def test_split_alias_preserves_building(self):
        self.assertEqual(key("proj-add-split-20260917", "01"), key("861", 1))

    def test_verified_projects_do_not_link_to_coworking_or_residential_buildings(self):
        root = Path(__file__).resolve().parents[1]
        links = json.loads((root / "data/project_identity_crosswalk.json").read_text(encoding="utf-8"))
        for index, project in ((180, "proj-176"), (252, "proj-237")):
            self.assertEqual(links[index]["canonical_project_id"], project)
            self.assertIsNone(links[index]["subid"])

    def test_no_broken_links_or_q4_lot_assignments(self):
        report = audit()
        allowed = {"site_unresolved", "link_unresolved", "link_project_only"}
        self.assertFalse(set(report["issue_counts"]) - allowed, report["issues"])

    def test_unresolved_links_are_explicit(self):
        report = audit()
        self.assertEqual({i["index"] for i in report["issues"] if i["kind"] == "link_unresolved"},
                         {242})
        root = Path(__file__).resolve().parents[1]
        links = json.loads((root / "data/project_identity_crosswalk.json").read_text(encoding="utf-8"))
        self.assertEqual(links[417]["canonical_project_id"], "90")
        self.assertEqual(links[417]["evidence"], "documented_override")
        self.assertEqual({i["index"] for i in report["issues"] if i["kind"] == "link_project_only"}, {314})
        for issue in report["issues"]:
            if issue["kind"] in {"link_unresolved", "link_project_only"}:
                self.assertIn("index", issue)
            elif issue["kind"] == "site_unresolved":
                self.assertTrue(issue["name"])
