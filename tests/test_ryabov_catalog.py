import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import ryabov


class RyabovCatalogTests(unittest.TestCase):
    def test_parse(self):
        rows = ryabov.parse_catalog([
            dict(name='БР-10-1', floor='10', area='1491.7', price='835352000'),
            dict(name='БР-6-4-4', floor='6', area='43.9', price='26340000'),
        ])
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['lot_id'], 'БР-10-1')
        self.assertEqual(rows[0]['area'], 1491.7)
        self.assertEqual(rows[1]['floor'], 6)

    def test_invalid_and_duplicate(self):
        row = dict(name='БР-2-1', floor='2', area='1046.6', price='523300000')
        for data in ([], {}, [row, row], [dict(row, floor='3')],
                     [dict(row, price=None)], [dict(row, area='0')]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                ryabov.parse_catalog(data)

    @patch.object(ryabov, 'get')
    def test_run(self, get):
        get.return_value = Mock()
        get.return_value.json.return_value = [
            dict(name='БР-2-1', floor='2', area='1046.6', price='523300000')]
        result = ryabov.run(dict(project_id=220, sub_id='01', project='Башня Рябов',
                                 corpus='Корпус 1', url=ryabov.CATALOG))
        self.assertIsNone(result.error)
        self.assertEqual(len(result.lots), 1)
        self.assertGreater(result.lots[0]['price_m2'], 0)
        get.assert_called_once_with(ryabov.API, headers={'Referer': ryabov.CATALOG})


if __name__ == '__main__':
    unittest.main()
