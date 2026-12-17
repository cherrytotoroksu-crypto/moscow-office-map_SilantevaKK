import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import qoob


def offer(**changes):
    return dict(type='Офис', object='673', project={'code': 'qoob'},
                id='14691', num='43Н', sq='87', floor='7', building='Q',
                real_price='50025000', price_sqm='575000', finishing='White box',
                reserved='N') | changes


class QoobTests(unittest.TestCase):
    def test_public_offer(self):
        count, rows = qoob.parse_page(dict(data=[offer()], count=1, page=1), 1)
        self.assertEqual(count, 1)
        identity, row = rows[0]
        self.assertEqual(identity, '14691')
        self.assertEqual(row['lot_id'], identity)
        self.assertIn('43Н', row['lot_name'])
        self.assertIn('Q', row['lot_name'])
        self.assertEqual(row['price_total'], 50025000)
        self.assertEqual(row['finish'], 'Предчистовая')

    def test_wrong_project_rejected(self):
        with self.assertRaises(ValueError):
            qoob.parse_page(dict(data=[offer(object='684')], count=1, page=1), 1)

    def test_incomplete_response_not_published(self):
        response = SimpleNamespace(json=lambda: dict(data=[offer()], count=2, page=1))
        target = dict(project_id=171, sub_id='01', project='QOOB', corpus='', url=qoob.CATALOG, qoob_building='Q')
        with patch.object(qoob, 'get', return_value=response):
            result = qoob.run(target)
        self.assertTrue(result.error)
        self.assertFalse(result.lots)

    def test_buildings_are_filtered_after_full_catalog_validation(self):
        response = SimpleNamespace(json=lambda: dict(data=[offer(), offer(id='2', num='B1', building='B')], count=2, page=1))
        target = dict(project_id=171, sub_id='02', project='QOOB', corpus='Корпус B', url=qoob.CATALOG, qoob_building='B')
        with patch.object(qoob, 'get', return_value=response):
            result = qoob.run(target)
        self.assertIsNone(result.error)
        self.assertEqual([lot['lot_id'] for lot in result.lots], ['2'])
