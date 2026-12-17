import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import sminex_tishinskiy as tish


URL = 'https://www.sminex.com/podbor-nedvizhimosti/tishinskiy-b-ofis-o1-000087356'


def target():
    return dict(project_id='873', sub_id='01', project=tish.PROJECT, corpus='Особняк',
                url=URL, sminex_project=tish.PROJECT)


class TishinskiyTests(unittest.TestCase):
    def test_only_project_office_urls(self):
        xml = f'<urlset><url><loc>{URL}</loc></url><url><loc>{URL}</loc></url>' \
              '<url><loc>https://evil.example/podbor-nedvizhimosti/tishinskiy-b-ofis-o2</loc></url>' \
              '<url><loc>https://www.sminex.com/podbor-nedvizhimosti/other-ofis-o2</loc></url></urlset>'
        self.assertEqual(tish.catalog_urls(xml), [URL])
        with self.assertRaises(ValueError):
            tish.catalog_urls('<urlset/>')

    def test_redirect_is_partial(self):
        sitemap = Mock(content=f'<urlset><url><loc>{URL}</loc></url></urlset>'.encode())
        redirected = Mock(status_code=200, url='https://www.sminex.com/podbor-nedvizhimosti')
        with patch.object(tish, 'get', side_effect=[sitemap, redirected]):
            result = tish.run(target())
        self.assertTrue(result.error)
        self.assertTrue(any('выгрузка неполная' in n for n in result.notes))

    def test_verified_card_is_added(self):
        sitemap = Mock(content=f'<urlset><url><loc>{URL}</loc></url></urlset>'.encode())
        page = Mock(status_code=200, url=URL, content=b'card')
        lot = dict(lot_id='О1', area=76.2, price_total=78010000, status='В продаже')
        with patch.object(tish, 'get', side_effect=[sitemap, page]), patch.object(tish, 'parse_card', return_value=lot):
            result = tish.run(target())
        self.assertIsNone(result.error)
        self.assertEqual(result.lots[0]['lot_id'], 'О1')
