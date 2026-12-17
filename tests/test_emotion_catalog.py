import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import emotion


def catalog(building=1, section=3, status='available'):
    data = []

    def pack(value):
        i = len(data)
        data.append(None)
        if isinstance(value, dict):
            data[i] = {k: pack(v) for k, v in value.items()}
        else:
            data[i] = value
        return i

    pack(dict(id=22115, uuid='02A0A55D-627A-416A-8341-0D81D5BB9148',
              status=status, number='О.11', cost=63760400, discount_cost=63760400,
              meter_cost=473000, discount_meter_cost=473000, project_id=14,
              building=building, section=section, number_on_floor=2,
              layout=dict(type='non-residential', area=134.8),
              properties=dict(name='Офисное помещение'), floor=dict(number=7)))
    return '<script id="__NUXT_DATA__" type="application/json">' + json.dumps(data) + '</script>'


class EmotionCatalogTests(unittest.TestCase):
    def test_building_and_section_are_distinct(self):
        row, = emotion.parse_catalog(catalog())
        self.assertEqual((row['lot_id'], row['floor'], row['area']), ('О.11', 7, 134.8))
        self.assertIn('/korpus-1/sekcija-3/', row['url'])
        self.assertIn('корпус 1, секция 3', row['flags'])

    def test_other_building_section_and_status_are_excluded(self):
        for html in [catalog(building=3), catalog(section=2), catalog(status='sold')]:
            with self.assertRaises(ValueError):
                emotion.parse_catalog(html)


if __name__ == '__main__':
    unittest.main()
