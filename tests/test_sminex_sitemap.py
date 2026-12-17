import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import sminex_cards


class SminexSitemapTests(unittest.TestCase):
    def test_only_exact_project_office_urls_are_discovered(self):
        xml = '''<urlset><url><loc>https://www.sminex.com/podbor-nedvizhimosti/manufaktura-xix-ofis-o1-123</loc></url>
        <url><loc>https://www.sminex.com/podbor-nedvizhimosti/manufaktura-xix-retail-123</loc></url>
        <url><loc>https://www.sminex.com/podbor-nedvizhimosti/other-ofis-o1-123</loc></url></urlset>'''
        with patch.object(sminex_cards, 'get', return_value=SimpleNamespace(content=xml)):
            urls = sminex_cards._sitemap_card_urls(dict(sminex_project='Мануфактура XIX'))
        self.assertEqual(len(urls), 1)
        self.assertIn('manufaktura-xix-ofis', urls[0])
