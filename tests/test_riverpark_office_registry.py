import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import riverpark
from sites.riverpark_office_registry import SOURCES, is_office_lot, office_numbers


class RiverParkOfficeRegistryTests(unittest.TestCase):
    def test_declaration_counts_and_keys(self):
        for building, (_, digest, count) in SOURCES.items():
            from sites.riverpark_office_registry import OFFICE_NUMBERS
            groups = OFFICE_NUMBERS[building]
            total = sum(len(office_numbers(building, *map(int, key.split(':')))) for key in groups)
            self.assertEqual(total, count)
            self.assertEqual(len(digest), 64)

    def test_number_section_floor_and_article_must_agree(self):
        lot = dict(building='7', section='1', floor='3', num='19', lotcode='7.1.3.19')
        self.assertTrue(is_office_lot(lot))
        self.assertFalse(is_office_lot(dict(lot, lotcode='7.1.3.999')))
        self.assertFalse(is_office_lot(dict(lot, num='999', lotcode='7.1.3.999')))
        self.assertFalse(is_office_lot(dict(lot, section=None)))

    def test_unverified_apartment_marks_export_incomplete(self):
        lot = dict(project='Riverpark', building='7', section='1', floor='3', num='999',
                   lotcode='7.1.3.999', articlesubtype='апартаменты', reserved='N')
        target = dict(project_id=279, sub_id='02', project='River Park', corpus='Корпус 7',
                      url='https://river-park.ru/', river_building=7)
        with patch.object(riverpark, '_cache', {'d': {'data': [lot], 'count': 1}}):
            result = riverpark.run(target)
        self.assertTrue(result.error)
        self.assertFalse(result.lots)
