import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.valtri import parse_catalog, parse_detail
from sites import valtri


def page(data):
    chunk = '0:{"data":' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '}'
    return '<script>self.__next_f.push(' + json.dumps([1, chunk], ensure_ascii=False) + ')</script>'


class ValtriTests(unittest.TestCase):
    def test_failed_detail_keeps_other_confirmed_offers(self):
        rows = [dict(id=i, number=str(i), floor=i, square=100, price=1000000,
                     priceM=10000, terrace=None) for i in (1, 2)]
        def fetch(url, **kwargs):
            if url == valtri.CATALOG:
                return SimpleNamespace(text=page(dict(list=rows)))
            if url.endswith('/2'):
                raise TimeoutError('read timeout')
            return SimpleNamespace(url=url, text=page(rows[0]))
        target = dict(project_id=1, sub_id='01', project='VÁLTRI', corpus='', url=valtri.CATALOG)
        with patch.object(valtri, 'get', side_effect=fetch):
            result = valtri.run(target)
        self.assertEqual([lot['lot_id'] for lot in result.lots], ['1'])
        self.assertIsNone(result.error)
        self.assertTrue(any('выгрузка неполная' in note for note in result.notes))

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
