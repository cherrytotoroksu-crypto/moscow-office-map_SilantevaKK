import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import a101, upside_tech


class VerifiedEmptyTests(unittest.TestCase):
    def test_upside_requires_known_unavailable_status(self):
        target = dict(project_id=1, sub_id='01', project='P', corpus='A', url='https://example.test',
                      upside_tech_building='A')
        with patch.object(upside_tech, 'get'), patch.object(upside_tech, 'parse_catalog',
                return_value=({}, {('A', 'UNAVAILABLE'): 2})):
            self.assertTrue(upside_tech.run(target).complete_empty)
        with patch.object(upside_tech, 'get'), patch.object(upside_tech, 'parse_catalog',
                return_value=({}, {('A', 'UNKNOWN'): 2})):
            self.assertFalse(upside_tech.run(target).complete_empty)

    def test_a101_requires_complete_known_scoped_statuses(self):
        target = dict(project_id=1, sub_id='01', project='P', corpus='A', url='https://example.test',
                      a101_project='p', a101_building='A', a101_types=['office'])
        rows = [dict(building='A', commercial_type_name='office', status=2)]
        with patch.object(a101, '_load', return_value=dict(results=rows, count=1)):
            self.assertTrue(a101.run(target).complete_empty)
        with patch.object(a101, '_load', return_value=dict(results=rows, count=2)):
            self.assertFalse(a101.run(target).complete_empty)
