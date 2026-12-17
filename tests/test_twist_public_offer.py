import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import twist


class TwistPublicOfferTests(unittest.TestCase):
    def test_reads_published_parameters_and_keeps_source_date(self):
        html = '''<div class="tgme_widget_message" data-post="sminexbusiness/233">
        <div class="tgme_widget_message_text">Twist — последний офис 163 кв. м 7-й этаж ·
        137,68 млн рублей с НДС • Другой проект</div><time datetime="2026-11-06T14:11:51Z"></time></div>'''
        with patch.object(twist, 'get', return_value=SimpleNamespace(content=html)):
            offer = twist._published_offer()
        self.assertEqual(offer['area'], 163)
        self.assertEqual(offer['floor'], 7)
        self.assertEqual(offer['price_total'], 137680000)
        self.assertEqual(offer['date'], '2026-11-06')

    def test_empty_api_and_home_confirmation_returns_only_marked_archive(self):
        api = SimpleNamespace(json=lambda: dict(data=[], count=0))
        home = SimpleNamespace(text='<p>1 офис в продаже</p>')
        offer = dict(area=163, floor=7, price_total=137680000, date='2026-11-06', url='https://t.me/sminexbusiness/233')
        target = dict(project_id=205, sub_id='01', project='Twist', corpus='Корпус 1', url='https://twist-office.ru/')
        with patch.object(twist, 'get', side_effect=[api, home]), patch.object(twist, '_published_offer', return_value=offer):
            result = twist.run(target)
        self.assertEqual(result.stale, '2026-11-06')
        self.assertIsNone(result.lots[0]['lot_id'])
        self.assertIsNone(result.lots[0]['collected'])
