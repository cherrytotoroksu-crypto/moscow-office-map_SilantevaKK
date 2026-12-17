import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites.runovsky_catalog import parse


def group(atoms):
    return '<div class="tn-group">' + ''.join(
        '<span class="tn-atom">' + a + '</span>' for a in atoms) + '</div>'


def detail(ident, price):
    return ('<div id="rec123">' + group(['Заказать звонок', 'Цена', price]) +
            group([ident, '1', '66 м 2']) + '</div>')


class RunovskyCatalogTests(unittest.TestCase):
    def test_collection_button_links_to_detail_outside_card_group(self):
        html = ('<a href="#zeropopup4">Увидеть детали</a>'
                '<div data-tooltip-hook="#zeropopup4" data-popup-rec-ids="rec123"></div>'
                + detail('R-19', '76 720 500').replace('<div id="rec123">', '<div id="rec123">'))
        self.assertEqual(parse(html), [dict(lot_id='R-19', area=66, floor=1, price_total=76720500)])

    def test_missing_linked_popup_is_rejected(self):
        with self.assertRaises(ValueError):
            parse('<a href="#zeropopup4">Увидеть детали</a>')

    def test_only_visible_cards_with_matching_details(self):
        card = group(['R-03', '1', '66 м 2', '83 112 500 ₽', 'Увидеть детали'])
        html = card + detail('R-03', '83 112 500') + detail('R-19', '76 720 500').replace(
            '66 м 2', '56 м 2')
        self.assertEqual(parse(html), [dict(lot_id='R-03', area=66, floor=1, price_total=83112500)])

    def test_mismatching_details_are_rejected(self):
        card = group(['R-03', '1', '66 м 2', '83 112 500 ₽', 'Увидеть детали'])
        with self.assertRaises(ValueError):
            parse(card + detail('R-03', '1'))
