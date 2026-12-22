"""Publish aggregate sale observations by collection time, without raw payloads."""
import argparse
import json
import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'data' / 'lot_history' / 'series'
DB = Path(os.environ.get('OFFICE_SNAPSHOT_STORE', ROOT / 'lot_scraper' / 'snapshots')) / 'lots.sqlite3'


def export_run(db, run_id, public=PUBLIC):
    run = db.execute('SELECT started,finished FROM runs WHERE id=?', (run_id,)).fetchone()
    if not run or not run[1]:
        return False
    started, finished = run
    rows = []
    query = """SELECT a.target,a.project,a.corpus,a.status,COUNT(o.lot_id),
                      COUNT(o.area),SUM(o.area),
                      SUM(CASE WHEN o.price_m2>0 AND o.area>0 THEN o.area ELSE 0 END),
                      SUM(CASE WHEN o.price_m2>0 AND o.area>0 THEN o.price_m2*o.area ELSE 0 END)
               FROM attempts a LEFT JOIN observations o
                 ON o.run_id=a.run_id AND o.target=a.target
               WHERE a.run_id=? GROUP BY a.target ORDER BY a.target"""
    for target, project, corpus, status, count, area_count, area, priced_area, value in db.execute(query, (run_id,)):
        reliable = status in ('ok', 'ok_empty')
        project_id, _, subid = target.partition('|')
        rows.append(dict(target=target, project_id=project_id, subid=subid,
                         project=project, corpus=corpus, status=status,
                         lots=count if reliable else None,
                         area=area if reliable and area_count == count and count else (0 if reliable and not count else None),
                         priced_area=(priced_area or 0) if reliable else None,
                         price_area_sum=(value or 0) if reliable else None))
    public = Path(public)
    public.mkdir(parents=True, exist_ok=True)
    month = started[:7]
    path = public / (month + '.json')
    runs = json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
    record = dict(started=started, finished=finished, targets=rows)
    runs = [r for r in runs if r['started'] != started] + [record]
    runs.sort(key=lambda r: r['started'])
    path.write_text(json.dumps(runs, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    manifest = public / 'index.json'
    months = sorted(p.stem for p in public.glob('????-??.json'))
    manifest.write_text(json.dumps(dict(version=1, months=months)), encoding='utf-8')
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', type=Path, default=DB)
    parser.add_argument('--public', type=Path, default=PUBLIC)
    parser.add_argument('--latest', action='store_true', help='Export only the latest completed run')
    args = parser.parse_args()
    with sqlite3.connect(args.db.resolve().as_uri() + '?mode=ro', uri=True) as db:
        ids = [r[0] for r in db.execute('SELECT id FROM runs WHERE finished IS NOT NULL ORDER BY id')]
        if args.latest:
            ids = ids[-1:]
        for run_id in ids:
            export_run(db, run_id, args.public)
    print('Exported completed runs:', len(ids))


if __name__ == '__main__':
    main()
