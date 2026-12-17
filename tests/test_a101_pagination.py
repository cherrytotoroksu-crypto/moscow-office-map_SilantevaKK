import sys
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import a101


def response(data):
    result = Mock()
    result.json.return_value = data
    return result


class A101PaginationTests(unittest.TestCase):
    def setUp(self):
        a101._cache.clear()

    def test_fetches_all_pages_using_actual_offset(self):
        pages = [response({'count': 3, 'results': [{'id': 1}, {'id': 2}]}),
                 response({'count': 3, 'results': [{'id': 3}]})]
        with patch.object(a101, 'get', side_effect=pages) as get:
            self.assertEqual(len(a101._load('test')['results']), 3)
            self.assertIn('offset=2', get.call_args.args[0])

    def test_overlap_and_incomplete_pages_are_rejected(self):
        for second in ([{'id': 2}, {'id': 3}], []):
            pages = [response({'count': 3, 'results': [{'id': 1}, {'id': 2}]}),
                     response({'count': 3, 'results': second})]
            with patch.object(a101, 'get', side_effect=pages):
                with self.assertRaises(RuntimeError):
                    a101._load('test')
            self.assertNotIn('test', a101._cache)
