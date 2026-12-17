import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from scripts.audit_project_areas import reconcile
from scripts.build_site_classifier import build


class RiverParkSourceConflictTests(unittest.TestCase):
    def test_unverified_values_remain_empty_and_history_is_preserved(self):
        records = [r for r in build()['records'] if r.get('canonical_project_id') == '279']
        by_sub = {r['subid']: r for r in records}
        for sub, field, values in [('02', 'gla', [7207.0, 7206.0]),
                                   ('03', 'cls', ['A', 'B'])]:
            with self.subTest(sub=sub):
                row = by_sub[sub]
                self.assertIsNone(row[field])
                self.assertEqual(row['previous_source_field_conflicts'][field], values)
                self.assertNotIn(field, row.get('source_field_conflicts') or {})
                self.assertTrue(row['needs_review'])
        project = next(p for p in reconcile(records)['projects'] if p['project_id'] == '279')
        self.assertNotIn('gla:building_conflict', project['issues'])
        self.assertIn('gla:incomplete', project['issues'])
        self.assertIsNone(project['fields']['gla']['building_values']['02'])
