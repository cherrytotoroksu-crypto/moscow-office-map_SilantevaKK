"""Public classifier and codifier must share a project/building identity."""
import json
from collections import defaultdict
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class UnifiedSiteIdentityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = json.loads((ROOT / 'data/site_unified_classifier.json').read_text(encoding='utf-8-sig'))['records']
        cls.classifier = (ROOT / 'classifier.html').read_text(encoding='utf-8')
        cls.codifier = (ROOT / 'codifier.html').read_text(encoding='utf-8')

    def test_project_name_has_one_id(self):
        owners = defaultdict(set)
        for row in self.registry:
            if row.get('project_name') and row.get('canonical_project_id'):
                owners[row['canonical_project_id']].add(row['project_name'])
        conflicts = {pid: names for pid, names in owners.items() if len(names) > 1}
        self.assertEqual(conflicts, {}, 'One project ID must have one display name')

    def test_distinct_buildings_have_distinct_subids(self):
        owners = defaultdict(set)
        for row in self.registry:
            building = row.get('canonical_building_id')
            if building:
                owners[(row['canonical_project_id'], str(row.get('subid')))].add(building)
        conflicts = {key: ids for key, ids in owners.items() if len(ids) > 1}
        self.assertEqual(conflicts, {}, 'Different buildings in one project need distinct SubIDs')

    def test_classifier_uses_shared_identity_data(self):
        self.assertIn('data/site_unified_classifier.json', self.classifier)

    def test_codifier_uses_shared_identity_data(self):
        self.assertIn('data/site_unified_classifier.json', self.codifier)


if __name__ == '__main__':
    unittest.main()
