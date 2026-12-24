"""Transfer only trusted, public lot history between ephemeral GitHub runners."""
import argparse
import collections
import datetime
import json
import math
import os
import re
import sqlite3
from pathlib import Path

import snapshot_history as history
import analytics_series

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'data' / 'lot_history'
STATE_FIELDS = ('target', 'lot_id', 'price', 'price_m2', 'missing', 'absent')
STATUSES = {'ok', 'ok_empty', 'error', 'manual', 'manual_error', 'auto_review', 'empty_unverified',
            'identity_review', 'partial_review'}


class InsufficientCoverage(ValueError):
    """Collection completed but is unsafe to publish as lot history."""


def coverage(counts, total, manifest):
    reliable = sum(counts.get(s, 0) for s in ('ok', 'ok_empty'))
    previous_counts = (manifest.get('last_run') or {}).get('counts', {})
    previous_reliable = sum(previous_counts.get(s, 0) for s in ('ok', 'ok_empty'))
    automatic = total - counts.get('manual', 0) - counts.get('manual_error', 0)
    required = max(min(3, automatic), math.ceil(automatic * .8), math.ceil(previous_reliable * .8))
    return dict(reliable=reliable, total=total, required=required,
                publishable=bool(automatic and reliable >= required))


def public_label(value):
    # Registry labels only. Never export raw adapter notes or URLs.
    value = str(value or '')
    return value if len(value) <= 160 and '://' not in value and re.fullmatch(r'[\w .()/|№—–:«»„“”-]+', value) else ''


def public_time(value):
    try:
        return datetime.datetime.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise ValueError('Invalid collection timestamp') from None


def public_details(lot):
    """Export only bounded, non-sensitive fields from a trusted observation."""
    floor = lot.get('floor')
    if isinstance(floor, float) and math.isfinite(floor) and floor.is_integer():
        floor = int(floor)
    if isinstance(floor, bool) or not re.fullmatch(r'-?\d{1,3}(?:\s*[-–]\s*\d{1,3})?', str(floor)):
        floor = None
    finish = lot.get('finish')
    if finish not in ('Без отделки', 'Предчистовая', 'Готовая отделка'):
        finish = None
    scope = lot.get('finish_scope') if finish else None
    if scope not in ('lot', 'building', 'project'):
        scope = None
    terrace = lot.get('terrace')
    if terrace != 'да':
        terrace = history.number(terrace)
        if terrace is not None and (not math.isfinite(terrace) or terrace <= 0):
            terrace = None
    return dict(floor=floor, finish=finish, finish_scope=scope, terrace=terrace)


def read_health(public=PUBLIC):
    manifest = read(public / 'index.json', {'version': 1, 'last_run': None})
    if manifest.get('version') != 1:
        raise ValueError('Unsupported history version')
    uri = history.DB.resolve().as_uri() + '?mode=ro'
    db = sqlite3.connect(uri, uri=True)
    try:
        run = db.execute('SELECT id,started,finished FROM runs ORDER BY id DESC LIMIT 1').fetchone()
        if not run or not run[2]:
            raise ValueError('A completed collection is required')
        targets = []
        for target, project, corpus, site, status, count, detail, raw in db.execute(
                'SELECT target,project,corpus,site,status,count,detail,raw_json FROM attempts WHERE run_id=? ORDER BY target',
                (run[0],)):
            issues = None
            if status == 'identity_review':
                lots = json.loads(raw or '{}').get('lots') or []
                issues = history.identity_issues([r.get('lot_id') for r in lots
                         if str(r.get('status') or '').strip().casefold() == 'в продаже'])
            targets.append(dict(target=public_label(target), project=public_label(project),
                                corpus=public_label(corpus), site=public_label(site),
                                status=status if status in STATUSES else 'unknown',
                                count=max(0, int(count or 0)),
                                reason=history.failure_reason(detail) if status in ('error', 'manual_error') else None,
                                identity_issues=issues))
        counts = dict(collections.Counter(t['status'] for t in targets))
        return dict(version=1, started=public_time(run[1]), finished=public_time(run[2]),
                    counts=counts, coverage=coverage(counts, len(targets), manifest),
                    published=False, targets=targets)
    finally:
        db.close()


def publish_with_health(run_key, health_output, public=PUBLIC):
    health = read_health(public)
    try:
        publish(run_key, public)
    except InsufficientCoverage as exc:
        print(str(exc))
    else:
        health['published'] = True
    write(health_output, health)


def read(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n',
                   encoding='utf-8')
    os.replace(tmp, path)


def source_name(value):
    """Accept adapter module names only in the public state."""
    return value if isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.]{1,100}', value) else None


def state_sources(public, state):
    """Recover successful adapter names for legacy v1 states when possible."""
    sources = {}
    runs = []
    for path in (public / 'runs').glob('*.json'):
        runs.extend(read(path, []))
    for run in sorted(runs, key=lambda r: (r.get('started') or '', r.get('key') or '')):
        for attempt in run.get('attempts') or []:
            if attempt.get('status') in ('ok', 'ok_empty'):
                sources[attempt.get('target')] = source_name(attempt.get('site'))
    # Explicit state metadata is authoritative, including an unknown source.
    for target, site in (state.get('target_sources') or {}).items():
        sources[target] = source_name(site)
    return sources


def corrected_seed_lots(lots, corrections):
    """Drop a verified truncated duplicate only when both records match its evidence."""
    by_key = {(r.get('target'), r.get('lot_id')): r for r in lots}
    duplicates = set()
    for correction in corrections:
        target = correction.get('target')
        old_key, new_key = (target, correction.get('old_id')), (target, correction.get('new_id'))
        if old_key == new_key or old_key not in by_key or new_key not in by_key:
            continue
        old, new = by_key[old_key], by_key[new_key]
        if (old.get('absent') and correction.get('area') is not None
                and correction.get('price') is not None
                and all(r.get('area') == correction['area'] and r.get('price') == correction['price']
                        for r in (old, new)) and not new.get('absent')):
            duplicates.add(old_key)
    return [r for r in lots if (r.get('target'), r.get('lot_id')) not in duplicates]


def seed(public=PUBLIC):
    state = read(public / 'state.json', {'version': 1, 'lots': []})
    if state.get('version') != 1:
        raise ValueError('Unsupported history version')
    db = history.connect()
    try:
        if any(db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0]
               for table in ('runs', 'lot_state', 'target_state')):
            raise ValueError('Snapshot database must be empty before seeding')
        with db:
            db.executemany('INSERT INTO lot_state(target,lot_id,price,price_m2,last_run,missing,absent) '
                           'VALUES(?,?,?,?,0,?,?)',
                           [tuple(lot.get(k) for k in STATE_FIELDS) for lot in corrected_seed_lots(
                               state['lots'], read(public / 'identity_corrections.json', []))])
            targets = state.get('successful_targets', sorted({r['target'] for r in state['lots']}))
            sources = state_sources(public, state)
            db.executemany('INSERT OR IGNORE INTO target_state(target,last_run,site) VALUES(?,0,?)',
                           [(t, sources.get(t)) for t in targets])
            for target, signature in (state.get('source_signatures') or {}).items():
                if target in targets and isinstance(signature, str) and re.fullmatch(r'[0-9a-f]{64}', signature):
                    db.execute('UPDATE target_state SET source_signature=? WHERE target=?', (signature, target))
    finally:
        db.close()


def publish(run_key, public=PUBLIC):
    if not run_key:
        raise ValueError('A unique run key is required')
    manifest = read(public / 'index.json', {'version': 1, 'months': [], 'last_run': None})
    if manifest.get('version') != 1:
        raise ValueError('Unsupported history version')
    if manifest.get('last_run', {}) and manifest['last_run']['key'] == run_key:
        raise ValueError('This run has already been published')
    db = history.connect()
    try:
        run = db.execute('SELECT id,started,finished FROM runs ORDER BY id DESC LIMIT 1').fetchone()
        if not run or not run[2]:
            raise ValueError('A completed collection is required')
        run_id, started, finished = run
        attempts = [dict(target=t, project=p, corpus=c, site=s, status=status, count=n)
                    for t, p, c, s, status, n in db.execute(
                        'SELECT target,project,corpus,site,status,count FROM attempts WHERE run_id=? ORDER BY target',
                        (run_id,))]
        counts = dict(collections.Counter(a['status'] for a in attempts))
        check = coverage(counts, len(attempts), manifest)
        reliable = check['reliable']
        if not check['publishable']:
            raise InsufficientCoverage(f"Insufficient reliable coverage: {reliable}/{len(attempts)}, required {check['required']}")
        previous = read(public / 'state.json', {'lots': []})
        old = {(r['target'], r['lot_id']): r for r in previous['lots']}
        observed = {(t, lot): (area, started, public_details(json.loads(payload)))
                    for t, lot, area, payload in db.execute(
                        'SELECT target,lot_id,area,payload FROM observations WHERE run_id=?', (run_id,))}
        lots = []
        for target, lot, price, ppm, missing, absent in db.execute(
                'SELECT target,lot_id,price,price_m2,missing,absent FROM lot_state ORDER BY target,lot_id'):
            if not history.public_lot_id(lot):
                raise ValueError('Unsafe lot identifier in state')
            prior = old.get((target, lot), {})
            area, seen, details = observed.get((target, lot),
                (prior.get('area'), prior.get('last_seen'), public_details(prior.get('details') or {})))
            lots.append(dict(target=target, lot_id=lot, price=price, price_m2=ppm, missing=missing,
                             absent=absent, area=area, last_seen=seen, details=details))
        events = [dict(run=run_key, time=started, target=t, lot_id=l, kind=k,
                       old_price=op, new_price=np, old_m2=om, new_m2=nm)
                  for t, l, k, op, np, om, nm in db.execute(
                      'SELECT target,lot_id,kind,old_price,new_price,old_m2,new_m2 '
                      'FROM events WHERE run_id=? ORDER BY id', (run_id,))]
        if any(not history.public_lot_id(e['lot_id']) for e in events):
            raise ValueError('Unsafe lot identifier in events')
        successful_targets = [r[0] for r in db.execute('SELECT target FROM target_state ORDER BY target')]
        target_sources = {target: source_name(site) for target, site in
                          db.execute('SELECT target,site FROM target_state ORDER BY target')}
        source_signatures = {target: signature for target, signature in
                             db.execute('SELECT target,source_signature FROM target_state WHERE source_signature IS NOT NULL')}
        month = started[:7]
        event_path, run_path = public / 'events' / (month + '.json'), public / 'runs' / (month + '.json')
        month_events, month_runs = read(event_path, []), read(run_path, [])
        if any(r['key'] == run_key for r in month_runs):
            raise ValueError('This run has already been published')
        summary = dict(key=run_key, started=started, finished=finished, counts=counts,
                       coverage=dict(reliable=reliable, total=len(attempts)), attempts=attempts)
        analytics_series.export_run(db, run_id, public / 'series')
        manifest['last_run'] = {k: v for k, v in summary.items() if k != 'attempts'}
        manifest['months'] = sorted(set(manifest['months']) | {month}, reverse=True)
        write(event_path, month_events + events)
        write(run_path, month_runs + [summary])
        write(public / 'state.json', {'version': 1, 'lots': lots, 'successful_targets': successful_targets,
                                      'target_sources': target_sources, 'source_signatures': source_signatures})
        write(public / 'index.json', manifest)
        print('Published', run_key, 'targets', counts, 'lots', len(lots), 'events', len(events))
    finally:
        db.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['seed', 'publish'])
    parser.add_argument('--run-key')
    parser.add_argument('--health-output', type=Path, help='Write sanitized health even when coverage is insufficient')
    args = parser.parse_args()
    if args.action == 'seed':
        seed()
    elif args.health_output:
        publish_with_health(args.run_key, args.health_output)
    else:
        publish(args.run_key)
