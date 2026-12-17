"""Ограничения новых источников: полнота страниц, типы объектов и цена по запросу."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRAPER = Path(__file__).resolve().parents[1] / 'lot_scraper'
sys.path[:0] = [str(SCRAPER), str(SCRAPER / 'sites')]
import ssk
import euler
import forma_building
import krekshino
import sminex_cards
import stone
import upside_tech
from finishes import normalize_finish

TARGET = dict(project_id=236, sub_id='01', project='Сити Строгино', corpus='МФК',
              url='https://sskuban.ru/msk/lots', ssk_city=22, ssk_project_id=128, ssk_project='Сити Строгино')


def office(identity=1, **values):
    return {'city_id': 22, 'zhk_id': 128, 'apartment_type': 6, 'apartment_id': identity,
            'apartment_number': identity, 'apartment_status': 0, 'zhk_published': True,
            'apartment_area_total': 23, 'apartment_floor': 9, 'apartment_price': 11_270_000,
            'apartment_have_repair': True, **values}


def building_html(slug='plane', price='Цена по запросу'):
    props = {'projectsItem': [{'slug': slug, 'title': 'Плэйн', 'status': True,
                              'about_project_short': 'workplace класса A, здание целиком'}],
             'projectBlockInfo': [{'title': '<p>Общая площадь</p>', 'sticker': '17 049 м²'},
                                  {'title': '<p>Офисная площадь</p>', 'sticker': '12 144 м²'}]}
    data = json.dumps({'props': {'pageProps': props}}, ensure_ascii=False)
    return (f'<script id="__NEXT_DATA__" type="application/json">{data}</script>'
            '<nav>Другой проект — Цена по запросу</nav>'
            f'<div class="ProjectInfoContainer_container__left__abc">{price}</div>')


class NewSourcesTests(unittest.TestCase):
    def test_euler_uses_the_price_below_the_crossed_out_amount(self):
        svg = b'''<svg xmlns="http://www.w3.org/2000/svg">
          <text transform="translate(251.9 467.39)"><tspan>91 824 000</tspan></text>
          <text transform="translate(-174.11 283.01)"><tspan>119.6</tspan></text>
          <text transform="translate(251.6 433.12)"><tspan>114 780 000</tspan></text></svg>'''
        self.assertEqual(euler._price(svg), (91_824_000, 114_780_000))

    def test_sminex_checks_the_exact_offer_and_ignores_booked_lots(self):
        url = 'https://www.sminex.com/podbor-nedvizhimosti/manufaktura-xix-ofis-o52-000110544'
        offer = {'@type': 'Offer', 'url': url, 'availability': 'http://schema.org/InStock', 'price': 74_620_000}
        html = f'''<script type="application/ld+json">{json.dumps(offer)}</script>
          <h1 class="header-card_title__abc">Офис О52</h1>
          <div class="header-card_uptitle__abc">Мануфактура XIX</div>
          <a class="detail-card-header_returnButton__abc">4-й этаж</a>
          <div class="header-card_infoBlock__abc"><span class="header-card_infoTitle__abc">Площадь</span>
          <span class="header-card_infoValue__abc">198,7 м<sup>2</sup></span></div>
          <div class="header-card_infoBlock__abc"><span class="header-card_infoTitle__abc">Стоимость</span>
          <span class="header-card_infoValue__abc">74 620 000 ₽</span></div>'''
        lot = sminex_cards.parse_card(html, url, 'Мануфактура XIX')
        self.assertEqual((lot['lot_id'], lot['area'], lot['floor'], lot['price_total']), ('О52', 198.7, 4, 74_620_000))
        self.assertIsNone(sminex_cards.parse_card(html.replace('74 620 000 ₽', 'Забронирован'), url, 'Мануфактура XIX'))
        with self.assertRaisesRegex(ValueError, 'публикация этого лота'):
            sminex_cards.parse_card(html, url.replace('000110544', '000110547'), 'Мануфактура XIX')

    def test_krekshino_uses_plan_selected_by_whole_building_tab(self):
        html = """<div id="allrecords">
          ООО СЗ «АЛЬФА». Получить предложение. При покупке возможно приобретение здания целиком.
          <p>общая площадь <span>12 218 м²</span></p>
          <div id="card-retail">590 м²</div>
          <button role="tab" aria-controls="card-whole">1-5 этаж</button>
          <div id="card-whole">8 564 м²</div>
        </div>"""
        row = krekshino.parse_page(html)
        self.assertEqual(row['area'], 8564)
        self.assertEqual(row['record_type'], 'Здание')
        self.assertEqual(row['status'], 'Наличие уточняется')
        self.assertEqual(json.loads(row['object_metadata'])['Общая площадь корпуса'], 12218)

    def test_stone_whole_building_requires_the_project_status_and_ignores_menu_prices(self):
        target = dict(TARGET, stone_whole='STONE_Курская')
        html = """<nav>В продаже: 140 000 000 ₽</nav>
          <h1>Здание 17152.80 м², № STONE_Курская, 0 этаж</h1>
          <ul class="BInfo__featuresList"><li>В продаже</li></ul>
          <p data-testid="lot_card_actual_price">Цена по запросу</p>"""
        lot = stone._whole_offer(html, target)
        self.assertEqual(lot['area'], 17152.8)
        self.assertEqual(lot['record_type'], 'Здание')
        self.assertIsNone(lot['price_total'])
        with self.assertRaisesRegex(ValueError, 'подтверждение продажи'):
            stone._whole_offer(html.replace('<li>В продаже</li>', '<li>Продано</li>'), target)

    def test_upside_catalog_uses_status_and_room_type(self):
        data = [
            'upside-tech', 'Корпус Альфа', 'Корпус Бета', 'office', 'retail',
            'UNAVAILABLE', 'AVAILABLE', 'А-01', 'Б-02', 'А-03', 'Нет',
            {'projectCode': 0, 'building': 1, 'number': 7, 'roomType': 3, 'status': 5},
            {'projectCode': 0, 'building': 2, 'number': 8, 'roomType': 3, 'status': 6, 'finishing': 10},
            {'projectCode': 0, 'building': 1, 'number': 9, 'roomType': 4, 'status': 6},
        ]
        cards = ''.join(f'<article class="realty-chooser-lot--list">'
                        f'<a aria-label="Открыть лот № {number}" href="/offer/{number}"></a>'
                        f'<div class="realty-chooser-lot__layout"><p>{house}</p><p>100 м²</p>'
                        '<p>Этаж 4 из 6</p><p>Цена по запросу</p></div></article>'
                        for house, number in (('Корпус Альфа', 'А-01'), ('Корпус Бета', 'Б-02'),
                                              ('Корпус Альфа', 'А-03')))
        html = f'<script id="__NUXT_DATA__">{json.dumps(data)}</script>Показано 3 из 3{cards}'
        rows, statuses = upside_tech.parse_catalog(html, 'https://upside.ru')
        self.assertEqual(list(rows), [('Корпус Бета', 'Б-02')])
        self.assertEqual(rows[('Корпус Бета', 'Б-02')]['area'], 100)
        self.assertEqual(statuses[('Корпус Альфа', 'UNAVAILABLE')], 1)
        with self.assertRaisesRegex(ValueError, 'получено 3 карточек из 4'):
            upside_tech.parse_catalog(html.replace('3 из 3', '3 из 4'), 'https://upside.ru')

    def test_ssk_pagination_and_optional_repair(self):
        pages = [{'data': [office(1)], 'total': 2, 'next_page': 2},
                 {'data': [office(2)], 'total': 2, 'next_page': None}]
        with patch.object(ssk, '_post', side_effect=pages) as post:
            result = ssk.run(TARGET)
        self.assertIsNone(result.error)
        self.assertEqual(len(result.lots), 2)
        self.assertEqual(post.call_args_list[1].args[0]['page'], 2)
        self.assertIsNone(result.lots[0]['finish'])
        self.assertIn('услуга', result.lots[0]['flags'])

    def test_ssk_repeated_page_is_not_success(self):
        pages = [{'data': [office(1)], 'total': 2, 'next_page': 2},
                 {'data': [office(1)], 'total': 2, 'next_page': 3}]
        with patch.object(ssk, '_post', side_effect=pages):
            result = ssk.run(TARGET)
        self.assertIn('повторная', result.error.lower())

    def test_ssk_other_project_is_rejected(self):
        with patch.object(ssk, '_post', return_value={'data': [office(zhk_id=999)], 'total': 1, 'next_page': None}):
            result = ssk.run(TARGET)
        self.assertIn('другой проект', result.error)

    def test_ssk_truncated_list_is_rejected(self):
        with patch.object(ssk, '_post', return_value={'data': [office()], 'total': 75, 'next_page': None}):
            result = ssk.run(TARGET)
        self.assertIn('получено 1', result.error)

    def test_ssk_reserved_is_excluded(self):
        rows = [office(), office(2, apartment_status=1, apartment_status_str='Бронь')]
        with patch.object(ssk, '_load', return_value=rows):
            result = ssk.run(TARGET)
        self.assertEqual(len(result.lots), 1)

    def test_ssk_conditional_promo_does_not_replace_main_price(self):
        row = office(apartment_have_action=True, apartment_price_action=10_000_000)
        with patch.object(ssk, '_load', return_value=[row]):
            result = ssk.run(TARGET)
        self.assertEqual(result.lots[0]['price_total'], 11_270_000)
        self.assertIn('10 000 000', result.lots[0]['flags'])

    def test_building_price_and_areas_remain_distinct(self):
        row = forma_building.parse_page(building_html(), 'plane')
        self.assertEqual(row['record_type'], 'Здание')
        self.assertEqual(row['area'], 17049)
        self.assertEqual(json.loads(row['object_metadata'])['Площадь офисов корпуса'], 12144)
        self.assertIsNone(row['price_total'])
        self.assertIsNone(row['lot_id'])

    def test_building_wrong_project_and_changed_price_fail(self):
        with self.assertRaisesRegex(ValueError, 'нужного здания'):
            forma_building.parse_page(building_html(), 'lavin²')
        with self.assertRaisesRegex(ValueError, 'условия цены'):
            forma_building.parse_page(building_html(price='100 млн ₽'), 'plane')

    def test_finish_service_and_common_areas_are_not_office_finish(self):
        for value in ('Дизайнерское лобби', 'Чистовая отделка мест общего пользования',
                      'Черновые работы паркинга', 'Доступен ремонт', 'Готовый дизайн-проект',
                      'Без чистовой отделки', 'Отделка не включена', 'Дизайнерская архитектура'):
            with self.subTest(value=value):
                self.assertIsNone(normalize_finish(value))
        self.assertEqual(normalize_finish('Без отделочных работ'), 'Без отделки')


if __name__ == '__main__':
    unittest.main()
