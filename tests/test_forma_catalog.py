import json
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import forma


def response(page=1, project=2144):
    catalog = {
        'pagination': {'currentPage': page, 'countPage': 2},
        'total': 2,
        'flats': [{'id': page, 'area': page, 'block': {'id': project}}],
    }
    data = {'props': {'pageProps': {'initialState': {'catalog': catalog}}}}
    result = Mock()
    result.status_code = 200
    result.headers = {}
    result.text = '<script id="__NEXT_DATA__" type="application/json">' + json.dumps(data) + '</script>'
    return result


class FormaCatalogTests(unittest.TestCase):
    def test_paginated_catalog(self):
        forma._cache.clear()
        with patch.object(forma.requests, 'get', side_effect=[response(1), response(1)]) as get:
            # The second response includes the boundary and the next lot.
            second = response(1)
            data = json.loads(second.text.split('>', 1)[1].split('</script>')[0])
            data['props']['pageProps']['initialState']['catalog']['flats'].append(
                {'id': 2, 'area': 2, 'block': {'id': 2144}})
            second.text = '<script id="__NEXT_DATA__">' + json.dumps(data) + '</script>'
            get.side_effect = [response(1), second]
            flats, total, notes = forma._load(2144)
        self.assertEqual([x['id'] for x in flats], [1, 2])
        self.assertEqual(total, 2)
        self.assertFalse(notes)
        self.assertEqual(get.call_args_list[1].kwargs['params']['area_min'], '1.0')
        forma._cache.clear()

    def test_rejects_wrong_page_and_project(self):
        for invalid in [response(1), response(2, 999)]:
            with self.subTest(invalid=invalid), patch.object(forma.requests, 'get', return_value=invalid), patch.object(forma.time, 'sleep'):
                with self.assertRaises(RuntimeError):
                    forma._catalog_page(2144, 2)

    def test_repeated_page_is_incomplete(self):
        forma._cache.clear()
        data = {'total': 2, 'countPage': 2, 'flats': [{'id': 1}]}
        with patch.object(forma, '_catalog_page', return_value=data):
            flats, total, notes = forma._load(2144)
        self.assertEqual((len(flats), total), (1, 2))
        self.assertTrue(notes)
        forma._cache.clear()


if __name__ == '__main__':
    unittest.main()
