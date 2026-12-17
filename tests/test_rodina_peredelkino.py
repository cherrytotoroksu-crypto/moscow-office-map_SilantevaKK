import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.rodina_peredelkino import parse_catalog, parse_detail


class RodinaPeredelkinoTests(unittest.TestCase):
    def test_catalog_matches_detail(self):
        catalog = ('<div class="cards-container"><a class="card" href="/offices/6-4/">'
                   '№6/4 Офисный центр 6 этаж Офисное помещение 181 м² 48 674 520 ₽</a></div>')
        detail = ('<div class="card-page"><div class="breadcrumb">Офис №6/4</div>'
                  '<div class="card-unit-title-container">Офис 181 м²</div>'
                  '<div class="card-unit-description-container">Этаж 6 из 31 Срок сдачи 2029</div>'
                  '<div class="card-row-price">48 674 520 ₽</div></div>')
        rows = parse_catalog(catalog)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], parse_detail(detail))
        self.assertEqual(rows[0][0]['price_total'], 48674520)

    def test_rejects_missing_and_external_cards(self):
        for html in ('<html/>', '<div class="cards-container"><a class="card" '
                      'href="https://example.com/offices/6-4/">№6/4 6 этаж 181 м² 48 674 520 ₽</a></div>'):
            with self.assertRaises(ValueError):
                parse_catalog(html)
        with self.assertRaises(ValueError):
            parse_detail('<html/>')
