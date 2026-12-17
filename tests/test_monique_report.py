import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRAPER = Path(__file__).resolve().parents[1] / 'lot_scraper'
sys.path[:0] = [str(SCRAPER), str(SCRAPER / 'sites')]
import monique


PROJECT = 'Бизнес-центр РЕ:ПОРТ'


class ReportTests(unittest.TestCase):
    def test_project_label_is_scoped_to_card_header(self):
        self.assertTrue(monique.project_matches('№ 6.16\nБизнес-центр РЕ:ПОРТ\nБизнес-центр РЕ:ПОРТ, Этаж 6/31\nОфис', PROJECT))
        self.assertFalse(monique.project_matches('№ 6.16\nБизнес-центр на Дубнинской\nБизнес-центр РЕ:ПОРТ', PROJECT))
        self.assertFalse(monique.project_matches('№ 6.16\nБизнес-центр РЕ:ПОРТ 2\nОфис', PROJECT))

    def test_mixed_catalog_fails_without_emitting_lots(self):
        target = dict(site='monique', project_id=288, sub_id='01', project='БЦ «РЕ:ПОРТ»', corpus='РЕ:ПОРТ',
                      url='https://plus.dev/commercial', monique_project=PROJECT)
        with patch.object(monique, '_render', return_value=('', ['№ 6.16\n' + PROJECT, '№ 2\nДругой проект'])):
            result = monique.run(target)
        self.assertTrue(result.error)
        self.assertFalse(result.lots)
