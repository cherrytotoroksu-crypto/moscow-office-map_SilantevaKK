"""Статусы последней выгрузки для настольного приложения."""
import csv
import datetime as dt
import json
from pathlib import Path
import sqlite3


def load_statuses(root):
    root = Path(root)
    result = {}

    def put(key, stamp, status, count):
        try:
            when = dt.datetime.fromisoformat(stamp).astimezone()
        except (ValueError, TypeError):
            return
        if key in result and result[key][0] >= when:
            return
        color = ('green' if status in ('ok', 'ok_empty') else
                 'red' if status == 'error' else 'yellow')
        label = ('Готово' if status == 'ok' else 'Подтверждено 0' if status == 'ok_empty'
                 else 'Ошибка' if color == 'red' else 'Проверить')
        result[key] = (when, color, f'{label} · {count} · {when:%d.%m %H:%M}')

    for dbfile in (root / 'lots.sqlite3', root / 'desktop/lots.sqlite3'):
        if not dbfile.exists():
            continue
        db = sqlite3.connect(dbfile.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            for key, stamp, status, count in db.execute("""SELECT a.target,r.started,a.status,a.count
                    FROM attempts a JOIN runs r ON r.id=a.run_id
                    WHERE r.finished IS NOT NULL ORDER BY r.started"""):
                put(key, stamp, status, count or 0)
        finally:
            db.close()
    for folder in (root / 'desktop/exports').glob('*_STONE_*'):
        try:
            from targets import T
            stone_keys = [f"{t['project_id']}|{t['sub_id']}" for t in T if t['site'] == 'stone']
            status = json.loads(next(folder.glob('*.json')).read_text(encoding='utf-8'))
            if not status.get('complete'):
                for key in stone_keys:
                    put(key, status['captured_at'], 'error', status.get('received') or 0)
                continue
            file = next(folder.glob('*сопоставлено.csv'), None)
            if file is None:
                file = next(folder.glob('*.csv'))
            counts = {}
            with file.open(encoding='utf-8-sig', newline='') as stream:
                for row in csv.DictReader(stream, delimiter=';'):
                    pid, sub = row.get('ID проекта'), row.get('SubID корпуса')
                    if pid and sub:
                        key = f'{pid}|{sub}'
                        counts[key] = counts.get(key, 0) + 1
            for key, count in counts.items():
                put(key, status['captured_at'], 'ok', count)
            for key in set(stone_keys) - counts.keys():
                put(key, status['captured_at'], 'empty_unverified', 0)
        except (OSError, ValueError, KeyError, StopIteration):
            continue
    return result
