import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import stone


class StoneWholeProjectTests(unittest.TestCase):
    target = dict(site='stone', project_id=877, sub_id='01', project='STONE Белорусская 2',
                  corpus='Здание целиком', url='https://stone.ru/commercial/belorusskaya2',
                  stone_whole='Белорусская 2')
    page = '''<h1>STONE Белорусская 2</h1><p>Проект представлен на старте продаж в формате
    отдельно стоящего здания для размещения штаб-квартиры.</p><div>11 490 м²</div>
    <div>Общая площадь здания</div><div>7 798 м²</div><div>Полезная площадь</div>'''

    def test_building_without_published_price(self):
        with patch.object(stone, 'get', return_value=SimpleNamespace(content=self.page)):
            result = stone.run(self.target)
        self.assertIsNone(result.error)
        self.assertEqual(len(result.lots), 1)
        lot = result.lots[0]
        self.assertEqual(lot['area'], 7798)
        self.assertEqual(lot['record_type'], 'Здание')
        self.assertIsNone(lot['lot_id'])
        self.assertIsNone(lot['price_total'])

    def test_description_alone_does_not_confirm_sale(self):
        with self.assertRaises(ValueError):
            stone._whole_project_offer(self.page.replace('на старте продаж', 'в проекте'), self.target)

    def test_missing_useful_area_rejected(self):
        with self.assertRaises(ValueError):
            stone._whole_project_offer(self.page.replace('Полезная площадь', 'Площадь участка'), self.target)
