import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'lot_scraper'))
from sites.monique import KORP_MOLODEZHNAYA, korp_molodezhnaya_pages
from snapshot_history import connect, record


def office(i):
    return {'id': str(i), 'number': f'Ф.{i}', 'complex_id': KORP_MOLODEZHNAYA,
            'complex_name': 'КОРП.Молодёжная', 'building_number': 'К2',
            'status': 'free', 'offer_types': ['sale'], 'purpose': 'office'}


class KorpScopeTests(unittest.TestCase):
    def test_pagination_is_scoped_and_complete(self):
        requests = []
        def fetch(payload):
            requests.append(payload)
            return [office(i) for i in range(42)][payload['offset']:payload['offset'] + 16]
        rows = korp_molodezhnaya_pages(fetch)
        self.assertEqual(len(rows), 42)
        self.assertEqual([p['offset'] for p in requests], [0, 16, 32])
        self.assertEqual(requests[0]['filters'][1]['value'], [KORP_MOLODEZHNAYA])

    def test_foreign_building_and_repeated_pages_fail_closed(self):
        foreign = dict(office(1), complex_id='other')
        with self.assertRaises(ValueError):
            korp_molodezhnaya_pages(lambda _: [foreign])
        with self.assertRaises(ValueError):
            korp_molodezhnaya_pages(lambda _: [office(i) for i in range(16)])

    def test_adapter_change_resets_comparison_without_false_departures(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = connect(Path(tmp) / 'history.sqlite3')
            try:
                db.executemany('INSERT INTO runs(id,started) VALUES(?,?)',
                               [(1, 'a'), (2, 'b'), (3, 'c')])
                target = {'project_id': 251, 'sub_id': '01', 'project': 'KORP',
                          'corpus': 'Корпус 1', 'site': 'monique'}
                old = {'lots': [{'lot_id': str(i), 'status': 'В продаже'} for i in range(73)]}
                new = {'lots': [{'lot_id': str(i), 'status': 'В продаже'} for i in range(42)]}
                self.assertEqual(record(db, 1, target, False, old), 'ok')
                target['site'] = 'monique_korp'
                self.assertEqual(record(db, 2, target, False, new), 'ok')
                self.assertEqual(record(db, 3, target, False, new), 'ok')
                self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE kind='not_seen_twice'").fetchone()[0], 0)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM events WHERE run_id=2 AND kind='baseline'").fetchone()[0], 42)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM observations WHERE run_id=1').fetchone()[0], 73)
            finally:
                db.close()
