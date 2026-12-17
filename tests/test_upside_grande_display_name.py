import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_site_classifier import build, apply_reviewed_display_names


class UpsideGrandeDisplayNameTests(unittest.TestCase):
    def test_existing_project_is_renamed_without_linking_fly_tower(self):
        rows = build()['records']
        matches = [r for r in rows if str(r.get('canonical_project_id')) == '154']
        self.assertEqual(len(matches), 1)
        row = matches[0]
        self.assertEqual((row['subid'], row['canonical_building_id']), ('01', '154:01'))
        self.assertEqual((row['name'], row['project_name']), ('Upside Гранде', 'Upside Гранде'))
        self.assertIn('Upside на Ленинградском', row['name_aliases'])
        self.assertTrue(any(str(r.get('canonical_project_id')) == '561' and r.get('name') == 'Fly Tower'
                            for r in rows))

    def test_changed_target_refuses_rename(self):
        rules = json.loads((ROOT / 'data/classifier_layer_identity_overrides.json').read_text(encoding='utf-8'))
        rule = next(r for r in rules if r.get('project_id') == '154' and r.get('display_name'))
        with self.assertRaisesRegex(ValueError, 'Reviewed display name target changed'):
            apply_reviewed_display_names([dict(canonical_project_id='154', subid='01', name='Другой объект')], [rule])
