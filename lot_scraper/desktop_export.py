"""Выборочная выгрузка для настольного приложения. История изолирована от общего прогона."""
import argparse
import csv
import datetime as dt
import json
import os
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
DESKTOP_STORE = HERE / 'snapshots' / 'desktop'


def safe_cell(value):
    # Не даём тексту с внешнего сайта стать формулой при открытии CSV в Excel.
    if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@', '\t', '\r')):
        return "'" + value
    return value


def run_summary(store, run_id):
    import sqlite3
    db = sqlite3.connect(f'{store.resolve().as_uri()}/lots.sqlite3?mode=ro', uri=True)
    try:
        rows = db.execute('SELECT target,status,count,detail FROM attempts WHERE run_id=?', (run_id,)).fetchall()
    finally:
        db.close()
    return dict(run_id=run_id, ok=sum(status == 'ok' for _, status, _, _ in rows),
                empty=sum(status == 'ok_empty' for _, status, _, _ in rows),
                lots=sum(count for _, status, count, _ in rows if status == 'ok'),
                review=sum(status not in ('ok', 'ok_empty') for _, status, _, _ in rows),
                retry_keys=[key for key, status, _, _ in rows if status in
                            ('error', 'manual_error', 'partial_review', 'identity_review', 'empty_unverified')],
                errors=[str(json.loads(detail)[-1])[:220] for _, status, _, detail in rows
                        if status == 'error' and json.loads(detail)][:3])


def export_csv(store, run_id, output):
    import sqlite3
    from build_39 import COLS, svod_path
    from core import normalize_sub_id
    from quarter_slice import META

    metadata = {}
    try:
        import openpyxl  # Только чтение существующего свода.
        book = openpyxl.load_workbook(svod_path(), read_only=True, data_only=True)
        try:
            rows = book['Продажа Q3 NEW'].values
            header = next(rows)
            for row in rows:
                if row[0] is not None:
                    metadata.setdefault((int(row[0]), normalize_sub_id(row[1])), dict(zip(header, row)))
        finally:
            book.close()
    except (OSError, KeyError, ValueError):
        print('Метаданные свода недоступны, экспорт продолжен с данными парсера.', flush=True)

    output.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f'{(store / "lots.sqlite3").as_uri()}?mode=ro', uri=True)
    archive_path = HERE / 'snapshots' / 'lots.sqlite3'
    archive = sqlite3.connect(archive_path.as_uri() + '?mode=ro', uri=True) if archive_path.exists() else None
    archived = 0
    extra = ['Цена источника, руб.', 'Терраса', 'Подтверждение террасы', 'Источник террасы', 'Качество выгрузки', 'Примечание']
    try:
        attempts = db.execute('SELECT target,project,corpus,site,status,detail,raw_json FROM attempts WHERE run_id=? ORDER BY target',
                              (run_id,)).fetchall()
        with (output / 'Лоты.csv').open('w', encoding='utf-8-sig', newline='') as f, \
             (output / 'Статусы.csv').open('w', encoding='utf-8-sig', newline='') as g, \
             (output / 'На проверку.csv').open('w', encoding='utf-8-sig', newline='') as h:
            lots_writer = csv.writer(f, delimiter=';')
            status_writer = csv.writer(g, delimiter=';')
            review_writer = csv.writer(h, delimiter=';')
            lots_writer.writerow(COLS + extra)
            review_writer.writerow(COLS + extra)
            status_writer.writerow(['ID проекта', 'SubID корпуса', 'Проект', 'Корпус', 'Статус', 'Лотов', 'Примечание'])
            for key, project, corpus, site, status, detail, raw in attempts:
                pid, sub = key.split('|', 1)
                result = json.loads(raw)
                lots = result.get('lots') or []
                note = ' | '.join(str(x) for x in json.loads(detail))
                archive_note = ''
                if not lots and status in ('error', 'empty_unverified', 'partial_review') and archive:
                    previous = archive.execute('''SELECT a.raw_json,r.started FROM attempts a JOIN runs r ON r.id=a.run_id
                        WHERE a.target=? AND a.site=? AND a.status='ok' AND r.finished IS NOT NULL
                        ORDER BY a.run_id DESC LIMIT 1''', (key, site)).fetchone()
                    if previous:
                        lots = json.loads(previous[0]).get('lots') or []
                        archive_note = f'Архив от {previous[1]}, актуальность не подтверждена'
                        archived += len(lots)
                        note = '; '.join(x for x in (archive_note, note) if x)
                status_writer.writerow(map(safe_cell, [int(pid), sub, project, corpus, status, len(lots), note]))
                meta = metadata.get((int(pid), sub), {})
                static_fields = META + COLS[31:33]
                for lot in lots:
                    data = {k: meta.get(k) for k in static_fields}
                    data.update({'ID проекта': int(pid), 'SubID корпуса': sub, 'ID лота': lot.get('lot_id'),
                                 'Название проекта': project, 'Название корпуса': corpus,
                                 'Здание/блок': lot.get('record_type'), 'Статус': lot.get('status'),
                                 'Площадь лота': lot.get('area'), 'Этаж': lot.get('floor'), 'Отделка': lot.get('finish'),
                                 'Дата': lot.get('collected'), 'Ссылка': lot.get('source'),
                                 'Цена источника, руб.': lot.get('price_total'), 'Терраса': lot.get('terrace'),
                                 'Подтверждение террасы': lot.get('terrace_evidence'),
                                 'Источник террасы': lot.get('terrace_source'), 'Качество выгрузки': archive_note or status,
                                 'Примечание': '; '.join(x for x in (lot.get('flags'), note) if x)})
                    # НДС и схема остаются пустыми без отдельного подтверждения.
                    writer = lots_writer if status == 'ok' and not archive_note else review_writer
                    writer.writerow(safe_cell(data.get(k)) for k in COLS + extra)
    finally:
        db.close()
        if archive:
            archive.close()
    return archived


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('selection', type=Path)
    parser.add_argument('--interactive', action='store_true')
    parser.add_argument('--resume-run', type=int)
    args = parser.parse_args()
    os.environ['OFFICE_SNAPSHOT_STORE'] = str(DESKTOP_STORE)
    os.environ['PYTHONUTF8'] = '1'
    if args.interactive:
        os.environ['OFFICE_INTERACTIVE_BROWSER'] = '1'
        os.environ['OFFICE_BROWSER_ON_TIMEOUT'] = '1'
    import snapshot_history as history
    selected = set(json.loads(args.selection.read_text(encoding='utf-8')))
    known = {history.key(t) for t, _ in history.targets()}
    if not selected or not selected <= known:
        raise ValueError('Выбор пуст или содержит неизвестные ID')
    options = SimpleNamespace(workers=4, timeout=480, include_auto=False, selected_keys=selected,
                              retry_network=True, progress_events=True, site=None, transient_only=False,
                              expected_run_id=args.resume_run)
    if args.resume_run is None:
        run = history.collect(options)
    else:
        history.retry_failed(options)
        run = args.resume_run
    output = DESKTOP_STORE / 'exports' / (dt.datetime.now().strftime('%Y-%m-%d_%H-%M-%S') + f'_run{run}')
    archived = export_csv(DESKTOP_STORE, run, output)
    summary = run_summary(DESKTOP_STORE, run)
    summary['archived'] = archived
    print('RESULT_SUMMARY=' + json.dumps(summary, ensure_ascii=False), flush=True)
    print('EXPORT_DIR=' + str(output), flush=True)


if __name__ == '__main__':
    main()
