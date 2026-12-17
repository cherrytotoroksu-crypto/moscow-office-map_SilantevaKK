import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import granelle


class GranelleTests(unittest.TestCase):
    @patch.object(granelle, 'get')
    def test_pagination_requires_complete_unique_ids(self, get):
        get.side_effect = [
            Mock(json=lambda: dict(count=2, next='next', results=[dict(id=1)])),
            Mock(json=lambda: dict(count=2, next=None, results=[dict(id=2)])),
        ]
        self.assertEqual(len(granelle.fetch_catalog()), 2)
        self.assertEqual(get.call_args.kwargs['params']['offset'], 1)

    @patch.object(granelle, 'get')
    def test_duplicate_is_rejected(self, get):
        get.side_effect = [
            Mock(json=lambda: dict(count=2, next='next', results=[dict(id=1)])),
            Mock(json=lambda: dict(count=2, next=None, results=[dict(id=1)])),
        ]
        with self.assertRaises(ValueError):
            granelle.fetch_catalog()

    @patch.object(granelle, 'fetch_catalog')
    def test_project_and_finish(self, fetch):
        fetch.return_value = [
            dict(id=1, project='A', project_slug='a', status=1, type='nonresidential_premise',
                 area='20.5', floor=3, current_price='2050000', price_per_meter=100000,
                 finish_type='shellcore'),
            dict(id=2, project='B', status=1),
        ]
        result = granelle.run(dict(project_id=1, sub_id='01', project='A', corpus='A',
                                  url='https://granelle.ru/offices/', granelle_name='A'))
        self.assertIsNone(result.error)
        self.assertEqual(len(result.lots), 1)
        self.assertEqual(result.lots[0]['finish'], 'Без отделки')
        self.assertEqual(result.lots[0]['area'], 20.5)
