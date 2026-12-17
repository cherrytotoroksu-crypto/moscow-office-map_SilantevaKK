import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.valtri import parse_catalog, parse_detail


def page(data):
    chunk = '0:{"data":' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '}'
    return '<script>self.__next_f.push(' + json.dumps([1, chunk], ensure_ascii=False) + ')</script>'


class ValtriTests(unittest.TestCase):
    def test_multi_floor_block_is_counted_once(self):
        row = dict(id=6, number='17', floor=17, square=9009.3, terrace=177.5,
                   price=7184916750, priceM=797500)
        rows = [row, dict(row, floor=18)]
        self.assertEqual(len(parse_catalog(page(dict(list=rows)))), 1)
        detail = dict(row, floor='17-24')
        self.assertEqual(parse_detail(page(detail), row)['floor'], '17-24')

    def test_conflicting_duplicates_are_rejected(self):
        row = dict(id=2, number='8', floor=8, square=1209.3, terrace=None,
                   price=855960679, priceM=707815)
        with self.assertRaises(ValueError):
            parse_catalog(page(dict(list=[row, dict(row, price=1)])))
        with self.assertRaises(ValueError):
            parse_detail(page(dict(row, price=1)), row)

    def test_missing_catalog_is_not_empty_success(self):
        with self.assertRaises(ValueError):
            parse_catalog('<html></html>')
