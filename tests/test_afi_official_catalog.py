import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.afi2b import parse_official_catalog


class AfiOfficialCatalogTests(unittest.TestCase):
    def test_parse_and_reject_incomplete_catalogue(self):
        html = '''<div class="product-card"><a class="product-card__header-link"
        href="/commerce/80c889c0-1136-11f0-9fe8-0cc47aaa4272">
        <div class="product-name"><h6>Офис, 175.97 м²</h6></div>
        <div class="block"><h5>52 207 659 ₽</h5><p>58 008 511 ₽</p></div>
        <p>296 685 ₽/м²</p></a><p>Бизнес-центр Сиреневый парк</p>
        <p>Этаж 9/26, №11</p></div>'''
        rows = parse_official_catalog(html, 1)
        self.assertEqual((rows[0]['lot_id'], rows[0]['area'], rows[0]['price_total']), ('11', 175.97, 52207659))
        with self.assertRaises(ValueError):
            parse_official_catalog(html, 2)
        with self.assertRaises(ValueError):
            parse_official_catalog(html.replace('Сиреневый парк', 'Другой проект'), 1)
