import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import riverpark
from sites.riverpark import _finish_fields


class RiverParkFinishTests(unittest.TestCase):
    def test_only_confirmed_project_building_and_available_apartments(self):
        lot = dict(project='Riverpark', building='7', articlesubtype='апартаменты', reserved='N',
                   section='1', floor='3', num='19', lotcode='7.1.3.19', sq='40.4',
                   real_price='16165116', real_meterprice='400126')
        data = [lot, dict(lot, project='Other'), dict(lot, building='12'),
                dict(lot, reserved='Y'), dict(lot, articlesubtype='квартира')]
        target = dict(project_id=279, sub_id='02', project='River Park Коломенское', corpus='Корпус 7',
                      url='https://river-park.ru/', river_building=7)
        with patch.object(riverpark, '_cache', {'d': {'data': data, 'count': len(data)}}):
            result = riverpark.run(target)
        self.assertIsNone(result.error)
        self.assertEqual([x['lot_id'] for x in result.lots], ['7.1.3.19'])

    def test_explicit_active_advantage(self):
        lot = {'finishing': 'Y', 'advantages': [
            {'code': 'finishing', 'name': 'Готовая отделка', 'active': 'Y', 'selected': False}]}
        fields = _finish_fields(lot, 'https://river-park.ru/lot/')
        self.assertEqual(fields['finish'], 'Готовая отделка')
        self.assertEqual(fields['finish_scope'], 'lot')
        self.assertEqual(fields['finish_source'], 'https://river-park.ru/lot/')

    def test_boolean_and_inactive_are_not_evidence(self):
        self.assertEqual(_finish_fields({'finishing': 'Y'}, 'url'), {})
        self.assertEqual(_finish_fields({'advantages': [
            {'code': 'finishing', 'name': 'Готовая отделка', 'active': 'N'},
            {'code': 'balcony', 'name': 'Балкон', 'active': 'Y'}]}, 'url'), {})

    def test_conflicting_names_are_not_inferred(self):
        self.assertEqual(_finish_fields({'advantages': [
            {'code': 'finishing', 'name': 'Готовая отделка', 'active': 'Y'},
            {'code': 'finishing', 'name': 'Без отделки', 'active': 'Y'}]}, 'url'), {})
