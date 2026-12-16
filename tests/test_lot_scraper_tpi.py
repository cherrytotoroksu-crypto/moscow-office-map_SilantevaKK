"""Границы общего API TPI: проекты, сделки, типы, статусы и исходная отделка."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRAPER = Path(__file__).resolve().parents[1] / 'lot_scraper'
sys.path[:0] = [str(SCRAPER), str(SCRAPER / 'sites')]
import tpi
from finishes import normalize_finish
from targets import RESEARCH_TARGETS, T

TARGET = dict(project_id=870, sub_id='01', project='МФК ГАЛО', corpus='35к1',
              url='https://mfc-halo.ru/', tpi_project=173)


def office(identity='919901', **values):
    return dict(field_lot_id=identity, field_object_term_id=173, field_object_type='офис',
                field_deal_type='продажа', field_lot_status='свободно', field_feed_site=True,
                field_owner='собственник', title='Офис 231,2 кв.м',
                deal_data=dict(field_total_square='232.10', field_floor='9', field_price='49758900',
                               field_finishing='под чистовую отделку', field_finishing_avito='без отделки'), **values)


def payload(rows):
    return {'project_settings': {'tid': 173, 'address': 'Алтуфьевское шоссе 35 к1'}, 'data': rows}


class TPITests(unittest.TestCase):
    def test_office_sale_only_and_occupancy(self):
        rows = [office(), {**office('b'), 'field_deal_type': 'аренда'},
                {**office('c'), 'field_lot_status': 'бронь'}, {**office('d'), 'field_lot_status': 'занято'},
                {**office('e'), 'field_object_type': 'торговая площадь'},
                {**office('f'), 'field_object_type': 'помещение свободного назначения'},
                {**office('g'), 'field_object_type': 'арендный бизнес'},
                {**office('h'), 'field_feed_site': False}, {**office('i'), 'field_owner': 'посредник'}]
        result = tpi.parse_payload(payload(rows), TARGET, 'https://example.org/feed')
        self.assertEqual(len(result.lots), 1)
        row = result.lots[0]
        self.assertEqual(row['area'], 232.10)  # Заголовок округлён/устарел, используем числовое поле.
        self.assertEqual(row['price_total'], 49_758_900)
        self.assertEqual(row['finish'], 'Предчистовая')
        self.assertIn('field_finishing_avito', row['finish_evidence'])
        self.assertEqual(row['finish_scope'], 'lot')
        self.assertIn('Авито', row['flags'])

    def test_other_project_is_rejected(self):
        data = payload([office()])
        data['project_settings']['tid'] = 999
        with self.assertRaisesRegex(ValueError, 'другого проекта'):
            tpi.parse_payload(data, TARGET, '')
        with self.assertRaisesRegex(ValueError, 'другого проекта'):
            tpi.parse_payload(payload([{**office(), 'field_object_term_id': 999}]), TARGET, '')

    def test_missing_payload_is_not_successful_empty_run(self):
        with self.assertRaisesRegex(ValueError, 'список'):
            tpi.parse_payload(payload(None), TARGET, '')

    def test_duplicate_and_conflicting_id(self):
        row = office()
        result = tpi.parse_payload(payload([row, copy.deepcopy(row)]), TARGET, '')
        self.assertEqual(len(result.lots), 1)
        other = copy.deepcopy(row)
        other['deal_data']['field_price'] = '100'
        with self.assertRaisesRegex(ValueError, 'дубли'):
            tpi.parse_payload(payload([row, other]), TARGET, '')

    def test_direct_fields_conflict_is_preserved(self):
        row = office()
        row['deal_data']['field_repair'] = 'Готовая отделка'
        result = tpi.parse_payload(payload([row]), TARGET, 'https://example.org/feed')
        self.assertIsNone(result.lots[0]['finish'])
        self.assertIn('field_repair', result.lots[0]['finish_evidence'])

    def test_office_finish_is_ready_but_common_area_is_unknown(self):
        self.assertEqual(normalize_finish('офисная отделка'), 'Готовая отделка')
        self.assertIsNone(normalize_finish('офисная отделка лобби'))
        row = office()
        row['deal_data']['field_finishing'] = 'офисная отделка'
        result = tpi.parse_payload(payload([row]), TARGET, '')
        self.assertEqual(result.lots[0]['finish'], 'Готовая отделка')

    def test_sale_price_does_not_use_monthly_rent(self):
        row = office()
        row['deal_data']['field_price_per_month'] = '999999'
        with patch.object(tpi, 'get', return_value=Mock(json=lambda: payload([row]))):
            result = tpi.run(TARGET)
        self.assertIsNone(result.error)
        self.assertEqual(result.lots[0]['price_total'], 49_758_900)

    def test_local_ids_exclude_smola_and_are_unique(self):
        targets = [x for x in RESEARCH_TARGETS if x['site'] == 'tpi']
        self.assertEqual(len(targets), 2)
        self.assertEqual(len({x['project_id'] for x in targets}), 2)
        self.assertEqual({x['tpi_project'] for x in targets}, {173, 134})
        self.assertFalse({x['project_id'] for x in T} & {863, 870, 871, 872})


if __name__ == '__main__':
    unittest.main()
