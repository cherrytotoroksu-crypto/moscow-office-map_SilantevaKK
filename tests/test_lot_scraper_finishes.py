"""Регрессии отделки: реальные варианты FORMA/Profitbase и ошибочные признаки."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRAPER = Path(__file__).resolve().parents[1] / 'lot_scraper'
sys.path.insert(0, str(SCRAPER))
sys.path.insert(0, str(SCRAPER / 'sites'))
from core import Result
from finishes import normalize_finish, forma_finish, from_fields
import coldy
import hydra
import stone
import eon
import build_39
import mr_price_pdf

TARGET = dict(project_id=999, sub_id='01', project='Тест', corpus='Корпус 1', url='https://example.org/')


class FinishTests(unittest.TestCase):
    def test_official_labels_and_types(self):
        for raw, want in [('Без отделки', 'Без отделки'), ('Shell&Core', 'Без отделки'),
                          ('Shell & Core', 'Без отделки'), ('Офисы без отделки', 'Без отделки'),
                          ('Предчистовая', 'Предчистовая'), ('White box', 'Предчистовая'),
                          ('Пред чистовая отделка', 'Предчистовая'), ('Дизайнерская ', 'Готовая отделка'),
                          ('С мебелью', 'Готовая отделка'), ('Чистовая отделка', 'Готовая отделка'),
                          ({'name': 'Без отделки'}, 'Без отделки'), ('Офис', None), ('Торговля', None),
                          ('Готовность 2029', None), ('Отделка по запросу', None),
                          ('Предчистовая или готовая', None), (True, None), (False, None), (0, None)]:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_finish(raw), want)

    def test_forma_whitebox_was_lost(self):
        row = {'attributes': {'whiteBox': True}, 'attributesData': {
            'finish': {'whiteBox': {'name': 'Предчистовая', 'value': True}}}}
        fields = forma_finish(row, 'https://workplace.forma.ru/flat/1038913')
        self.assertEqual(fields['finish'], 'Предчистовая')
        self.assertIn('whiteBox', fields['finish_evidence'])
        self.assertEqual(fields['finish_scope'], 'lot')

    def test_forma_conflicts_and_unset_flags_are_not_guessed(self):
        self.assertIsNone(forma_finish({'attributes': {'finish': 'false'}}).get('finish'))
        self.assertIsNone(forma_finish({'attributes': {'woWhitebox': True}}).get('finish'))
        fields = forma_finish({'attributes': {'whiteBox': True, 'finish': True}})
        self.assertIsNone(fields['finish'])
        result = Result(TARGET)
        result.add(area=100, price_total=50_000_000, **fields)
        self.assertIn('противоречива', result.lots[0]['flags'])

    def test_result_preserves_original_and_handles_dictionary(self):
        result = Result(TARGET)
        result.add(area=100, price_total=50_000_000, finish={'name': 'Дизайнерская'})
        row = result.lots[0]
        self.assertEqual(row['finish'], 'Готовая отделка')
        self.assertIn('Дизайнерская', row['finish_evidence'])
        self.assertEqual(row['finish_source'], TARGET['url'])

    def test_api_conflict_retains_evidence(self):
        fields = from_fields({'facing': 'Без отделки', 'finishing': 'White box'})
        self.assertIsNone(fields['finish'])
        self.assertIn('facing', fields['finish_evidence'])

    def test_coldy_without_finish_is_not_ready(self):
        html = '''<article class="offices-card">Офис, 100 м² | Таллер |
                  Корпус Восток | Без отделки | Этаж | 3 | из 12 | 3.01 | 50 000 000 ₽</article>'''
        with patch.object(coldy, 'render', return_value=html):
            result = coldy.run({**TARGET, 'coldy_project': 'Таллер'})
        self.assertEqual(result.lots[0]['finish'], 'Без отделки')

    def test_hydra_office_type_is_not_finish(self):
        data = {'apartments': {'a': dict(t='Офис', st=1, n=1, sq=100, f=2, tc=50_000_000),
                               'b': dict(t='Офисы без отделки', st=1, n=2, sq=100, f=3, tc=50_000_000)}}
        with patch.object(hydra, 'get', return_value=Mock(json=lambda: data)):
            rows = hydra.run(TARGET).lots
        self.assertIsNone(rows[0]['finish'])
        self.assertEqual(rows[1]['finish'], 'Без отделки')

    def test_stone_repeated_page_is_error(self):
        data = {'data': [{'id': 1}], 'meta': {'total': 2}}
        with patch.object(stone, '_cache', {}), patch.object(stone, 'get', return_value=Mock(json=lambda: data)):
            with self.assertRaisesRegex(RuntimeError, 'уникальных'):
                stone._load('test', '1')

    def test_eon_pagination_and_corpus(self):
        html = '''<div>Найдено 1 офисов</div><article class="office-directory-item">
                  <a class="office-card-link" href="/catalog/1/">Офис 71,33 м²</a>
                  <span class="eon-office-number">1.4.17</span><ul><li>1 корпус</li><li>Этаж 4 из 21</li></ul>
                  <b class="price">22 968 260 ₽</b></article>
                  <button class="office-directory-load-more" data-nav-num="1" data-next-page="2"></button>'''
        rows, total, next_page = eon.parse_page(html, 'https://eon-bc.ru/catalog/')
        self.assertEqual(total, 1)
        self.assertEqual(next_page, ('PAGEN_1', '2'))
        self.assertEqual(rows[0]['lot_id'], '1.4.17')
        self.assertEqual(rows[0]['area'], 71.33)
        self.assertIsNone(rows[0]['finish'])

    def test_mr_pdf_reads_spaced_prices_and_skips_reserved(self):
        text = '''40 этаж\nСтатус  Цена с НДС\n
                  40.04   Свободно   235,26   824 700   194018 922
                  41.04   Бронь      233,21   831 000   193797 510'''
        reader = Mock(pages=[Mock(extract_text=lambda **kwargs: text)])
        with patch('pypdf.PdfReader', return_value=reader):
            rows = mr_price_pdf.parse_pdf(b'%PDF')
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['price_total'], 194018922)
        self.assertEqual(rows[0]['floor'], 40)
        self.assertEqual(mr_price_pdf._file_date('Башня Слава_Прайс-лист 27.11.26.pdf').isoformat(), '2026-11-27')

    def test_old_raw_export_has_district_columns_and_audit(self):
        import openpyxl
        from core import FIELDS
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            base = openpyxl.Workbook()
            base.active.title = 'Продажа Q3 NEW'
            base.active.append(build_39.COLS)
            base.save(root / 'base.xlsx')
            base.close()
            result = Result(TARGET)
            result.add(lot_id='1', area=100, floor=2, price_total=50_000_000, finish='Дизайнерская')
            raw = openpyxl.Workbook()
            raw.active.title = 'Лоты (сырые)'
            old_fields = FIELDS[:17]
            raw.active.append(old_fields)
            # Старые выгрузки содержали исходное значение без новых полей доказательства.
            row = {**result.lots[0], 'finish': 'Дизайнерская'}
            raw.active.append([row.get(key) for key in old_fields])
            raw.create_sheet('Отчёт').append(['ID проекта', 'SubID'])
            raw.save(root / 'raw.xlsx')
            raw.close()
            (root / 'registry_q3.csv').write_text('project_id;sub_id;domain;project;corpus;q3_lots;q3_area\n', encoding='utf-8-sig')
            with patch.object(build_39, 'HERE', root), patch.object(build_39, 'svod_path', return_value=root / 'base.xlsx'):
                path, stats = build_39.build(root / 'raw.xlsx', root / 'export.xlsx')
            wb = openpyxl.load_workbook(path)
            try:
                self.assertEqual(list(next(wb['Продажа'].values)), build_39.COLS)
                self.assertEqual(wb['Продажа'].max_column, 41)
                self.assertIn('Деловой район (сформированный)', build_39.COLS)
                self.assertIn('Деловой район (формирующийся)', build_39.COLS)
                self.assertEqual(wb['Продажа'].cell(2, 21).value, 'Готовая отделка')
                self.assertEqual(wb['Проверка отделки'].cell(2, 6).value, 'Дизайнерская')
                self.assertEqual(wb['Проверка отделки'].cell(2, 7).value, TARGET['url'])
                self.assertIn('Новые старты', wb.sheetnames)
                self.assertEqual(stats['lots'], 1)
            finally:
                wb.close()


if __name__ == '__main__':
    unittest.main()
