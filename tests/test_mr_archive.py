import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'lot_scraper'))
from sites import mr_api


class MRArchiveTests(unittest.TestCase):
    target = dict(project_id=117, sub_id='01', project='Bell', corpus='Bell',
                  mr_project='BELL', url='https://www.mr-group.ru/offices/pomeshcheniya/')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.patcher = patch.object(mr_api, 'DIR', self.dir)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        mr_api._cache.clear()
        self.addCleanup(mr_api._cache.clear)

    def test_archive_never_claims_live_collection(self):
        row = dict(id=1, number='0502', project=dict(name='BELL'), building=dict(name='Bell'),
                   status=dict(code='free'), area=100, price=50000000)
        (self.dir / 'a.json').write_text(json.dumps(dict(items=[row])), encoding='utf-8')
        result = mr_api.run(self.target)
        self.assertTrue(result.stale)
        self.assertIsNone(result.lots[0]['collected'])
        self.assertIn('архив', result.lots[0]['flags'])
        self.assertIsNone(result.error)

    def test_missing_and_invalid_archives_are_reported(self):
        self.assertTrue(mr_api.run(self.target).no_retry)
        (self.dir / 'bad.json').write_text('{', encoding='utf-8')
        result = mr_api.run(self.target)
        self.assertTrue(result.error)
        self.assertTrue(result.notes)
        self.assertTrue(result.no_retry)
