import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_site_classifier import build


class TopSezarProjectAreaTests(unittest.TestCase):
    def test_project_areas_preserve_source_scope_and_class(self):
        result = build(apply_workbook=False)
        for pid, total, offices in [('204', 155000, 97500), ('268', 190600, 133350)]:
            with self.subTest(project=pid):
                rows = [r for r in result['records'] if str(r.get('canonical_project_id')) == pid]
                self.assertTrue(rows)
                self.assertTrue(all(r.get('project_total_area') == total for r in rows))
                self.assertTrue(all(r.get('project_office_area') == offices for r in rows))
                self.assertTrue(all(r.get('cls') == 'A' for r in rows))
        reviews = json.loads((ROOT / 'data/site_source_reviews.json').read_text(encoding='utf-8-sig'))
        self.assertNotIn('project_gla', reviews['project:204'])
        self.assertEqual(reviews['project:268']['project_gla'], 133350)
