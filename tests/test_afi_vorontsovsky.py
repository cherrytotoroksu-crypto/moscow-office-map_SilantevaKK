import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import afi_vorontsovsky as afi


CARD = """<div class="product-card"><a class="product-card__header-link"
href="/commerce/6716cc60-1f55-11eb-8245-0cc47aaa4272">
<div class="product-name"><h6>Офис, 34 м²</h6></div>
<div class="block"><h5>14 438 918 ₽</h5></div>
424 675 ₽/м²</a>Бизнес-центр AFI PARK 2, Секция 1, Этаж 6/21, №31/6</div>"""


class AfiVorontsovskyTests(unittest.TestCase):
    def test_card_keeps_full_number_and_discount_price(self):
        row, = afi.parse_catalog(CARD, 1)
        self.assertEqual((row['lot_id'], row['floor'], row['area']), ('31/6', 6, 34))
        self.assertEqual(row['price_total'], 14438918)
        self.assertEqual(row['price_m2'], 424675)

    def test_rejects_other_building_and_partial_catalog(self):
        for html, count in [(CARD.replace('AFI PARK 2', 'AFI PARK 3'), 1),
                            (CARD, 2), (CARD + CARD, 2)]:
            with self.subTest(count=count), self.assertRaises(ValueError):
                afi.parse_catalog(html, count)

    def test_catalog_link_requires_project_and_office_type(self):
        href = f'/commerce?project={afi.PROJECT_ID}&amp;type=Офис'
        url, count = afi.catalog_link(f'<a href="{href}">Смотреть 25 офисов</a>')
        self.assertEqual(count, 25)
        self.assertIn(afi.PROJECT_ID, url)
        with self.assertRaises(ValueError):
            afi.catalog_link('<a href="/commerce?project=other">Смотреть 25 офисов</a>')


if __name__ == '__main__':
    unittest.main()
