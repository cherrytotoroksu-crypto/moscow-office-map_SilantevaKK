import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_project_identity_crosswalk import build


def load(name):
    return json.loads((ROOT / 'data' / (name + '.json')).read_text(encoding='utf-8'))


class ProjectIdentityCrosswalkTests(unittest.TestCase):
    def test_crosswalk_reproducible_and_bound_to_layer(self):
        layer = load('all_projects_layer')
        audited = load('unified_classifier_audited_2026-08-27')['records']
        q4 = load('buildings_202612')
        rows = load('project_identity_crosswalk')
        self.assertEqual(rows, build(layer, audited, q4))
        self.assertEqual(len(rows), len(layer))
        for i, row in enumerate(rows):
            self.assertEqual(row['layer_index'], i)
            self.assertEqual(row['layer_project_id'], layer[i]['canonical_project_id'])
            self.assertEqual(row['layer_building_id'], layer[i]['canonical_building_id'])
            if row['status'] == 'unresolved':
                self.assertIsNone(row['canonical_project_id'])
                self.assertIsNone(row['subid'])

    def test_q4_known_collisions_and_lot_references(self):
        buildings = load('buildings_202612')
        lots = load('lots_202612')
        for name, pid in [('БЦ Павелецкая от Гранель', '634'), ('Родина Переделкино', '567')]:
            row, = [r for r in buildings if r['name'] == name]
            self.assertEqual(row['canonical_project_id'], pid)
            self.assertTrue(all(r['canonical_project_id'] == pid and r['subid'] == row['subid'] for r in lots[name]))
        for name, pid in [('Каминский', '368'), ('STONE Савеловская 2', '289')]:
            row, = [r for r in buildings if r['name'] == name]
            self.assertEqual(row['canonical_project_id'], pid)
            self.assertFalse(row.get('identity_review'))
            self.assertTrue(row['identity_resolution']['source'])
            self.assertTrue(all(r['canonical_project_id'] == pid and r['subid'] == row['subid']
                                for r in lots[name]))

    def test_buildings_do_not_share_a_target(self):
        layer = load('all_projects_layer')
        targets = {}
        for link in load('project_identity_crosswalk'):
            row = layer[link['layer_index']]
            if row['entity_grain'] != 'building' or not link['subid']:
                continue
            key = link['canonical_project_id'], link['subid']
            self.assertNotIn(key, targets, (key, row['canonical_name']))
            targets[key] = row['canonical_name']

    def test_tower_codes_are_preserved(self):
        layer = load('all_projects_layer')
        links = load('project_identity_crosswalk')
        targets = {layer[x['layer_index']]['canonical_name']: (x['canonical_project_id'], x['subid'])
                   for x in links if layer[x['layer_index']]['entity_grain'] == 'building'}
        self.assertEqual(targets['iCITY (Time)'], ('129', '01'))
        self.assertEqual(targets['iCITY (Space)'], ('129', '02'))
        self.assertEqual(targets['Upside Tech Сколково (Alpha)'], ('254', '01'))
        self.assertEqual(targets['Upside Tech Сколково (Beta)'], ('254', '02'))


if __name__ == '__main__':
    unittest.main()
