import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import afi2b


class AfiRedirectTests(unittest.TestCase):
    def test_homepage_is_not_a_catalog_response(self):
        response = SimpleNamespace(status_code=200, history=[object()], url='https://afi-development.com/')
        with patch.object(afi2b.requests, 'post', return_value=response):
            with self.assertRaises(ValueError):
                afi2b._post(0)


if __name__ == '__main__':
    unittest.main()
