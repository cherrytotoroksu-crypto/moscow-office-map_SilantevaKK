"""Регрессии по сохранённым публичным карточкам КОРП и Гранель, декабрь 2026."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

SCRAPER = Path(__file__).resolve().parents[1] / 'lot_scraper'
sys.path[:0] = [str(SCRAPER), str(SCRAPER / 'sites')]
import granelle
import monique
from targets import T

TARGET = dict(project_id=290, sub_id='01', project='БЦ Павелецкая от Гранель', corpus='Мини-офисы',
              url='https://granelle.ru/offices/?project=mini-bc-paveleckaya-ot-granelle',
              granelle_name='Павелецкая от Гранель мини-офисы')


def granelle_card(identity=71118, project=TARGET['granelle_name'], finish='Без отделки'):
    return f'''<article class="FlatsCard_test"><a href="/offices/mini-bc-paveleckaya-ot-granelle/{identity}">
    <h2>Офис 36.75 м<span>2</span></h2><b>от 29 021 739 ₽</b><div>- 9%</div><div>31 956 522 ₽</div>
    <div>цена за м²: 789 707 ₽</div><div>{finish}</div><div>{project}</div><div>Этаж 1 из 2</div>
    </a></article>'''


def monique_card(identity='Ф.173', finish='Чистовая отделка'):
    return f'''С отделкой в подарок
№ {identity}
1, Этаж 29/40
Офис
199.8 м
2
89 162 748
руб.
80 246 473
руб.
или 401 634
руб.
/м²
{finish}'''


class CommercialFinishTests(unittest.TestCase):
    def test_monique_keeps_price_and_per_lot_finish(self):
        cards = [monique_card(), monique_card('Ф.174', 'Без отделки'), monique_card('Ф.175', '')]
        with patch.object(monique, '_render', return_value=('Смотреть 3 объекта', cards)):
            result = monique.run(TARGET)
        self.assertIsNone(result.error)
        self.assertEqual([x['finish'] for x in result.lots], ['Готовая отделка', 'Без отделки', None])
        self.assertEqual(result.lots[0]['price_total'], 80_246_473)
        self.assertEqual(result.lots[0]['finish_scope'], 'lot')
        self.assertIn('Чистовая отделка', result.lots[0]['finish_evidence'])
        self.assertIn('89 162 748', result.lots[0]['flags'])

    def test_monique_advertising_and_lobby_do_not_imply_finish(self):
        card = monique_card(finish='Дизайнерская отделка лобби')
        with patch.object(monique, '_render', return_value=(card, [card])):
            result = monique.run(TARGET)
        self.assertIsNone(result.lots[0]['finish'])

    def test_monique_conflicting_labels_and_duplicate_render(self):
        card = monique_card(finish='Чистовая отделка\nБез отделки')
        with patch.object(monique, '_render', return_value=('Смотреть 1 объект', [card, card])):
            result = monique.run(TARGET)
        self.assertIsNone(result.error)
        self.assertEqual(len(result.lots), 1)
        self.assertIsNone(result.lots[0]['finish'])
        self.assertIn('Без отделки', result.lots[0]['finish_evidence'])

    def test_pole_gallery_supplies_finish_only_for_tower_a(self):
        source = 'https://pole-office.moscow/'
        tower = dict(TARGET, monique_office_gallery=source)
        html = '''<section class="PromoGalleryE__MoniqueType3">
          <button class="PromoGalleryE__MoniqueType3__CategoryButton --is-active">Офисы в Башне А</button>
          <div class="PromoGalleryE__MoniqueType3__CategoryCard__title">Отделка Shell&amp;Core</div>
        </section>'''
        a = monique_card('А-01', '').replace('/40', '/42')
        b = monique_card('Б-01', '').replace('/40', '/32')
        explicit = monique_card('А-02').replace('/40', '/42')
        with patch.object(monique, '_render', return_value=('Смотреть 3 объекта', [a, b, explicit])), \
                patch.object(monique, 'get', return_value=Mock(content=html.encode())):
            rows = monique.run(tower).lots
        self.assertEqual([row['finish'] for row in rows], ['Без отделки', None, 'Готовая отделка'])
        self.assertEqual(rows[0]['finish_source'], source)
        self.assertEqual(rows[0]['finish_scope'], 'building')

    def test_granelle_project_filter_finish_and_price(self):
        rows = [dict(id=71118, project=TARGET['granelle_name'], project_slug='mini',
                     status=1, type='nonresidential_premise', area=36.75, floor=1,
                     current_price=29021739, price_per_meter=789707, finish_type='without_finish'),
                dict(id=99, project='Другой проект')]
        with patch.object(granelle, 'fetch_catalog', return_value=rows):
            result = granelle.run(TARGET)
        self.assertIsNone(result.error)
        self.assertEqual(len(result.lots), 1)
        row = result.lots[0]
        self.assertEqual(row['lot_id'], '71118')
        self.assertEqual(row['finish'], 'Без отделки')
        self.assertEqual('without_finish', row['finish_evidence'])
        self.assertTrue(row['finish_source'].rstrip('/').endswith('/71118'))
        self.assertEqual(row['area'], 36.75)
        self.assertEqual(row['price_total'], 29_021_739)

    def test_granelle_incomplete_project_is_error(self):
        data = dict(count=2, next=None, results=[dict(id=71118)])
        with patch.object(granelle, 'get', return_value=Mock(json=lambda: data)):
            result = granelle.run(TARGET)
        self.assertIn('неполный каталог', result.error)

    def test_granelle_conflicting_card_does_not_get_finish(self):
        row = dict(id=71118, project=TARGET['granelle_name'], project_slug='mini',
                   status=1, type='nonresidential_premise', area=36.75,
                   finish_type='Без отделки или Чистовая отделка')
        with patch.object(granelle, 'fetch_catalog', return_value=[row]):
            result = granelle.run(TARGET)
        self.assertIsNone(result.lots[0]['finish'])
        self.assertIn('Чистовая отделка', result.lots[0]['finish_evidence'])

    def test_existing_project_id_has_one_target(self):
        targets = [t for t in T if t['project_id'] == 290]
        self.assertEqual(len(targets), 1)
        self.assertEqual(targets[0]['site'], 'granelle')


if __name__ == '__main__':
    unittest.main()
