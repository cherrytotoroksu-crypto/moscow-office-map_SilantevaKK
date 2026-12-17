import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import noon


def lot(identity='20725'):
    return dict(id=identity, num=identity, sq='72.6', floor='3', reserved='N',
                real_price='25741674', price_sqm='354568.5124', finishing='White box',
                type='Офис', object='684', project={'code': 'noon'})


def response(page, count, lots):
    return Mock(json=Mock(return_value={'page': page, 'count': count, 'data': lots}))


class NoonCatalogTests(unittest.TestCase):
    def test_complete_catalog_and_finishing(self):
        target = dict(project_id=159, sub_id='01', project='NOON', corpus='НУН', url=noon.CATALOG)
        with patch.object(noon, 'get', return_value=response(1, 1, [lot()])):
            result = noon.run(target)
        self.assertIsNone(result.error)
        self.assertEqual(len(result.lots), 1)
        self.assertEqual(result.lots[0]['finish'], 'Предчистовая')
        self.assertEqual(result.lots[0]['price_total'], 25741674)

    def test_rejects_wrong_project_and_incomplete_catalog(self):
        wrong = dict(lot(), object='123')
        with self.assertRaises(ValueError):
            noon.parse_page({'page': 1, 'count': 1, 'data': [wrong]}, 1)
        target = dict(project_id=159, sub_id='01', project='NOON', corpus='НУН', url=noon.CATALOG)
        with patch.object(noon, 'get', return_value=response(1, 2, [lot()])):
            self.assertIn('из 2', noon.run(target).error)


if __name__ == '__main__':
    unittest.main()
