import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lot_scraper'))
sys.path.insert(0, str(ROOT / 'lot_scraper' / 'sites'))
import coldy


class ColdyCatalogTest(unittest.TestCase):
    def test_partial_html_uses_browser(self):
        partial = '<p>Найдено 2 офиса</p><article class="offices-card">Солид</article>'
        complete = partial + '<article class="offices-card">Таллер</article>'
        with patch.object(coldy, '_catalog_html', None), \
             patch.object(coldy, 'get', return_value=type('Response', (), {'text': partial})()), \
             patch.object(coldy, 'render', return_value=complete) as render:
            self.assertEqual(coldy.catalog_html(), complete)
            render.assert_called_once()

    def test_partial_browser_catalog_is_rejected(self):
        partial = '<p>Найдено 2 офиса</p><article class="offices-card">Солид</article>'
        with patch.object(coldy, '_catalog_html', None), \
             patch.object(coldy, 'get', return_value=type('Response', (), {'text': partial})()), \
             patch.object(coldy, 'render', return_value=partial):
            with self.assertRaisesRegex(RuntimeError, 'частично'):
                coldy.catalog_html()

    def test_new_run_clears_previous_catalog(self):
        import engine
        import browser
        with patch.object(coldy, '_catalog_html', 'old'), patch.dict(browser._cache, {'old': 'html'}):
            with patch.object(engine, 'preflight', return_value={}):
                engine.run_targets([])
            self.assertIsNone(coldy._catalog_html)
            self.assertFalse(browser._cache)

    def test_price_without_discount_and_corpus(self):
        html = """
        <article class="offices-card">
          <a href="/offices/519">Офис, 94.6 м²</a>
          <span>Таллер</span><span>Чистовая отделка</span>
          <span>Корпус Восток</span><span>Этаж 3 из 12</span><span>2.304</span>
          <span>73 125 000 ₽</span><span>-10%</span>
          <span>81 250 000 ₽</span><span>772 992 ₽ / м²</span>
        </article>
        <article class="offices-card offices-card--reserved">
          <span>Таллер</span><span>Корпус Восток</span><span>Бронь</span>
        </article>
        <article class="offices-card">
          <span>Таллер</span><span>Корпус Запад</span>
        </article>
        """
        target = dict(project_id=201, sub_id='01', project='Taller', corpus='Корпус Восток',
                      url=coldy.CATALOG, coldy_project='Таллер', coldy_corpus='Корпус Восток')
        with patch.object(coldy, 'catalog_html', return_value=html):
            result = coldy.run(target)
        self.assertEqual(len(result.lots), 1)
        lot = result.lots[0]
        self.assertEqual(lot['lot_id'], '2.304')
        self.assertEqual(lot['floor'], 3)
        self.assertEqual(lot['price_total'], 81250000)
        self.assertEqual(lot['price_m2'], round(81250000 / 94.6))
        self.assertEqual(lot['url'], 'https://coldy.city/offices/519')
        self.assertTrue(any('бронь' in note for note in result.notes))

    def test_no_project_cards_is_not_success(self):
        target = dict(project_id=201, sub_id='02', project='Taller', corpus='Корпус Запад',
                      url=coldy.CATALOG, coldy_project='Таллер', coldy_corpus='Корпус Запад')
        with patch.object(coldy, 'catalog_html', return_value='<article class="offices-card">Солид</article>'):
            result = coldy.run(target)
        self.assertFalse(result.lots)
        self.assertTrue(result.notes)

    def test_single_discount_price_is_not_list_price(self):
        target = dict(project_id=201, sub_id='02', project='Taller', corpus='Корпус Запад',
                      url=coldy.CATALOG, coldy_project='Таллер', coldy_corpus='Корпус Запад')
        html = ('<article class="offices-card"><a href="/offices/20">Офис, 100 м²</a>'
                '<span>ТАЛЛЕР</span><span>Корпус Запад</span><span>Этаж 8 из 11</span>'
                '<span>90 000 000 ₽</span><span>-10%</span></article>')
        with patch.object(coldy, 'catalog_html', return_value=html):
            lot = coldy.run(target).lots[0]
        self.assertIsNone(lot['price_total'])
        self.assertEqual(lot['lot_id'], '20')
        self.assertEqual(lot['floor'], 8)


if __name__ == '__main__':
    unittest.main()
