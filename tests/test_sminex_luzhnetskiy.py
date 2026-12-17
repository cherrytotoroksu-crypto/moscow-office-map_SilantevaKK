import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import sminex_luzhnetskiy as luzh


class LuzhnetskiyTests(unittest.TestCase):
    def test_catalog_filters_retail_and_external_urls(self):
        office = 'https://www.sminex.com/podbor-nedvizhimosti/luzhnetskiy-ofis-o1-123'
        xml = f'<urlset><url><loc>{office}</loc></url>' \
              '<url><loc>https://www.sminex.com/podbor-nedvizhimosti/luzhnetskiy-reteyl-r1</loc></url>' \
              '<url><loc>https://evil.example/podbor-nedvizhimosti/luzhnetskiy-ofis-o2</loc></url></urlset>'
        self.assertEqual(luzh.catalog_urls(xml), [office])
        with self.assertRaises(ValueError):
            luzh.catalog_urls('<urlset/>')

    def test_combined_blocks_do_not_duplicate_singles(self):
        lots = [dict(lot_id='О1+О2'), dict(lot_id='О1'), dict(lot_id='О2'), dict(lot_id='О3+О4')]
        accepted, conflicts = luzh.nonoverlapping(lots)
        self.assertEqual([x['lot_id'] for x in accepted], ['О1', 'О2', 'О3+О4'])
        self.assertEqual(conflicts, ['О1+О2'])
