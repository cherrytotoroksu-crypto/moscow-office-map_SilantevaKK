"""Выгрузка общего каталога STONE через видимый Chrome."""
import csv
import datetime as dt
import json
from pathlib import Path
import time
import uuid

from playwright.sync_api import sync_playwright
from sites.stone import _housing_key, _terrace_fields, _finish_fields
from targets import T
from desktop_export import safe_cell, DESKTOP_STORE

CATALOG = 'https://stone.ru/catalog/offices'


def matching_targets():
    targets = {}
    for t in T:
        if t['site'] != 'stone' or t.get('stone_project_scan'):
            continue
        for pid in str(t.get('stone_projects', '')).split(','):
            housing = _housing_key(t.get('stone_housing'))
            targets.setdefault((pid.strip(), housing), []).append(t)
    # В общем каталоге здание J опубликовано под ID квартала.
    for t in T:
        if t['site'] == 'stone' and t['project_id'] == 200 and t.get('stone_whole') == 'J':
            targets[('16', 'j')] = [t]
    return targets


def main():
    folder = DESKTOP_STORE / 'exports' / (dt.datetime.now().strftime('%Y-%m-%d_%H-%M-%S') + '_STONE_' + uuid.uuid4().hex[:6])
    folder.mkdir(parents=True)
    print('EXPORT_DIR=' + str(folder), flush=True)
    targets = matching_targets()
    fields = ['ID проекта', 'SubID корпуса', 'Проект', 'Корпус', 'ID STONE проекта',
              'Корпус STONE', 'ID лота', 'Номер', 'Тип', 'Площадь', 'Этаж', 'Цена',
              'Цена за м²', 'Отделка', 'Подтверждение отделки', 'Терраса',
              'Подтверждение террасы', 'Сопоставление']
    seen = set()
    expected = None
    error = None
    try:
        with (folder / 'Лоты STONE.csv').open('w', encoding='utf-8-sig', newline='') as stream:
            writer = csv.writer(stream, delimiter=';')
            writer.writerow(fields)
            with sync_playwright() as p:
                browser = p.chromium.launch(channel='chrome', headless=False)
                try:
                    page = browser.new_page()
                    page.goto(CATALOG, wait_until='domcontentloaded', timeout=90000)
                    offset = 0
                    while expected is None or offset < expected:
                        data = None
                        for attempt in range(3):
                            try:
                                data = page.evaluate("""async offset => {
                                  const q = new URLSearchParams({'filter[direction]':'1,4',
                                    'filter[status]':'1', sort:'lots.selling_price', per_page:'12'});
                                  if (offset > 0) q.set('from', String(offset));
                                  const r = await fetch('/api/lots?' + q, {signal: AbortSignal.timeout(45000)});
                                  if (!r.ok) throw Error('HTTP ' + r.status + ': ' + (await r.text()).slice(0, 400));
                                  return await r.json();
                                }""", offset)
                                break
                            except Exception:
                                if attempt == 2:
                                    raise
                                time.sleep(2)
                        batch = data.get('data')
                        total = (data.get('meta') or {}).get('total')
                        if not isinstance(batch, list) or type(total) is not int or total < 0:
                            raise ValueError('Некорректный ответ каталога')
                        if expected is not None and total != expected:
                            raise ValueError('Размер каталога изменился во время выгрузки')
                        expected = total
                        if not batch and offset < expected:
                            raise ValueError('Пустая страница до конца каталога')
                        for lot in batch:
                            lid = lot.get('id')
                            if lid is None or lid in seen:
                                continue
                            seen.add(lid)
                            matches = targets.get((str(lot.get('project_id')), _housing_key(lot.get('housing'))), [])
                            t = matches[0] if len(matches) == 1 else {}
                            finish = _finish_fields(lot, CATALOG) or {}
                            terrace = _terrace_fields(lot)
                            row = [t.get('project_id'), t.get('sub_id'), t.get('project'), t.get('corpus'),
                                   lot.get('project_id'), lot.get('housing'), lid, lot.get('number'),
                                   lot.get('type_name'), lot.get('area'), lot.get('floor'),
                                   lot.get('selling_price'), lot.get('selling_price_per_meter'),
                                   finish.get('finish'), finish.get('finish_evidence'), terrace.get('terrace'),
                                   terrace.get('terrace_evidence'), 'сопоставлен' if t else 'проверить']
                            writer.writerow(map(safe_cell, row))
                        stream.flush()
                        offset += len(batch)
                        print(f'Получено {len(seen)} из {expected}', flush=True)
                finally:
                    browser.close()
        if len(seen) != expected:
            error = 'Число уникальных лотов не совпало с каталогом'
    except Exception as exc:
        error = type(exc).__name__ + ': ' + str(exc).splitlines()[0][:250]
    (folder / 'Статус.json').write_text(json.dumps(
        dict(complete=error is None, received=len(seen), expected=expected, error=error,
             source=CATALOG, captured_at=dt.datetime.now().astimezone().isoformat()),
        ensure_ascii=False, indent=2), encoding='utf-8')
    if error:
        print('Выгрузка неполная. ' + error, flush=True)
        raise SystemExit(1)
    print('Выгрузка STONE завершена. Лотов ' + str(len(seen)), flush=True)


if __name__ == '__main__':
    main()
