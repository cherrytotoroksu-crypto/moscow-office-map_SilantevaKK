import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import a101


def response(data):
    return SimpleNamespace(json=lambda: data)


class A101PartialTests(unittest.TestCase):
    def test_later_timeout_retains_rows_without_confirming_empty(self):
        row = dict(id=1, article='A1', building='1', commercial_type_name='Офис', status=1,
                   area=80, actual_price=50000000, finishing='White box', terrace_area=12)
        with patch.object(a101, '_cache', {}), patch.object(a101, 'get', side_effect=[
            response({'count': 2, 'results': [row]}), RuntimeError('ReadTimeout')
        ]):
            result = a101.run(dict(project_id=1, sub_id='01', project='P', corpus='C', url='https://a101.ru/',
                                   a101_project='test', a101_building='1', a101_types=['Офис']))
            other = a101.run(dict(project_id=1, sub_id='02', project='P', corpus='D', url='https://a101.ru/',
                                  a101_project='test', a101_building='2', a101_types=['Офис']))
        self.assertEqual(result.lots[0]['finish'], 'Предчистовая')
        self.assertEqual(result.lots[0]['terrace'], 12)
        self.assertTrue(any('выгрузка неполная' in note for note in result.notes))
        self.assertFalse(other.complete_empty)

    def test_first_page_timeout_is_error(self):
        with patch.object(a101, '_cache', {}), patch.object(a101, 'get', side_effect=RuntimeError('ReadTimeout')):
            with self.assertRaises(RuntimeError):
                a101._load('test')


if __name__ == '__main__':
    unittest.main()
