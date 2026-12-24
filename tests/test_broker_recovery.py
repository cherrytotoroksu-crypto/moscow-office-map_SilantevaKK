import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from broker_recovery import OFFICIAL_SOURCES, official_source_reminder, parse_ahead, parse_valtri


class BrokerRecoveryTests(unittest.TestCase):
    def test_reminder_names_both_official_sources(self):
        self.assertEqual(set(OFFICIAL_SOURCES), {'ahead', 'valtri'})
        for project in OFFICIAL_SOURCES:
            self.assertIn(project, official_source_reminder())
        self.assertIn('официальных', official_source_reminder())

    def test_ahead_extracts_price_without_inventing_lot_id(self):
        html = '''<div class="offices-row"><div data-label="Площадь">90 м²</div>
        <div data-label="Этаж">3</div><div data-label="Цена за м²">от 596 850 ₽/м²</div>
        <div data-label="Стоимость">53 716 500 ₽</div></div>'''
        row, = parse_ahead(html)
        self.assertEqual((row['area_m2'], row['price_rub'], row['broker_id']),
                         (90, 53716500, ''))

    def test_valtri_requires_id_and_price(self):
        html = '''<table><tr class="tbl_free_meter" id="lot-209775">
        <td class="mgk-pl">1209 кв.м</td><td class="mgk-et">8</td>
        <td class="mgk-st">662 679</td><td class="mgk-mes">801 179 390</td>
        </tr></table>'''
        row, = parse_valtri(html)
        self.assertEqual((row['broker_id'], row['price_rub']), ('209775', 801179390))
        self.assertEqual(parse_valtri('<table><tr class="tbl_free_meter" id="lot-1"></tr></table>'), [])
