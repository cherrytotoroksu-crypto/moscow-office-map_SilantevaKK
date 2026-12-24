import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import krost, enthusiast, geolog


def target(**extra):
    return dict(project_id=1, sub_id='01', project='Test', corpus='01', url='https://example.com', **extra)


class PartialCatalogTests(unittest.TestCase):
    def test_krost_retries_only_failed_floor(self):
        calls = []
        def fetch(url, **kwargs):
            calls.append(url)
            if 'building' in url:
                data = {'floor_set': [{'id': 1, 'total_count': 1}, {'id': 2, 'total_count': 1}]}
            else:
                if 'floor/2/' in url and calls.count(url) == 1:
                    raise RuntimeError('ReadTimeout')
                ident = '1' if 'floor/1/' in url else '2'
                data = {'commercial_set': [dict(number=ident, deal_type=1, status=1, area=100, price=1000000)]}
            return SimpleNamespace(json=lambda: data)
        with patch.object(krost, 'get', side_effect=fetch), patch.object(krost.time, 'sleep'):
            result = krost.run(target(krost_building=1))
        self.assertEqual(len(result.lots), 2)
        self.assertFalse(any('выгрузка неполная' in note for note in result.notes))
        self.assertEqual(sum('floor/1/' in url for url in calls), 1)

    def test_geolog_retains_initial_rows_when_browser_fails(self):
        html = ('<div class="offices__row">Офис № 17.5 | 17 этаж | 156,7 м² | '
                '440 000 ₽ | 78 350 000 ₽</div><div class="offices__list-more"><button>ещё</button></div>')
        with patch.object(geolog, 'get', return_value=SimpleNamespace(text=html)), \
             patch.object(geolog, 'render', side_effect=RuntimeError('timeout')):
            result = geolog.run(target())
        self.assertEqual(len(result.lots), 1)
        self.assertTrue(any('выгрузка неполная' in note for note in result.notes))

    def test_krost_keeps_confirmed_floors(self):
        def fetch(url, **kwargs):
            if 'building' in url:
                data = {'floor_set': [{'id': 1, 'total_count': 1}, {'id': 2, 'total_count': 1}]}
            elif 'floor/1/' in url:
                data = {'commercial_set': [dict(number='1', deal_type=1, status=1, area=100, price=1000000)]}
            else:
                raise RuntimeError('ReadTimeout')
            return SimpleNamespace(json=lambda: data)
        with patch.object(krost, 'get', side_effect=fetch):
            result = krost.run(target(krost_building=1))
        self.assertEqual(len(result.lots), 1)
        self.assertTrue(any('выгрузка неполная' in note for note in result.notes))

    def test_enthusiast_keeps_confirmed_cards(self):
        def fetch(url, **kwargs):
            if url.endswith('/2'):
                raise RuntimeError('ReadTimeout')
            return SimpleNamespace(status_code=200, text='ok')
        with patch.object(enthusiast, 'catalog_links', return_value={'https://example.com/1': '1', 'https://example.com/2': '2'}), \
             patch.object(enthusiast, 'get', side_effect=fetch), \
             patch.object(enthusiast, 'parse_detail', return_value=dict(lot_id='1', area=100, status='В продаже')):
            result = enthusiast.run(target(enthusiast_tower='A'))
        self.assertEqual(len(result.lots), 1)
        self.assertTrue(any('выгрузка неполная' in note for note in result.notes))
