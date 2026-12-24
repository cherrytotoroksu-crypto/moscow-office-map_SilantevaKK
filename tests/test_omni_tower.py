import sys
from pathlib import Path

import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.omni_tower import parse_catalog


TARGET = dict(project_id=161, sub_id='01', project='Omni Tower',
              corpus='Omni Tower', url='https://omnitower.moscow/offices/')


def catalog(count=2):
    return f'''
    <script type="application/ld+json">{{"@type":"ItemList","name":"Каталог офисов",
    "numberOfItems":{count}}}</script>
    <div class="object relative" data-floor="6" data-square="75.5">
      <a href="/offices/ofis-601/"></a>
      <div class="object-title"><h4>Офис №601</h4></div>
      <span>39 226 478 ₽</span>
    </div>
    <div class="object relative" data-floor="20,21" data-square="5539">
      <a href="/offices/ofis-2000/"></a>
      <div class="object-title"><h4>Офис №2000</h4></div>
      Стоимость по запросу
    </div>'''


class OmniTowerTests(unittest.TestCase):
    def test_official_cards_and_request_price(self):
        rows = parse_catalog(catalog(), TARGET).lots
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['price_total'], 39226478)
        self.assertEqual(rows[0]['area'], 75.5)
        self.assertIsNone(rows[1]['price_total'])
        self.assertEqual(rows[1]['floor'], '20,21')
        self.assertEqual(rows[1]['record_type'], 'многоэтажный блок')
        self.assertIsNone(rows[0]['finish'])

    def test_incomplete_catalog_rejected(self):
        with self.assertRaisesRegex(ValueError, 'из 3'):
            parse_catalog(catalog(3), TARGET)


if __name__ == '__main__':
    unittest.main()
