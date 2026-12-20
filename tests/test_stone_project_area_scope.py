import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_site_classifier import build


class StoneProjectAreaScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = build(apply_workbook=False)

    def test_project_office_areas_are_not_tower_totals(self):
        for project_id, office_area, tower_count in [('180', 59100, 3), ('188', 33500, 2), ('868', 51900, 2)]:
            with self.subTest(project_id=project_id):
                records = [r for r in self.data['records']
                           if str(r.get('canonical_project_id')) == project_id]
                self.assertEqual(len(records), tower_count)
                self.assertTrue(all(r.get('project_office_area') == office_area for r in records))
                summary = self.data['project_area_summaries'][project_id]['office_area']
                self.assertEqual(summary['reported_values'], [office_area])
                self.assertNotEqual(summary['sum_known'], office_area * tower_count)
                self.assertEqual(summary['status'], 'incomplete')

    def test_office_area_does_not_imply_gla(self):
        for project_id in ('180', '188', '868'):
            with self.subTest(project_id=project_id):
                summary = self.data['project_area_summaries'][project_id]['gla']
                self.assertEqual(summary['reported_values'], [])
                self.assertIsNone(summary['sum_known'])


if __name__ == '__main__':
    unittest.main()
