import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import peredelkino_offices


class PeredelkinoOfficesTests(unittest.TestCase):
    def test_preserves_full_numbers_and_distinguishes_suffixes(self):
        html = ('<div class="cards-container">'
                '<a class="card" href="/a/">№ 1/К5-Б-29 | 1 этаж | 71,5 м² | 41 291 250 ₽</a>'
                '<a class="card" href="/b/">№ 1/К5-Б-30 | 1 этаж | 72 м² | 42 000 000 ₽</a>'
                '<a class="card" href="/c/">№ 2.3/4-А | 3 этаж | 80 м² | 45 000 000 ₽</a>'
                '</div>')
        target = dict(project_id=297, sub_id='01', project='Родина Переделкино',
                      corpus='Корпус 6', url='https://peredelkino-offices.ru/')
        with patch.object(peredelkino_offices, 'get', return_value=SimpleNamespace(text=html)):
            result = peredelkino_offices.run(target)
        self.assertIsNone(result.error)
        self.assertEqual([row['lot_id'] for row in result.lots],
                         ['1/К5-Б-29', '1/К5-Б-30', '2.3/4-А'])
        self.assertEqual(result.lots[0]['area'], 71.5)
        self.assertEqual(result.lots[0]['price_total'], 41291250)
