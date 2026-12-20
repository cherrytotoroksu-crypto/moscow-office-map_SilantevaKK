import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_site_classifier import build


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


class ExpertWorkbookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = load("expert_workbook_snapshot.json")
        cls.source = {r["row"]: r for r in cls.snapshot["records"]}
        cls.links = load("expert_workbook_links.json")
        cls.records = load("site_unified_classifier.json")["records"]

    def test_all_rows_accounted_for(self):
        linked = {x["row"] for x in self.links}
        unresolved = {x["row"] for x in load("expert_workbook_unresolved.json")}
        self.assertFalse(linked & unresolved)
        self.assertEqual(linked | unresolved, set(self.source))
        self.assertEqual(len(linked), len(self.links))
        self.assertEqual(len({(x["project_id"], x["subid"]) for x in self.links}), len(self.links))

    def test_published_values_and_scopes(self):
        for link in self.links:
            with self.subTest(row=link["row"]):
                item = self.source[link["row"]]
                rows = [r for r in self.records if r.get("canonical_project_id") == link["project_id"]
                        and (not link["subid"] or r.get("subid") == link["subid"])]
                self.assertTrue(rows)
                for row in rows:
                    self.assertEqual(row["expert_workbook"]["row"], link["row"])
                    for src, project, building in (("total_area", "project_total_area", "gba"),
                                                   ("gla", "project_gla", "gla")):
                        if isinstance(item.get(src), (int, float)) and item[src] > 0:
                            self.assertEqual(row.get(building if link["subid"] else project), item[src])
                    if link["project_id"] == "200" and link["row"] == 95:
                        self.assertEqual(row.get("cls"), "Prime")
                        self.assertIn("согласован", row["class_review_status"])
                    elif item.get("class") == "Prime":
                        self.assertNotEqual(row.get("cls"), "Prime")
                        self.assertIn("Prime", row["class_review_status"])

    def test_build_reproduces_published_records(self):
        self.assertEqual(build()["records"], self.records)


if __name__ == "__main__":
    unittest.main()
