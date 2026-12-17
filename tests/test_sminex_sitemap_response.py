import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import sminex_cards, sminex_luzhnetskiy, sminex_tishinskiy


class SminexSitemapResponseTests(unittest.TestCase):
    def test_protection_page_is_reported_for_all_projects(self):
        class Response:
            content = b'<html><head></head><body><div class="gorizontal-vertikal">'

        targets = [
            (sminex_cards, 'Мануфактура XIX'),
            (sminex_luzhnetskiy, 'Лужнецкий'),
            (sminex_tishinskiy, 'Тишинский бульвар'),
        ]
        with patch.object(sminex_cards, 'get', return_value=Response()), \
             patch.object(sminex_luzhnetskiy, 'get', return_value=Response()), \
             patch.object(sminex_tishinskiy, 'get', return_value=Response()):
            for module, project in targets:
                with self.subTest(project=project):
                    result = module.run(dict(sminex_project=project))
                    self.assertIn('защитной страницей', result.error)
                    self.assertEqual(result.lots, [])

    def test_valid_sitemap_and_invalid_xml(self):
        self.assertTrue(sminex_cards.sitemap_root(b'<urlset><url><loc>test</loc></url></urlset>').tag.endswith('urlset'))
        with self.assertRaisesRegex(ValueError, 'некорректный XML'):
            sminex_cards.sitemap_root(b'<urlset><url>')
