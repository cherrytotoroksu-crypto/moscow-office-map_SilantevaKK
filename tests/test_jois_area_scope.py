import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_site_classifier import build


class JoisAreaScopeTests(unittest.TestCase):
    def test_source_scopes(self):
        reviews = json.loads((ROOT / 'data/site_source_reviews.json').read_text(encoding='utf-8-sig'))
        self.assertEqual(reviews['project:134']['project_office_area'], 82100)
        self.assertEqual(reviews['134:01']['office_area'], 25000)
        self.assertIsNone(reviews['134:01']['gla'])
        self.assertIsNone(reviews['134:02']['gla'])
        self.assertIsNone(reviews['134:02'].get('office_area'))

    def test_build_keeps_unknown_building_areas_null(self):
        result = build()
        rows = {r['subid']: r for r in result['records'] if str(r.get('canonical_project_id')) == '134'}
        self.assertEqual(rows['01']['office_area'], 25000)
        self.assertIsNone(rows['01'].get('gla'))
        self.assertIsNone(rows['02'].get('gla'))
        self.assertIsNone(rows['02'].get('office_area'))
        self.assertEqual(rows['01']['project_office_area'], 82100)
        self.assertEqual(rows['02']['project_office_area'], 82100)
        self.assertEqual(result['project_area_summaries']['134']['office_area']['status'], 'incomplete')
