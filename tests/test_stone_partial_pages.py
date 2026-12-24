import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import stone
from core import Result
import engine


def response(ids, total):
    return SimpleNamespace(json=lambda: {'data': [{'id': i} for i in ids], 'meta': {'total': total}})


class StonePartialPagesTests(unittest.TestCase):
    def test_intermittent_failures_do_not_stop_later_pages(self):
        responses = [response(range(12), 84), RuntimeError('ReadTimeout'),
                     response(range(24, 36), 84), RuntimeError('ReadTimeout'),
                     response(range(48, 60), 84), RuntimeError('ReadTimeout'),
                     response(range(72, 84), 84), response(range(12, 24), 84),
                     response(range(36, 48), 84), response(range(60, 72), 84)]
        with patch.object(stone, '_cache', {}), patch.object(stone, 'get', side_effect=responses):
            lots, total = stone._load_uncached('test', '1')
        self.assertEqual(len(lots), total)

    def test_later_timeout_keeps_verified_pages(self):
        with patch.object(stone, '_cache', {}), patch.object(stone, 'get', side_effect=[
            response(range(12), 25), RuntimeError('ReadTimeout'), response([24], 25), RuntimeError('ReadTimeout')
        ]):
            lots, total = stone._load_uncached('test', '1')
        self.assertEqual(total, 25)
        self.assertEqual([x['id'] for x in lots], list(range(12)) + [24])

    def test_recovers_only_missing_page_before_caching(self):
        with patch.object(stone, '_cache', {}), patch.object(stone, 'get', side_effect=[
            response(range(12), 25), RuntimeError('ReadTimeout'), response([24], 25), response(range(12, 24), 25)
        ]) as fetch:
            lots, total = stone._load_uncached('test', '1')
        self.assertEqual(total, len(lots))
        self.assertIn('from=12', fetch.call_args.args[0])

    def test_snapshot_budget_keeps_partial_catalogue(self):
        with patch.dict(stone.os.environ, {'OFFICE_SNAPSHOT_RETRY': '1'}), \
             patch.object(stone, '_cache', {}), \
             patch.object(stone.time, 'monotonic', side_effect=[0, 76, 76]), \
             patch.object(stone, 'get', return_value=response(range(12), 25)) as fetch:
            lots, total = stone._load_uncached('test', '1')
        self.assertEqual((len(lots), total), (12, 25))
        fetch.assert_called_once()

    def test_first_page_failure_does_not_confirm_empty(self):
        with patch.object(stone, '_cache', {}), patch.object(stone, 'get', side_effect=RuntimeError('ReadTimeout')):
            with self.assertRaises(RuntimeError):
                stone._load_uncached('test', '1')

    def test_partial_does_not_update_or_compare_last_good(self):
        result = Result(dict(project_id=1, sub_id='01', project='P', corpus='C', url='url'))
        result.add(lot_id='1', area=10, price_total=100)
        result.notes.append('выгрузка неполная: страница недоступна')
        result.prev = {'date': '2026-12-01', 'lots': [{'lot_id': '2'}]}
        with patch.object(engine, '_hist_path') as path:
            engine.save_last(result)
            path.assert_not_called()
        self.assertEqual(engine.compare_runs([result]), ([], None))


if __name__ == '__main__':
    unittest.main()
