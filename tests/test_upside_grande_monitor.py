import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper' / 'sites')]
import upside_grande as monitor


class UpsideGrandeMonitorTests(unittest.TestCase):
    def test_links_are_limited_to_official_project(self):
        html = '<a href="/project/grande">Upside Grande</a><a href="https://other.test/">Upside Grande</a>'
        self.assertEqual(monitor.project_links(html), ['https://upside.ru/project/grande'])

    def test_only_available_sale_offices_are_exported(self):
        offer = {'@type': 'Offer', 'availability': 'https://schema.org/InStock',
                 'businessFunction': 'http://purl.org/goodrelations/v1#Sell',
                 'price': 5000000, 'priceCurrency': 'RUB',
                 'itemOffered': {'name': 'Офис 12', 'identifier': '12', 'floorSize': {'value': 50}}}
        def page(value):
            return '<script type="application/ld+json">' + json.dumps(value) + '</script>'
        self.assertEqual(monitor.office_offers(page(offer), monitor.CATALOG)[0]['lot_id'], '12')
        for change in ({'availability': 'https://schema.org/OutOfStock'},
                       {'businessFunction': 'LeaseOut'}, {'price': 0}):
            self.assertEqual(monitor.office_offers(page({**offer, **change}), monitor.CATALOG), [])

    def test_missing_catalog_does_not_create_lots(self):
        response = type('Page', (), {'content': b'<html></html>', 'url': monitor.CATALOG})()
        with patch.object(monitor, 'get', return_value=response):
            result = monitor.run({'project_id': 154, 'sub_id': '01'})
        self.assertFalse(result.lots)
        self.assertTrue(result.error)
