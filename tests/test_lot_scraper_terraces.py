import sys
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock, patch

SCRAPER = Path(__file__).resolve().parents[1] / 'lot_scraper'
sys.path[:0] = [str(SCRAPER), str(SCRAPER / 'sites')]

import autodetect
import chalet
import forma
import hydra
import level
import stone
from core import Result, terr
from engine import terrace_review_reason


class TerraceTests(unittest.TestCase):
    def test_summer_area_alone_does_not_confirm_a_stone_terrace(self):
        unknown = stone._terrace_fields({'area_summer_premises': '6.20', 'terrace': False, 'balcony': True})
        self.assertIsNone(unknown['terrace'])
        self.assertIn('без подтверждения', unknown['terrace_evidence'])
        mixed = stone._terrace_fields({'area_summer_premises': '25.00', 'terrace': True, 'loggia': True})
        self.assertEqual(mixed['terrace'], 'да')
        explicit = stone._terrace_fields({'area_summer_premises': '32.00', 'terrace': True, 'balcony': False})
        self.assertEqual(explicit['terrace'], 32)

    def test_chalet_reads_private_lot_metrics_and_not_other_objects(self):
        html = """<main><aside>Терраса 200 м²</aside><article class="property-layout">
            <figcaption class="lot-description">Офис с собственной террасой на кровле</figcaption>
            <div class="property-details">
            <dl class="metric"><dt class="metric-label">Терраса</dt><dd class="metric-value">37,6 м²</dd></dl>
            <dl class="metric"><dt class="metric-label">Терраса на кровле</dt><dd class="metric-value">63 м²</dd></dl>
            <dl class="metric"><dt class="metric-label">Общая терраса</dt><dd class="metric-value">500 м²</dd></dl>
            </div></article></main>"""
        area, proof = chalet._terrace_metrics(html)
        self.assertEqual(area, 100.6)
        self.assertIn('на кровле 63 м²', proof)
        self.assertEqual(chalet._terrace_metrics(html.replace('с собственной террасой на кровле', 'с выходом к общей кровле'))[0],
                         37.6)

    def test_automatic_detection_requires_a_lot_terrace(self):
        self.assertIsNone(terr('не указано'))
        self.assertEqual(terr('32 м2'), 32)
        self.assertFalse(forma._terrace({'attributes': {'terrasaForma': 'false'}}))
        self.assertIsNone(autodetect.terrace_of({'summerPremises': 12, 'title': 'Офис без террасы',
                                              'sharedTerraceArea': 190, 'features': ['Общая терраса']}))
        self.assertEqual(autodetect.terrace_of({'terrace_area': '19,5 м²'}), 19.5)

    def test_level_keeps_terrace_separate_from_balcony_and_does_not_infer_area(self):
        target = dict(site='level', project_id=1, sub_id='01', project='Level', corpus='Корпус',
                      url='https://business.level.ru/filter/', level_project='wn')
        lots = [dict(article='7Ф', url='/wn/office/7F/', terrace=3, balconies=None),
                dict(article='8Ф', terrace=None, balconies=3)]
        with patch.object(level, '_load', return_value=(lots, len(lots))):
            terrace, balcony = level.run(target).lots
        self.assertEqual(terrace['terrace'], 'да')
        self.assertEqual(terrace['url'], 'https://business.level.ru/wn/office/7F/')
        self.assertIn('terrace в каталоге Level: 3', terrace['terrace_evidence'])
        self.assertIsNone(balcony['terrace'])

    def test_hydra_requires_the_verified_plan_for_the_exact_available_lot(self):
        drawing = b'<svg/>'
        path = '/plan.svg'
        target = dict(site='hydra', project_id=1, sub_id='01', project='Opus', corpus='Opus',
                      url='https://opus-bc.ru/api/hydra/data',
                      terrace_plans={'exact-id': (path, sha256(drawing).hexdigest())})
        lot = {'apt_id': 'exact-id', 't': 'Офис', 'st': 1, 'tr_n': 'lot-1', '$lot': path}
        apartments = {'1': lot, '2': dict(lot, apt_id='other-id', tr_n='lot-2')}
        catalog = Mock(json=Mock(return_value={'apartments': apartments}))
        with patch.object(hydra, 'get', side_effect=[catalog, Mock(content=drawing)]) as fetch:
            exact, other = hydra.run(target).lots
        self.assertEqual(exact['terrace'], 'да')
        self.assertEqual(exact['terrace_source'], 'https://opus-bc.ru/plan.svg')
        self.assertIsNone(other['terrace'])
        self.assertEqual(fetch.call_count, 2)

        with patch.object(hydra, 'get', side_effect=[catalog, Mock(content=b'<svg>updated</svg>')]):
            changed = hydra.run(target)
        self.assertIsNone(changed.lots[0]['terrace'])
        self.assertIn('требует проверки', changed.lots[0]['terrace_evidence'])
        self.assertTrue(terrace_review_reason(changed, changed.lots[0], exact['collected']))

        lot['st'] = 0
        with patch.object(hydra, 'get', return_value=catalog) as fetch:
            self.assertEqual([x['lot_id'] for x in hydra.run(target).lots], ['lot-2'])
        fetch.assert_called_once()

    def test_booking_and_old_results_stay_out_of_current_terraces(self):
        result = Result({'site': 'chalet'})
        day = '2026-12-05'
        lot = {'status': 'В продаже', 'terrace': 63, 'collected': day}
        self.assertIsNone(terrace_review_reason(result, lot, day))
        self.assertEqual(terrace_review_reason(result, dict(lot, status='Забронирован'), day), 'Забронирован')
        self.assertTrue(terrace_review_reason(result, dict(lot, collected='2026-12-03'), day))
        self.assertTrue(terrace_review_reason(result, dict(lot, status=None), day))


if __name__ == '__main__':
    unittest.main()
