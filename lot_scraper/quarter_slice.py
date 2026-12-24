"""Собрать рабочий срез Q4 и сверку с Q3 из результатов штатного парсера."""
import argparse
import collections
import datetime as dt
import json
import re
from pathlib import Path
import sys

import openpyxl

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_39 import COLS, collected_date, svod_path
from core import num
from engine import HISTORY, T, catalog, key_of
from scripts.recompute_geo import compute_geo
from lot_matching import (COMPARISON_HEADERS, COMPARISON_WIDTHS, MATCHED, NOT_CHECKED, NOT_FOUND,
                          ONLY_Q4, REVIEW, comparison_rows, normalized_floor, text_id)


START = dt.date(2026, 10, 1)
ARCHIVE = Path(__file__).resolve().parent.parent / 'outputs' / 'lot_scraper_upgrade_20261202'
MANUAL = {'manual_csv', 'manual_lots', 'mr_api', 'mr_manual', 'sminex_manual', 'sold_out'}
NON_OFFICE = re.compile(r'ритейл|торгов|ресторан|машино.место|паркинг|свободного назначения|склад', re.I)
DATE_DMY = re.compile(r'\b(\d{2})\.(\d{2})\.(\d{4})\b')
EPOCH = dt.date(1899, 12, 30)
META = COLS[3:6] + COLS[7:12] + COLS[13:17] + COLS[27:31] + COLS[33:35]


def spreadsheet_date(date):
    return (date - EPOCH).days if date else None


def date_in_text(text):
    match = DATE_DMY.search(text or '')
    return collected_date(f'{match[3]}-{match[2]}-{match[1]}') if match else None


def records(sheet):
    iterator = sheet.values
    headers = next(iterator)
    return [dict(zip(headers, row)) for row in iterator if row[0] is not None]


def q3_rows(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        primary = records(wb['Продажа Q3 NEW'])
        supplement = [row for row in records(wb['Лоты без цен']) if row.get('Тип записи') == 'Без цены']
    finally:
        wb.close()
    for row in supplement:
        row['Стоимость лота с НДС'] = None
    return primary, supplement


def raw_results(path):
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        grouped = collections.defaultdict(list)
        for row in records(wb['Лоты (сырые)']):
            grouped[key_of(row['project_id'], row['sub_id'])].append(row)
        report = {key_of(row['ID проекта'], row['SubID']): row.get('Замечание') or ''
                  for row in records(wb['Отчёт'])}
    finally:
        wb.close()
    return grouped, report


def duplicates_and_scope(rows):
    grouped = collections.defaultdict(list)
    dropped = collections.Counter()
    for row in rows:
        label = row.get('lot_name') or ''
        if NON_OFFICE.search(label) and 'офис' not in label.casefold():
            dropped['другое назначение'] += 1
            continue
        if not num(row.get('area')) or num(row.get('area')) <= 0:
            dropped['нет площади'] += 1
            continue
        status = (row.get('status') or '').casefold()
        if status in ('продано', 'аренда', 'недоступно') or ('брон' in status and not row.get('price_total')):
            dropped['недоступно или бронь без цены'] += 1
            continue
        identity = text_id(row.get('lot_id'))
        signature = (row.get('area'), normalized_floor(row.get('floor')), row.get('record_type'))
        group = ('id', identity) if identity else ('no_id', signature, row.get('price_total'), row.get('url'))
        grouped[group].append((signature, row))
    kept = []
    for items in grouped.values():
        if len({(sig, item.get('price_total'), item.get('status')) for sig, item in items}) > 1:
            dropped['противоречивый ID лота'] += len(items)
            continue
        kept.append(max((item for _, item in items), key=lambda item: bool(item.get('finish_evidence'))))
        dropped['повторы'] += len(items) - 1
    return kept, dropped


def quarter_candidates(as_of, latest, targets):
    candidates = collections.defaultdict(list)
    notes = {}
    zero = set()

    def add(key, rows, path, kind, note=''):
        if key not in targets or not rows:
            return
        site = targets[key]['site']
        dated = []
        for row in rows:
            flags = row.get('flags') or ''
            parsed = collected_date(row.get('collected'))
            source_date = (date_in_text(flags.split('УСТАРЕВШИЕ ДАННЫЕ')[0])
                           if site in MANUAL or site == 'mr_price_pdf' else None)
            date = source_date or parsed
            if not date or not START <= date <= as_of:
                continue
            manual = site in MANUAL or site in {'mr_price_pdf', 'roomfi'}
            fresh = (date == as_of and not manual and 'УСТАРЕЛО' not in note
                     and 'УСТАРЕВШИЕ ДАННЫЕ' not in flags)
            source = 'Проверено в дату среза' if fresh else ('Снимок / прайс' if manual else 'Ранее в Q4')
            if site in MANUAL and not source_date:
                source = 'Снимок без даты источника'
            dated.append({**row, 'slice_date': date, 'slice_source': source})
        if dated:
            date = max(row['slice_date'] for row in dated)
            priority = {'Резервная копия': 0, 'Архив прогонов': 1, 'Декабрьская проверка': 2, 'Полный прогон': 3}[kind]
            candidates[key].append(((date, priority), dated, str(path), note))

    for file in HISTORY.glob('*.json'):
        try:
            data = json.loads(file.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            # Параллельный прогон может в этот момент обновлять файл.
            continue
        add(file.stem.replace('_', '|'), data.get('lots') or [], file, 'Резервная копия')

    control = ARCHIVE / 'wave7' / 'Контрольная выгрузка 03.12.2026 — исправленная.xlsx'
    if control.is_file():
        wb = openpyxl.load_workbook(control, read_only=True, data_only=True)
        try:
            for row in records(wb['Продажа']):
                if row['ID проекта'] == 181:
                    add(key_of(row['ID проекта'], row['SubID корпуса']), [{
                        'project': row['Название проекта'], 'corpus': row['Название корпуса'],
                        'lot_id': row['ID лота'], 'area': row['Площадь лота'], 'status': row['Статус'],
                        'record_type': row['Здание/блок'], 'source': row['Ссылка'], 'collected': row['Дата'],
                    }], control, 'Декабрьская проверка', 'По HTML официального предложения')
            for row in records(wb['Отчёт по корпусам']):
                if date_in_text(control.name) == as_of and row['ID проекта'] in (254, 562) and row['Лотов сейчас'] == 0:
                    key = key_of(row['ID проекта'], row['SubID'])
                    zero.add(key)
                    notes[key] = row['Замечание']
        finally:
            wb.close()

    archives = sorted(HISTORY.parent.joinpath('out').glob('lots_raw_*.xlsx'))
    archives += [ARCHIVE / 'live_raw.xlsx', ARCHIVE / 'wave2' / 'live_raw.xlsx',
                 ARCHIVE / 'wave3' / 'lots_raw_wave3_02.12.2026.xlsx',
                 ARCHIVE / 'wave5' / 'Энтузиаст_raw_03.12.2026.xlsx']
    for path in archives + ([latest] if latest else []):
        if not path.is_file():
            continue
        if latest and path.resolve() == latest.resolve() and path is not latest:
            continue
        kind = ('Полный прогон' if path is latest else 'Декабрьская проверка'
                if path.is_relative_to(ARCHIVE) else 'Архив прогонов')
        groups, report = raw_results(path)
        for key, rows in groups.items():
            add(key, rows, path, kind, report.get(key, ''))
        if kind == 'Полный прогон':
            notes.update(report)
            zero.difference_update(key for key, rows in groups.items() if rows and 'УСТАРЕЛО' not in report.get(key, ''))
            zero.update(key for key, note in report.items() if key not in groups
                        and ('Статусы офисных карточек в каталоге:' in note
                             or 'В официальном каталоге нет опубликованных свободных офисов' in note))
    return candidates, notes, zero


def comparison_counts(rows):
    counts = collections.Counter(row.status for row in rows)
    return [counts[status] for status in (MATCHED, REVIEW, ONLY_Q4, NOT_FOUND, NOT_CHECKED)]


def assemble(as_of, latest=None):
    registry = {row['key']: row for row in catalog()}
    targets = {key_of(t['project_id'], t['sub_id']): t for t in T}
    primary, supplement = q3_rows(svod_path())
    old = collections.defaultdict(list)
    for row in primary + supplement:
        old[key_of(row['ID проекта'], row['SubID корпуса'])].append(row)
    candidates, notes, zero = quarter_candidates(as_of, latest, targets)
    q4, comparison, corpora, lot_attributes = [], [], [], []
    all_dropped = collections.Counter()
    for key in sorted(registry.keys() | old.keys() | candidates.keys()):
        reg = registry.get(key, {})
        prior = old.get(key, [])
        selected, source, remark = [], None, notes.get(key)
        dropped = collections.Counter()
        if key in candidates and key not in zero:
            _, raw, source, source_note = max(candidates[key], key=lambda candidate: candidate[0])
            selected, dropped = duplicates_and_scope(raw)
            remark = remark or source_note
        all_dropped.update(dropped)
        live = sum(row['slice_source'] == 'Проверено в дату среза' for row in selected)
        coverage = ('Подтверждённый ноль офисов' if key in zero else 'Есть текущие карточки' if live
                    else 'Только сохранённые данные Q4' if selected else 'Нет подтверждённых данных Q4')
        changes = list(comparison_rows(key, prior, selected, bool(live or key in zero), date_value=spreadsheet_date))
        comparison.extend(changes)
        pid, sub = key.split('|')
        for row in selected:
            q3 = prior[0] if prior else {}
            meta = row.get('object_metadata') or {}
            meta = json.loads(meta) if isinstance(meta, str) else meta
            data = {k: q3.get(k) for k in META}
            data.update({k: v for k, v in meta.items() if v is not None})
            try:
                geo = compute_geo(float(data['Широта']), float(data['Долгота'])) \
                    if data.get('Широта') is not None and data.get('Долгота') is not None else {}
            except (TypeError, ValueError):
                geo = {}
            data['Деловой район (сформированный)'] = geo.get('bizFormed') or None
            data['Деловой район (формирующийся)'] = geo.get('bizForming') or None
            target = targets.get(key, {})
            status = row.get('status') if row['slice_source'] == 'Проверено в дату среза' else row['slice_source']
            data.update({'ID проекта': int(pid), 'SubID корпуса': sub, 'ID лота': row.get('lot_id'),
                         'Девелопер': target.get('developer') or data.get('Девелопер') or reg.get('developer'),
                         'Название проекта': data.get('Название проекта') or row.get('project'),
                         'Название корпуса': target.get('corpus') or row.get('corpus'),
                         'Здание/блок': row.get('record_type') or 'Блок', 'Статус': status,
                         'Площадь лота': num(row['area']), 'Этаж': row.get('floor'), 'Отделка': row.get('finish'),
                         'Стоимость лота с НДС': num(row.get('price_total')),
                         'Дата': spreadsheet_date(row['slice_date']), 'Ссылка': row.get('source') or row.get('url')})
            gross = data['Стоимость лота с НДС']
            scheme = data.get('Схема продажи')
            if gross and scheme in ('ДКП', 'ДКПБВ', 'ДДУ'):
                rate = 0.22 if scheme in ('ДКП', 'ДКПБВ') else None
                net = gross / (1 + (rate or 0))
                data.update({'НДС': rate, 'Цена лота без НДС': net,
                             'Цена лота руб./кв.м безНДС': net / data['Площадь лота']})
            q4.append([data.get(name) for name in COLS])
            terrace = row.get('terrace')
            terrace_area = terrace if type(terrace) in (int, float) and terrace > 0 else None
            terrace_status = 'Да' if terrace_area or terrace == 'да' else 'Нет' if terrace == 'нет' else 'Не определено'
            lot_attributes.append([int(pid), sub, data['Название проекта'], data['Название корпуса'],
                                   row.get('lot_id'), row.get('finish') or 'Не определено',
                                   row.get('finish_evidence'), row.get('finish_source'),
                                   terrace_status, terrace_area, row.get('terrace_evidence'),
                                   row.get('terrace_source'), spreadsheet_date(row['slice_date'])])
        name = reg.get('project') or (prior[0].get('Название проекта') if prior else None)
        phase = reg.get('corpus') or (prior[0].get('Название корпуса') if prior else None)
        age = max((row['slice_date'] for row in selected), default=None)
        corpora.append([int(pid), sub, name, phase, coverage, len(prior), len(selected), live,
                        spreadsheet_date(age), *comparison_counts(changes), sum(dropped.values()),
                        str(Path(source).relative_to(HISTORY.parent.parent)) if source and
                        Path(source).is_relative_to(HISTORY.parent.parent) else source, (remark or '')[:700] or None])
    counts = collections.Counter(r.status for r in comparison)
    return {'as_of': as_of.isoformat(), 'q3_file': Path(svod_path()).name, 'q3_count': len(primary),
            'q3_supplement': len(supplement), 'q4_headers': COLS, 'q4': q4, 'comparison': comparison,
            'lot_attributes': lot_attributes,
            'comparison_headers': COMPARISON_HEADERS, 'comparison_widths': COMPARISON_WIDTHS,
            'corpora': corpora, 'comparison_counts': counts, 'removed': all_dropped}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--as-of', required=True, type=dt.date.fromisoformat)
    parser.add_argument('--latest', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    data = assemble(args.as_of, args.latest)
    args.output.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding='utf-8')
    print(len(data['q4']), 'лотов Q4', len(data['comparison']), 'строк сравнения', dict(data['comparison_counts']))


if __name__ == '__main__':
    main()
