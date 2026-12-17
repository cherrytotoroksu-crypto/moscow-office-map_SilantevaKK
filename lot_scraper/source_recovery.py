"""Transfer verified public selections between jobs in the same workflow."""
import argparse
import concurrent.futures as futures
from collections import defaultdict
import json
from pathlib import Path
import tempfile

import snapshot_history as history
from core import FIELDS

RECOVERY_SITES = {'stone', 'upside_business', 'glincom'}


def export(path):
    entries = history.targets()
    groups = defaultdict(list)
    for i, (target, _) in enumerate(entries):
        if target['site'] in RECOVERY_SITES:
            groups[history.collection_group(target)].append(i)
    output = {}
    with tempfile.TemporaryDirectory(prefix='stone-recovery-') as tmp:
        with futures.ThreadPoolExecutor(max_workers=2) as pool:
            jobs = {pool.submit(history.run_group, group, Path(tmp) / str(n),
                                240 if entries[group[0]][0]['site'] == 'glincom' else 90): group
                    for n, group in enumerate(groups.values())}
            for job in futures.as_completed(jobs):
                try:
                    results = job.result()
                except Exception:
                    continue
                for i, result in results.items():
                    if result.get('error') or result.get('stale'):
                        continue
                    notes = result.get('notes') or []
                    if any('выгрузка неполная' in str(n).casefold() or 'сайт заявил' in str(n).casefold() for n in notes):
                        continue
                    lots = result.get('lots') or []
                    if not lots and not result.get('complete_empty'):
                        continue
                    target = entries[i][0]
                    output[history.key(target)] = dict(
                        lots=[{k: row.get(k) for k in FIELDS} for row in lots],
                        complete_empty=bool(result.get('complete_empty')))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(output, ensure_ascii=False), encoding='utf-8')
    print('Source recovery exported', len(output), 'targets')


def merge(path):
    data = json.loads(path.read_text(encoding='utf-8'))
    entries = {history.key(t): (t, research) for t, research in history.targets() if t['site'] in RECOVERY_SITES}
    with history.collection_lock():
        db = history.connect()
        try:
            run = db.execute('SELECT id,finished FROM runs ORDER BY id DESC LIMIT 1').fetchone()
            if not run or not run[1]:
                raise RuntimeError('A completed collection is required')
            recovered = 0
            for key, result in data.items():
                if key not in entries or not isinstance(result, dict):
                    continue
                old = db.execute('SELECT status,raw_json,detail FROM attempts WHERE run_id=? AND target=?',
                                 (run[0], key)).fetchone()
                if not old or old[0] not in ('error', 'empty_unverified', 'partial_review', 'identity_review'):
                    continue
                target, research = entries[key]
                db.execute('SAVEPOINT recovery')
                db.execute('DELETE FROM attempts WHERE run_id=? AND target=?', (run[0], key))
                status = history.record(db, run[0], target, research, result)
                if status not in ('ok', 'ok_empty'):
                    db.execute('ROLLBACK TO recovery')
                else:
                    db.execute('INSERT INTO retry_audit(run_id,target,retried,previous) VALUES(?,?,?,?)',
                               (run[0], key, history.now(), json.dumps(old, ensure_ascii=False)))
                    recovered += 1
                db.execute('RELEASE recovery')
            db.commit()
            print('Source recovery merged', recovered, 'targets')
        finally:
            db.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['export', 'merge'])
    parser.add_argument('path', type=Path)
    args = parser.parse_args()
    (export if args.action == 'export' else merge)(args.path)
