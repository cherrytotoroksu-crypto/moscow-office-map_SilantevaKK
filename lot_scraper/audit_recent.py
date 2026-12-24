import collections
import datetime as dt
import json
from pathlib import Path
import sqlite3
import csv

import openpyxl

ROOT = Path(__file__).resolve().parent / 'snapshots'
SINCE = '2026-12-21'
result = {}
unique = set()
for label, path in [('main', ROOT / 'lots.sqlite3'), ('desktop', ROOT / 'desktop/lots.sqlite3')]:
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    runs = []
    for rid, started, finished in db.execute('SELECT id,started,finished FROM runs ORDER BY id'):
        if dt.datetime.fromisoformat(started).astimezone().date().isoformat() < SINCE:
            continue
        statuses = dict(db.execute('SELECT status,count(*) FROM attempts WHERE run_id=? GROUP BY status', (rid,)))
        lots = db.execute('SELECT target,lot_id FROM observations WHERE run_id=?', (rid,)).fetchall()
        unique.update(lots)
        runs.append(dict(id=rid, started=started, finished=finished, statuses=statuses, observations=len(lots)))
    latest = runs[-1]['id'] if runs else None
    issues = db.execute("SELECT target,project,corpus,site,status,count,detail FROM attempts WHERE run_id=? AND status NOT IN ('ok','ok_empty') ORDER BY project", (latest,)).fetchall()
    result[label] = dict(runs=runs, latest_issues=issues)
    db.close()
folders = ROOT / 'desktop/exports'
for folder in folders.glob('*_STONE_*'):
    status_files = list(folder.glob('*.json'))
    if not status_files:
        continue
    status = json.loads(status_files[0].read_text(encoding='utf-8'))
    if status.get('complete'):
        source = next((f for f in folder.glob('*.csv') if 'сопоставлено' in f.name), next(folder.glob('*.csv')))
        with source.open(encoding='utf-8-sig', newline='') as stream:
            rows = list(csv.DictReader(stream, delimiter=';'))
        result['stone'] = dict(count=len(rows), folder=str(folder))
files = list((Path.home() / 'Downloads').glob('*CIAN*.xlsx'))
for file in files:
    book = openpyxl.load_workbook(file, read_only=True, data_only=True)
    sheet = book['Лоты стартов 2026']
    rows = sheet.values
    head = next(rows)
    source_idx = head.index('Источник')
    flag_idx = head.index('В декабрьском срезе')
    data = list(rows)
    result['cian_workbook'] = dict(file=str(file), rows=len(data),
        sources=collections.Counter(str(r[source_idx]) for r in data),
        flags=collections.Counter(str(r[flag_idx]) for r in data))
    book.close()
result['unique_db_target_lot_pairs'] = len(unique)
fresh = set()
issues = []
by_site = collections.defaultdict(set)
for label, path in [('main', ROOT / 'lots.sqlite3'), ('desktop', ROOT / 'desktop/lots.sqlite3')]:
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    for rid, started, _ in [(r['id'], r['started'], r['finished']) for r in result[label]['runs']]:
        fresh.update(db.execute("""SELECT o.target,o.lot_id FROM observations o JOIN attempts a
            ON a.run_id=o.run_id AND a.target=o.target WHERE o.run_id=? AND a.status='ok'""", (rid,)))
        for site, target, lot in db.execute("""SELECT a.site,o.target,o.lot_id FROM observations o JOIN attempts a
            ON a.run_id=o.run_id AND a.target=o.target WHERE o.run_id=? AND a.status='ok'""", (rid,)):
            by_site[site].add((target, lot))
    if result[label]['runs']:
        rid = result[label]['runs'][-1]['id']
        issues.extend(db.execute("""SELECT project,corpus,site,status FROM attempts
            WHERE run_id=? AND status IN ('error','partial_review','empty_unverified','manual_error','auto_review')""", (rid,)))
    db.close()
offers = openpyxl.load_workbook(Path.home() / 'Downloads/offers (10).xlsx', read_only=True, data_only=True)
offer_rows = offers.active.values
offer_head = next(offer_rows)
offer_data = list(offer_rows)
offer_links = {str(r[offer_head.index('Ссылка на объявление')]) for r in offer_data}
offers.close()
print(json.dumps(dict(runs={k: result[k]['runs'] for k in ('main','desktop')},
    sites={k:len(v) for k,v in by_site.items()}, offers_rows=len(offer_data),
    offers_cian_links=sum('cian.ru/' in x for x in offer_links),
    cian_link_overlap=len(offer_links & set(result['cian_workbook']['sources'])),
    fresh_db_pairs=len(fresh), issues=issues, stone=result.get('stone'),
    cian_rows=result['cian_workbook']['rows'],
    cian_flags=result['cian_workbook']['flags'],
    cian_urls=sum(v for k,v in result['cian_workbook']['sources'].items() if 'cian.ru/' in k),
    cian_unique_urls=sum(1 for k in result['cian_workbook']['sources'] if 'cian.ru/' in k)),
    ensure_ascii=True))
