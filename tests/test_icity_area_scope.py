import json
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data'


class IcityAreaScopeTests(unittest.TestCase):
    def test_tower_and_complex_areas_have_distinct_scopes(self):
        reviews = json.loads((DATA / 'site_source_reviews.json').read_text(encoding='utf-8-sig'))
        time, space, project = (reviews[k] for k in ('129:01', '129:02', 'project:129'))
        self.assertEqual((time['gba'], space['gba']), (46467, 89416))
        self.assertEqual(time['gba'] + space['gba'], 135883)
        self.assertEqual(project['project_total_area'], 230000)
        self.assertEqual(project['project_office_area'], 136000)
        self.assertIsNone(time['gla'])
        self.assertIsNone(space['gla'])
