"""Local office-lot snapshots and change history. Run with `python snapshot_history.py collect`.

Each adapter is isolated in a timed child process. Raw responses are retained locally.
Only reliable, uniquely identified observations drive change events.
"""
import argparse
import concurrent.futures as futures
from contextlib import contextmanager
import csv
import datetime as dt
import importlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
STORE = Path(os.environ.get('OFFICE_SNAPSHOT_STORE', str(HERE / 'snapshots')))
DB = STORE / 'lots.sqlite3'
MANUAL = {'manual_csv', 'manual_lots', 'sold_out', 'mr_api', 'mr_manual'}


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')


def targets():
    import engine
    import targets as registry
    return [(t, False) for t in engine.T] + [(t, True) for t in registry.RESEARCH_TARGETS]


def key(t):
    return f"{t['project_id']}|{t['sub_id']}"


def collection_group(t):
    site = t['site']
    if site == 'a101':
        return (site, str(t.get('a101_project')))
    if site == 'profitbase':
        return (site, str(t.get('pb_domain')), str(t.get('pb_referer')))
    if site == 'stone':
        # A failed catalogue query must not block unrelated STONE projects.
        if t.get('stone_whole'):
            return (site, 'building', str(t.get('url')))
        return (site, 'catalogue', str(t.get('stone_projects')), str(t.get('stone_direction', '1,4')))
    return (site,)


def run_source_group(source, indices, folder, timeout, retry, source_gate):
    from timeout_policy import process_timeout
    timeout = process_timeout(source[0], timeout)
    if source[0] in ('sminex_cards', 'sminex_tishinskiy'):
        # This source verifies individual public cards from the official sitemap.
        timeout = max(timeout, 180)
    if source[0] == 'sminex_luzhnetskiy':
        # Up to 89 individual cards, fetched with six concurrent requests.
        timeout = max(timeout, 240)
    if source[0] == 'glincom':
        timeout = max(timeout, 240)
    if source[0] == 'profitbase':
        timeout = max(timeout, 180)
    if source[0] in ('stone', 'a101', 'profitbase'):
        with source_gate:
            return run_group(indices, folder, timeout, retry, source[0])
    return run_group(indices, folder, timeout, retry, source[0])


def group_worker(indices, folder):
    # Share the adapters' in-process caches across corpora of the same source.
    import core
    from timeout_policy import request_timeout
    original_get = core.get
    failures = {}
    host_failures = {}
    def bounded_get(url, *args, **kwargs):
        from urllib.parse import parse_qs, urlparse
        host = urlparse(url).hostname
        # Query parameters distinguish pages of the same catalog.
        cache_key = (url, repr(kwargs.get('params')))
        now_mono = time.monotonic()
        if cache_key in failures and now_mono - failures[cache_key][0] < 15:
            raise RuntimeError(failures[cache_key][1])
        count, last_failure = host_failures.get(host, (0, 0))
        if count >= 3 and now_mono - last_failure < 20:
            raise RuntimeError(f'{host}: три сетевых таймаута подряд, пауза перед повторной проверкой')
        if count >= 3:
            host_failures.pop(host, None)
        limit = 30 if os.environ.get('OFFICE_SNAPSHOT_RETRY') else 20
        timeout = kwargs.get('timeout', 25)
        if os.environ.get('OFFICE_SNAPSHOT_SLOW') == '1':
            kwargs['timeout'] = request_timeout(timeout)
        else:
            kwargs['timeout'] = (tuple(min(part, limit) if part is not None else limit for part in timeout)
                                 if isinstance(timeout, tuple) else min(timeout, limit))
        retry = bool(os.environ.get('OFFICE_SNAPSHOT_RETRY'))
        query = parse_qs(urlparse(url).query)
        first_page = query.get('page') == ['1'] or query.get('offset') == ['0']
        kwargs['retries'] = (3 if retry and first_page and
                             os.environ.get('OFFICE_SNAPSHOT_SLOW') == '1' else 2 if retry else 1)
        try:
            response = original_get(url, *args, **kwargs)
            host_failures.pop(host, None)
            return response
        except Exception as exc:
            if any(word in str(exc).casefold() for word in ('timeout', 'connectionerror', 'name resolution')):
                host_failures[host] = (host_failures.get(host, (0, 0))[0] + 1, time.monotonic())
            else:
                failures[cache_key] = (time.monotonic(), str(exc))
            raise
    core.get = bounded_get
    entries = targets()
    folder = Path(folder)
    for index in indices:
        (folder / 'active').write_text(str(index), encoding='ascii')
        t, _ = entries[index]
        try:
            r = importlib.import_module(t['site']).run(t)
            result = dict(lots=r.lots, error=r.error, stale=r.stale, notes=r.notes,
                          complete_empty=getattr(r, 'complete_empty', False))
        except Exception as exc:
            result = dict(lots=[], error=f'{type(exc).__name__}: {exc}', notes=[])
        tmp = folder / f'{index}.tmp'
        tmp.write_text(json.dumps(result, ensure_ascii=False, default=str), encoding='utf-8')
        tmp.replace(folder / f'{index}.json')


def run_group(indices, folder, timeout, retry=False, source=None):
    folder = Path(folder)
    folder.mkdir()
    results = {}
    remaining = list(indices)
    while remaining:
        active = folder / 'active'
        if active.exists():
            active.unlink()
        cmd = [sys.executable, str(Path(__file__).resolve()), '_group', json.dumps(remaining), str(folder)]
        env = os.environ.copy()
        env['OFFICE_SNAPSHOT_ACTIVE'] = '1'
        from timeout_policy import SLOW_SOURCES
        if source in SLOW_SOURCES:
            env['OFFICE_SNAPSHOT_SLOW'] = '1'
        else:
            env.pop('OFFICE_SNAPSHOT_SLOW', None)
        if env.get('OFFICE_INTERACTIVE_BROWSER') == '1':
            env['OFFICE_INTERACTIVE_WAIT_DIR'] = str(folder.resolve())
        if retry:
            env['OFFICE_SNAPSHOT_RETRY'] = '1'
        p = subprocess.Popen(cmd, cwd=HERE, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0))
        current, since = None, time.monotonic()
        while p.poll() is None:
            if env.get('OFFICE_INTERACTIVE_BROWSER') == '1' and any(folder.glob('interactive-*.wait')):
                since = time.monotonic()
            try:
                value = active.read_text(encoding='ascii')
                index = int(value) if value else None
            except (FileNotFoundError, ValueError, PermissionError):
                index = None
            if index != current or (index is not None and (folder / f'{index}.json').exists()):
                current, since = index, time.monotonic()
            if time.monotonic() - since > timeout:
                if os.name == 'nt':
                    subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], capture_output=True, timeout=15)
                else:
                    p.kill()
                p.wait(timeout=15)
                break
            time.sleep(.25)
        for index in remaining:
            output = folder / f'{index}.json'
            if output.exists():
                results[index] = json.loads(output.read_text(encoding='utf-8'))
        remaining = [i for i in remaining if i not in results]
        if remaining and current in remaining:
            results[current] = dict(lots=[], error=f'Процесс остановлен или таймаут {timeout} с', notes=[])
            remaining.remove(current)
        elif remaining:
            results[remaining.pop(0)] = dict(lots=[], error=f'Ошибка процесса {p.returncode}', notes=[])
    return results


def connect(path=DB):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.executescript('''
    PRAGMA journal_mode=WAL;
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, started TEXT NOT NULL, finished TEXT);
    CREATE TABLE IF NOT EXISTS attempts(
      run_id INTEGER REFERENCES runs(id), target TEXT, project TEXT, corpus TEXT, site TEXT,
      status TEXT, count INTEGER, detail TEXT, raw_json TEXT, PRIMARY KEY(run_id,target));
    CREATE TABLE IF NOT EXISTS observations(
      run_id INTEGER REFERENCES runs(id), target TEXT, lot_id TEXT, price REAL, price_m2 REAL,
      area REAL, payload TEXT, PRIMARY KEY(run_id,target,lot_id));
    CREATE TABLE IF NOT EXISTS lot_state(
      target TEXT, lot_id TEXT, price REAL, price_m2 REAL, last_run INTEGER,
      missing INTEGER DEFAULT 0, absent INTEGER DEFAULT 0, PRIMARY KEY(target,lot_id));
    CREATE TABLE IF NOT EXISTS events(
      id INTEGER PRIMARY KEY, run_id INTEGER REFERENCES runs(id), target TEXT, lot_id TEXT,
      kind TEXT, old_price REAL, new_price REAL, old_m2 REAL, new_m2 REAL);
    CREATE TABLE IF NOT EXISTS retry_audit(
      id INTEGER PRIMARY KEY, run_id INTEGER, target TEXT, retried TEXT, previous TEXT);
    CREATE TABLE IF NOT EXISTS target_state(
      target TEXT PRIMARY KEY, last_run INTEGER NOT NULL, site TEXT);
    ''')
    # Older databases have only target and last_run. Keep the last successful
    # adapter alongside the state so IDs from different catalogues never mix.
    if 'site' not in {r[1] for r in db.execute('PRAGMA table_info(target_state)')}:
        db.execute('ALTER TABLE target_state ADD COLUMN site TEXT')
    if 'source_signature' not in {r[1] for r in db.execute('PRAGMA table_info(target_state)')}:
        db.execute('ALTER TABLE target_state ADD COLUMN source_signature TEXT')
    db.execute("""INSERT OR IGNORE INTO target_state(target,last_run,site)
      SELECT a.target,a.run_id,a.site FROM attempts a JOIN
      (SELECT target,MAX(run_id) AS run_id FROM attempts
       WHERE status IN ('ok','ok_empty') GROUP BY target) latest
      ON a.target=latest.target AND a.run_id=latest.run_id""")
    db.execute("""UPDATE target_state SET site=(
      SELECT a.site FROM attempts a WHERE a.target=target_state.target
      AND a.run_id=target_state.last_run AND a.status IN ('ok','ok_empty'))
      WHERE site IS NULL AND last_run<>0""")
    db.commit()
    # Older snapshots may have treated saved MR catalog files or autodetection as live.
    # Keep the raw attempts, but remove their derived observations and events.
    with db:
        rows = db.execute("SELECT run_id,target,site FROM attempts WHERE site IN ('mr_api','mr_manual','auto') AND status NOT IN ('manual','manual_error','auto_review','error')").fetchall()
        for run_id, target, site in rows:
            db.execute('DELETE FROM observations WHERE run_id=? AND target=?', (run_id, target))
            db.execute('DELETE FROM events WHERE run_id=? AND target=?', (run_id, target))
            db.execute('DELETE FROM lot_state WHERE target=?', (target,))
            db.execute('UPDATE attempts SET status=? WHERE run_id=? AND target=?',
                       ('auto_review' if site == 'auto' else 'manual', run_id, target))
    return db


def number(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0:
        return float(v)
    return None


def public_lot_id(value):
    """Reject URLs, control characters and unusually long identifiers from exports."""
    # Published office numbers may include №, compound numbers and dash ranges.
    return bool(re.fullmatch(r'[\w.@ /№+–—-]{1,120}', value or ''))


def identity_issues(ids):
    normalized = [str(i or '').strip().casefold() for i in ids]
    valid = [i for i in normalized if public_lot_id(i)]
    return dict(missing=sum(not i for i in normalized),
                invalid=sum(bool(i) and not public_lot_id(i) for i in normalized),
                duplicates=len(valid) - len(set(valid)))


def record(db, run_id, t, research, result):
    import hashlib
    # A changed catalogue or scope may reuse lot numbers for different offers.
    source_config = {k: v for k, v in t.items() if k not in
                     ('project_id', 'sub_id', 'project', 'corpus', 'developer')}
    signature = hashlib.sha256(json.dumps(source_config, sort_keys=True, ensure_ascii=False,
                                          default=str).encode('utf-8')).hexdigest()
    k = key(t)
    lots = result.get('lots') or []
    eligible = [r for r in lots if str(r.get('status') or '').strip().casefold() == 'в продаже']
    ids = [str(r.get('lot_id') or '').strip().casefold() for r in eligible]
    # These adapters explicitly identify a single whole-building offer per target.
    if (len(eligible) == 1 and not ids[0] and eligible[0].get('record_type') == 'Здание'
            and (t['site'] in ('forma_building', 'fili_centre') or t.get('stone_whole'))):
        ids[0] = '@building'
    detail = list(result.get('notes') or [])
    if result.get('error'):
        status = 'manual_error' if research or t['site'] in MANUAL else 'error'
        detail.append(str(result['error']))
    elif research or t['site'] in MANUAL or result.get('stale'):
        status = 'manual'
    elif t['site'] == 'auto':
        status = 'auto_review'
    elif any('выгрузка неполная' in str(n).casefold() or 'сайт заявил' in str(n).casefold()
             for n in detail):
        status = 'partial_review'
    elif not eligible and result.get('complete_empty'):
        status = 'ok_empty'
    elif not eligible:
        status = 'empty_unverified'
    elif any(not public_lot_id(identity) for identity in ids) or len(ids) != len(set(ids)):
        status = 'identity_review'
        detail.append('Проверка ID: ' + json.dumps(identity_issues(ids), ensure_ascii=False))
    else:
        status = 'ok'
    prior_target = db.execute('SELECT last_run,site,source_signature FROM target_state WHERE target=?', (k,)).fetchone()
    same_source = bool(prior_target and prior_target[1] == t['site'] and
                       prior_target[2] in (None, signature))
    prev = db.execute('SELECT COUNT(*) FROM lot_state WHERE target=? AND absent=0', (k,)).fetchone()[0]
    if status == 'ok' and same_source and prev >= 5 and len(ids) < prev * .5:
        status = 'partial_review'
        detail.append(f'Резкое падение числа лотов {prev} → {len(ids)}')
    if status in ('ok', 'ok_empty') and prior_target and not same_source:
        detail.append('Смена или неизвестный источник: новый базовый снимок')
    db.execute('INSERT INTO attempts VALUES(?,?,?,?,?,?,?,?,?)',
               (run_id, k, t['project'], t['corpus'], t['site'], status, len(lots),
                json.dumps(detail, ensure_ascii=False, default=str), json.dumps(result, ensure_ascii=False, default=str)))
    if status not in ('ok', 'ok_empty'):
        return status
    was_observed = same_source
    if not same_source:
        # Old observations and events remain in the audit history. Only the
        # current comparison state is replaced after a successful collection.
        db.execute('DELETE FROM lot_state WHERE target=?', (k,))
    db.execute('INSERT OR REPLACE INTO target_state(target,last_run,site,source_signature) VALUES(?,?,?,?)',
               (k, run_id, t['site'], signature))
    old = {row[0]: row[1:] for row in db.execute(
        'SELECT lot_id,price,price_m2,missing,absent FROM lot_state WHERE target=?', (k,))}
    def event(identity, kind, before, price, ppm):
        db.execute('INSERT INTO events(run_id,target,lot_id,kind,old_price,new_price,old_m2,new_m2) VALUES(?,?,?,?,?,?,?,?)',
                   (run_id, k, identity, kind, before[0] if before else None, price,
                    before[1] if before else None, ppm))
    for identity, lot in zip(ids, eligible):
        price, ppm = number(lot.get('price_total')), number(lot.get('price_m2'))
        db.execute('INSERT INTO observations VALUES(?,?,?,?,?,?,?)',
                   (run_id, k, identity, price, ppm, number(lot.get('area')), json.dumps(lot, ensure_ascii=False, default=str)))
        before = old.get(identity)
        if not before:
            event(identity, 'new' if old or was_observed else 'baseline', None, price, ppm)
        elif before[3]:
            event(identity, 'reappeared', before, price, ppm)
        if before and ((price is not None and before[0] is not None and price != before[0]) or
                       (ppm is not None and before[1] is not None and ppm != before[1])):
            event(identity, 'price_changed', before, price, ppm)
        db.execute('''INSERT INTO lot_state VALUES(?,?,?,?,?,0,0)
          ON CONFLICT(target,lot_id) DO UPDATE SET price=COALESCE(excluded.price,lot_state.price),
          price_m2=COALESCE(excluded.price_m2,lot_state.price_m2),
          last_run=excluded.last_run,missing=0,absent=0''', (k, identity, price, ppm, run_id))
    seen = set(ids)
    for identity, before in old.items():
        if identity in seen or before[3]:
            continue
        missing = before[2] + 1
        absent = int(missing >= 2)
        db.execute('UPDATE lot_state SET missing=?,absent=? WHERE target=? AND lot_id=?', (missing, absent, k, identity))
        if absent:
            event(identity, 'not_seen_twice', before, None, None)
    return status


@contextmanager
def collection_lock():
    STORE.mkdir(parents=True, exist_ok=True)
    with (STORE / 'collect.lock').open('a+b') as handle:
        handle.seek(0)
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == 'nt':
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def collect(args):
    with collection_lock():
        return collect_locked(args)


def progress_event(args, done, total, target, status):
    if getattr(args, 'progress_events', False):
        print('PROGRESS=' + json.dumps(dict(done=done, total=total, target=target, status=status),
                                       ensure_ascii=False), flush=True)


def collect_locked(args):
    from collections import Counter, defaultdict
    from threading import BoundedSemaphore
    entries = targets()
    db = connect()
    run_id = db.execute('INSERT INTO runs(started) VALUES(?)', (now(),)).lastrowid
    db.commit()
    counts = Counter()
    groups = defaultdict(list)
    selected = getattr(args, 'selected_keys', None)
    total = sum(selected is None or key(t) in selected for t, _ in entries)
    for i, (target, research) in enumerate(entries):
        if selected is not None and key(target) not in selected:
            continue
        if target['site'] == 'auto' and not getattr(args, 'include_auto', False):
            # Auto-detection never produces trusted history. Keep its target
            # visible without starting a potentially long browser process.
            status = record(db, run_id, target, research,
                            dict(lots=[], notes=['Автоопределение пропущено до ручной проверки']))
            counts[status] += 1
            db.commit()
            progress_event(args, sum(counts.values()), total, key(target), status)
            continue
        groups[collection_group(target)].append(i)
    stone_gate = BoundedSemaphore(2)
    with tempfile.TemporaryDirectory(prefix='office-snap-', dir=STORE) as temp:
        with futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            jobs = {pool.submit(run_source_group, source, indices, Path(temp) / str(n), args.timeout,
                                getattr(args, 'retry_network', False), stone_gate): indices
                    for n, (source, indices) in enumerate(sorted(groups.items(), key=lambda item: item[0][0] == 'stone'))}
            for job in futures.as_completed(jobs):
                try:
                    results = job.result()
                except Exception as exc:
                    results = {i: dict(lots=[], error=f'{type(exc).__name__}: {exc}', notes=[]) for i in jobs[job]}
                for i in jobs[job]:
                    t, research = entries[i]
                    result = results[i]
                    status = record(db, run_id, t, research, result)
                    db.commit()
                    counts[status] += 1
                    progress_event(args, sum(counts.values()), total, key(t), status)
                    print(key(t), t['project'], status, len(result.get('lots') or []), flush=True)
    db.execute('UPDATE runs SET finished=? WHERE id=?', (now(), run_id))
    db.commit()
    db.close()
    print('Run', run_id, dict(counts))
    return run_id


def failure_reason(detail):
    text = (detail or '').casefold()
    if 'sminex: карта сайта закрыта защитной страницей' in text:
        return 'site_protection'
    if any(s in text for s in ('timeout', 'timed out', 'timed_out', 'таймаут')):
        return 'timeout'
    if any(s in text for s in ('connectionerror', 'name resolution', 'connection refused', 'net::err_')):
        return 'connection'
    if re.search(r'\bhttp\s*[45]\d\d\b', text):
        return 'http'
    return 'other'


def retryable_error(detail):
    reason = failure_reason(detail)
    if reason in ('timeout', 'connection'):
        return True
    return bool(re.search(r'\bhttp\s*(?:429|5\d\d)\b', (detail or '').casefold()))


def report():
    db = connect()
    run = db.execute('SELECT id,started,finished FROM runs ORDER BY id DESC LIMIT 1').fetchone()
    if not run:
        print('Снимков пока нет')
        return
    print('Последний запуск', run)
    for row in db.execute('SELECT status,COUNT(*),SUM(count) FROM attempts WHERE run_id=? GROUP BY status', (run[0],)):
        print(*row)
    from collections import Counter
    reasons = Counter(failure_reason(detail) for (detail,) in db.execute(
        "SELECT detail FROM attempts WHERE run_id=? AND status='error'", (run[0],)))
    print('Причины ошибок', dict(reasons))
    path = STORE / 'latest_attempts.csv'
    labels = {'ok': 'Свежая выгрузка', 'ok_empty': 'Подтверждённое отсутствие',
              'error': 'Ошибка', 'manual': 'Ручной или сохранённый источник',
              'manual_error': 'Ошибка ручного источника',
              'empty_unverified': 'Пусто, требуется проверка', 'identity_review': 'Проверить ID лотов',
              'partial_review': 'Проверить полноту', 'auto_review': 'Проверить автоопределение'}
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f, delimiter=';')
        w.writerow(['ID проекта', 'SubID корпуса', 'Проект', 'Корпус', 'Парсер', 'Статус', 'Лотов', 'Подробности'])
        for target, project, corpus, site, status, count, detail in db.execute(
                'SELECT target,project,corpus,site,status,count,detail FROM attempts WHERE run_id=? ORDER BY status,project', (run[0],)):
            project_id, sub_id = target.split('|', 1)
            w.writerow([project_id, sub_id, project, corpus, site, labels.get(status, status), count, detail])
    print('Отчёт', path)
    db.close()


def reconcile_cached(db, run_id, entries):
    indices = {key(t): i for i, (t, _) in enumerate(entries)}
    rows = db.execute("""SELECT target,raw_json,site,status FROM attempts WHERE run_id=?
                         AND site IN ('forma_building','fili_centre') AND status IN ('identity_review','error')""", (run_id,)).fetchall()
    for target, raw, site, status in rows:
        if target not in indices:
            continue
        if status == 'error':
            prior = db.execute('SELECT previous FROM retry_audit WHERE run_id=? AND target=? ORDER BY id DESC LIMIT 1',
                               (run_id, target)).fetchone()
            if not prior:
                continue
            old_raw, old_status = json.loads(prior[0])
            if old_status != 'identity_review':
                continue
            raw = old_raw
        result = json.loads(raw)
        if len(result.get('lots') or []) != 1 or result['lots'][0].get('record_type') != 'Здание' or result.get('error'):
            continue
        t, research = entries[indices[target]]
        with db:
            db.execute('DELETE FROM attempts WHERE run_id=? AND target=?', (run_id, target))
            record(db, run_id, t, research, result)


def preserve_previous_attempt(raw, status, result):
    """Не заменяем полезную частичную выдачу более короткой повторной попыткой."""
    if result.get('complete_empty'):
        return False
    if not result.get('error') and 'Использован официальный список Переделкино' in (result.get('notes') or []):
        return False
    previous = json.loads(raw) if isinstance(raw, str) else raw
    if status != 'partial_review' and not (status == 'error' and result.get('error')):
        return False
    return len(result.get('lots') or []) < len((previous or {}).get('lots') or [])


def retry_failed(args):
    from collections import defaultdict
    from threading import BoundedSemaphore
    with collection_lock():
        db = connect()
        run = db.execute('SELECT id,finished FROM runs ORDER BY id DESC LIMIT 1').fetchone()
        if not run or not run[1]:
            raise RuntimeError('Нет завершённого прогона для повторной проверки')
        expected_run = getattr(args, 'expected_run_id', None)
        if expected_run is not None and run[0] != expected_run:
            db.close()
            raise RuntimeError('После этого запуска появился новый прогон. Откройте последнюю выгрузку.')
        entries = targets()
        indices = {key(t): i for i, (t, _) in enumerate(entries)}
        reconcile_cached(db, run[0], entries)
        failed = db.execute("""SELECT target,raw_json,status,detail FROM attempts WHERE run_id=?
                              AND status IN ('error','manual_error','identity_review','partial_review','empty_unverified','auto_review')""",
                            (run[0],)).fetchall()
        groups = defaultdict(list)
        previous = {}
        for target, raw, status, detail in failed:
            if getattr(args, 'selected_keys', None) is not None and target not in args.selected_keys:
                continue
            if getattr(args, 'transient_only', False) and (status != 'error' or not retryable_error(detail)):
                continue
            if target not in indices:
                continue
            i = indices[target]
            if status == 'manual_error' and entries[i][0]['site'] in MANUAL:
                continue
            if entries[i][0]['site'] == 'auto' and not getattr(args, 'include_auto', False):
                continue
            if status == 'auto_review' and not getattr(args, 'include_auto', False):
                continue
            if args.site and entries[i][0]['site'] not in args.site:
                continue
            groups[collection_group(entries[i][0])].append(i)
            previous[i] = (raw, status)
        stone_gate = BoundedSemaphore(2)
        done = 0
        total = len(previous)
        with tempfile.TemporaryDirectory(prefix='office-retry-', dir=STORE) as temp:
            with futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
                jobs = {pool.submit(run_source_group, source, group, Path(temp) / str(n), args.timeout, True, stone_gate): group
                        for n, (source, group) in enumerate(sorted(groups.items(), key=lambda item: item[0][0] == 'stone'))}
                for job in futures.as_completed(jobs):
                    try:
                        results = job.result()
                    except Exception as exc:
                        results = {i: dict(lots=[], error=str(exc), notes=[]) for i in jobs[job]}
                    for i in jobs[job]:
                        t, research = entries[i]
                        k = key(t)
                        with db:
                            db.execute('INSERT INTO retry_audit(run_id,target,retried,previous) VALUES(?,?,?,?)',
                                       (run[0], k, now(), json.dumps(previous[i], ensure_ascii=False)))
                            # Preserve a useful review result if a retry fails.
                            if previous[i][1] != 'error' and results[i].get('error'):
                                done += 1
                                progress_event(args, done, total, k, previous[i][1])
                                continue
                            old_result, old_status = previous[i]
                            if preserve_previous_attempt(old_result, old_status, results[i]):
                                done += 1
                                progress_event(args, done, total, k, old_status)
                                continue
                            db.execute('DELETE FROM attempts WHERE run_id=? AND target=?', (run[0], k))
                            status = record(db, run[0], t, research, results[i])
                        done += 1
                        progress_event(args, done, total, k, status)
                        print(k, t['project'], status, flush=True)
        db.close()
    report()


def export_history():
    db = connect()
    exports = {
        'lot_events.csv': (
            ['Время UTC', 'Проект', 'Корпус', 'ID корпуса', 'ID лота', 'Событие', 'Старая цена', 'Новая цена', 'Старая цена м²', 'Новая цена м²'],
            '''SELECT r.started,a.project,a.corpus,e.target,e.lot_id,e.kind,e.old_price,e.new_price,e.old_m2,e.new_m2
               FROM events e JOIN runs r ON r.id=e.run_id JOIN attempts a ON a.run_id=e.run_id AND a.target=e.target
               ORDER BY e.id'''),
        'lot_prices.csv': (
            ['Время UTC', 'Проект', 'Корпус', 'ID корпуса', 'ID лота', 'Цена', 'Цена м²', 'Площадь'],
            '''SELECT r.started,a.project,a.corpus,o.target,o.lot_id,o.price,o.price_m2,o.area
               FROM observations o JOIN runs r ON r.id=o.run_id
               JOIN attempts a ON a.run_id=o.run_id AND a.target=o.target ORDER BY o.run_id,o.target,o.lot_id'''),
    }
    for filename, (header, query) in exports.items():
        path = STORE / filename
        with path.open('w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(header)
            writer.writerows(db.execute(query))
        print('Экспорт', path)
    db.close()


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '_group':
        group_worker(json.loads(sys.argv[2]), sys.argv[3])
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument('action', choices=['collect', 'retry', 'reconcile', 'report', 'export'])
        parser.add_argument('--workers', type=int, default=6)
        parser.add_argument('--timeout', type=int, default=90)
        parser.add_argument('--site', action='append', help='Ограничить повторную проверку указанным парсером')
        parser.add_argument('--transient-only', action='store_true',
                            help='Повторить только временные сетевые ошибки')
        parser.add_argument('--include-auto', action='store_true',
                            help='Запустить автоопределение для ручной проверки (результат не попадает в историю)')
        parser.add_argument('--interactive', action='store_true',
                            help='Открывать Chrome для ручной проверки доступа')
        args = parser.parse_args()
        if args.interactive:
            os.environ['OFFICE_INTERACTIVE_BROWSER'] = '1'
        if args.workers < 1 or args.timeout < 1:
            parser.error('workers и timeout должны быть положительными')
        if args.action in ('collect', 'retry', 'export'):
            from broker_recovery import remind_official_sources
            remind_official_sources()
        if args.action == 'collect':
            collect(args)
            report()
        elif args.action == 'retry':
            retry_failed(args)
        elif args.action == 'reconcile':
            with collection_lock():
                db = connect()
                row = db.execute('SELECT id FROM runs WHERE finished IS NOT NULL ORDER BY id DESC LIMIT 1').fetchone()
                if row:
                    reconcile_cached(db, row[0], targets())
                db.close()
            report()
        elif args.action == 'export':
            export_history()
        else:
            report()
