import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_site_classifier import scoped_area_summaries


class ProjectGlaApproximateTests(unittest.TestCase):
    def test_preliminary_source_and_exact_project_stay_distinct(self):
        reviews = json.loads((ROOT / "data/site_source_reviews.json").read_text(encoding="utf-8"))
        self.assertEqual(reviews["154:01"]["project_gla"], 40500)
        self.assertIs(reviews["154:01"]["project_gla_approximate"], True)
        rows = [
            {"canonical_project_id": "154", "subid": "01", "project_gla": 40500,
             "project_gla_approximate": True},
            {"canonical_project_id": "154", "subid": "02", "project_gla": 40500},
            {"canonical_project_id": "155", "subid": "01", "project_gla": 12000},
        ]
        summaries = scoped_area_summaries(rows)
        self.assertIs(summaries["154"]["gla"]["approximate"], True)
        self.assertNotIn("approximate", summaries["155"]["gla"])
        self.assertEqual(summaries["154"]["gla"]["reported_values"], [40500])

    def test_conflicting_project_values_do_not_get_an_approximation(self):
        rows = [
            {"canonical_project_id": "1", "subid": "01", "project_gla": 100,
             "project_gla_approximate": True},
            {"canonical_project_id": "1", "subid": "02", "project_gla": 200},
        ]
        metric = scoped_area_summaries(rows)["1"]["gla"]
        self.assertEqual(metric["status"], "conflict")
        self.assertNotIn("approximate", metric)

    @unittest.skipUnless(shutil.which("node"), "Node.js is required for the map grouping test")
    def test_map_grouping_preserves_approximation_only_for_unique_value(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        start = html.index("function groupClassifierProjects(")
        end = html.index("// Only add exact classifier pairs", start)
        code = """
          const assert = require('node:assert/strict');
          const validFutureCoords = () => false;
        """ + html[start:end] + """
          const group = rows => groupClassifierProjects(rows)[0];
          const a = {id: '154', subid: '01', project_gla: 40500, project_gla_approximate: true};
          const b = {id: '154', subid: '02', project_gla: 40500};
          assert.equal(group([b, a]).project_gla_approximate, true);
          assert.equal(group([{...a, project_gla_approximate: false}, b]).project_gla_approximate, false);
          assert.equal(group([a, {...b, project_gla: 41000}]).project_gla, null);
          assert.equal(group([a, {...b, project_gla: 41000}]).project_gla_approximate, false);
        """
        subprocess.run(["node", "-e", code], check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
