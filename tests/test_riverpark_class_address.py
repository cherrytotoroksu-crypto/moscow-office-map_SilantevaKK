import json
import unittest
from pathlib import Path

REVIEWS = Path(__file__).resolve().parents[1] / 'data' / 'site_source_reviews.json'
LAYER = REVIEWS.with_name('site_unified_classifier.json')


class RiverParkAddressReviewTests(unittest.TestCase):
    def test_buildings_7_and_14_use_commissioned_addresses(self):
        reviews = json.loads(REVIEWS.read_text(encoding='utf-8-sig'))
        records = json.loads(LAYER.read_text(encoding='utf-8-sig'))['records']
        for key, house, permit in [('279:02', '7', 'MFTS_RV.PDF'),
                                   ('279:04', '5', 'RV-ODTS-7_7-')]:
            with self.subTest(building=key):
                review = reviews[key]
                row = next(r for r in records if r.get('canonical_building_id') == key)
                for item in (review, row):
                    self.assertIn('Корабельная, д. ' + house, item['address'])
                    self.assertIsNone(item['cls'])
                self.assertTrue(any(permit in url for url in review['review_sources']))

    def test_building_12_uses_commissioned_address_without_unverified_class(self):
        review = json.loads(REVIEWS.read_text(encoding='utf-8-sig'))['279:03']
        self.assertIn('Корабельная, д. 2', review['address'])
        self.assertIsNone(review['cls'])
        self.assertTrue(any('RV-7_3-' in url for url in review['review_sources']))
        self.assertIn('address', review['resolved_source_fields'])

    def test_previous_address_conflict_is_preserved_in_layer(self):
        records = json.loads(LAYER.read_text(encoding='utf-8-sig'))['records']
        row = next(r for r in records if r.get('canonical_building_id') == '279:03')
        self.assertIn('Корабельная, д. 2', row['address'])
        old = row['previous_source_field_conflicts']['address']
        self.assertTrue(any('Речников' in v for v in old))
        self.assertTrue(any('3А' in v for v in old))
        self.assertNotIn('address', row.get('source_field_conflicts') or {})
        self.assertIsNone(row['cls'])
