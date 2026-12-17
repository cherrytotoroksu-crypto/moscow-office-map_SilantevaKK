import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import krekshino


PAGE = """<div id="allrecords">
<p>МФК «Крекшино» Получить предложение объект введен в эксплуатацию
общая площадь 12 218 м². ООО СЗ «АЛЬФА».</p>
<p>Сейчас приобретение здания целиком или этажами выгодным вложением.</p>
<button role="tab" aria-controls="whole">1-5 этаж</button>
<div id="whole">8 564 м² нажмите, чтобы приблизить изображение</div>
<button role="tab" aria-controls="floor">5 этаж</button>
<div id="floor">1 238 м²</div>
</div>"""


class KrekshinoTests(unittest.TestCase):
    def test_building_offer(self):
        offer = krekshino.parse_page(PAGE)
        self.assertEqual(offer['lot_id'], 'МФК целиком')
        self.assertEqual(offer['area'], 8564)
        self.assertEqual(offer['record_type'], 'Здание')
        self.assertEqual(offer['status'], 'Наличие уточняется')
        self.assertIn('не подтверждены', offer['flags'])
        self.assertNotIn('price_total', offer)

    def test_rejects_missing_offer_or_area(self):
        for page in [PAGE.replace('Получить предложение', ''),
                     PAGE.replace('8 564 м²', 'нет площади'),
                     PAGE.replace('12 218 м²', '1 000 м²')]:
            with self.subTest(page=page), self.assertRaises(ValueError):
                krekshino.parse_page(page)


if __name__ == '__main__':
    unittest.main()
