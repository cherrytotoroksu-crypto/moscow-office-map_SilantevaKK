"""Сырая выгрузка (out/lots_raw_*.xlsx) -> таблица в 41 колонку по памятке office-lot-workbooks + сверка с Q3.
Метаданные корпуса (ID, девелопер, класс, адрес, площади, гео) берутся из свода Q3 2026 (последняя версия).
Фаза и схема берутся из подтверждённых данных источника. НДС-колонки считаются формулой от схемы.
Запуск: python build_39.py [сырой_файл.xlsx]"""
import sys, glob, os, json, datetime, collections, csv, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import openpyxl
from openpyxl.comments import Comment
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from finishes import normalize_finish
from core import normalize_sub_id
from lot_matching import (COMPARISON_HEADERS, COMPARISON_WIDTHS, MATCHED, NOT_CHECKED, NOT_FOUND,
                          ONLY_Q4, REVIEW, comparison_rows)

HERE = Path(__file__).resolve().parent


def svod_path():
    """Свод с метаданными корпусов: config.json {"svod": "путь"} либо самый свежий «Свод Q3 2026_итоговый_*.xlsx» в ../../Q3 2026."""
    cfg = HERE / 'config.json'
    if cfg.exists():
        p = json.loads(cfg.read_text(encoding='utf-8')).get('svod')
        if p and Path(p).exists():
            return p
    found = sorted(glob.glob(str(HERE.parent.parent / 'Q3 2026' / 'Свод Q3 2026_итоговый_*.xlsx')), key=os.path.getmtime)
    if not found:
        raise FileNotFoundError('Не найден свод Q3 2026. Укажи путь в lot_scraper/config.json: {"svod": "C:/.../Свод.xlsx"}')
    return found[-1]
COLS = ['ID проекта', 'SubID корпуса', 'ID лота', 'Девелопер', 'Название проекта', 'Название корпуса',
        'Здание/блок', 'Класс', 'Адрес', 'Квартал ввода', 'Год ввода', 'Введен / не введен', 'Фаза проекта',
        'Общая площадь проекта', 'Площадь офисов проекта', 'Общая площадь корпуса', 'Площадь офисов корпуса',
        'Статус', 'Площадь лота', 'Этаж', 'Отделка', 'Схема продажи', 'Цена лота без НДС',
        'Цена лота руб./кв.м безНДС', 'Вес', 'Стоимость лота с НДС', 'НДС', 'Округ', 'Район', 'Зона', 'Субрынок',
        'Деловой район (сформированный)', 'Деловой район (формирующийся)',
        'Широта', 'Долгота', 'Дата', 'Ссылка1', 'Ссылка 2', 'Ссылка 3', 'Ссылка 4', 'Ссылка']
assert len(COLS) == 41
IDX = {c: i + 1 for i, c in enumerate(COLS)}


def raw_path():
    if len(sys.argv) > 1:
        return sys.argv[1]
    return sorted(glob.glob(str(HERE / 'out' / 'lots_raw_*.xlsx')), key=os.path.getmtime)[-1]


def finish_label(v):
    return normalize_finish(v)


def collected_date(value):
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def build(src, out_path=None, *, report_all=True):
    """Сырой xlsx -> таблица в 41 колонку. Возвращает (путь, статистика сопоставления)."""
    rwb = openpyxl.load_workbook(src, data_only=True)
    raw = list(rwb['Лоты (сырые)'].iter_rows(values_only=True))
    rh, rows = raw[0], raw[1:]
    R = {n: i for i, n in enumerate(rh)}
    report = list(rwb['Отчёт'].iter_rows(values_only=True))
    rwb.close()

    swb = openpyxl.load_workbook(svod_path(), data_only=True, read_only=True)
    q = list(swb['Продажа Q3 NEW'].iter_rows(values_only=True))
    swb.close()
    qh = {n: i for i, n in enumerate(q[0]) if n}
    meta, q3lots = {}, collections.defaultdict(list)
    for r in q[1:]:
        if r[0] is None:
            continue
        k = (int(r[0]), normalize_sub_id(r[1]))
        meta.setdefault(k, r)
        q3lots[k].append(dict(zip(q[0], r)))
    g = lambda r, name: r[qh[name]] if name in qh else None

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Продажа'
    ws.append(COLS)
    bad = PatternFill('solid', fgColor='F8CBAD')
    flags_rows, finish_rows, terrace_rows = [], [], []
    from targets import RESEARCH_TARGETS, T
    targets = {(int(t['project_id']), normalize_sub_id(t['sub_id'])): t for t in T}
    research_targets = {(int(t['project_id']), normalize_sub_id(t['sub_id'])): t for t in RESEARCH_TARGETS}
    now_by_key = collections.defaultdict(list)
    geo_by_key = {}
    from scripts.recompute_geo import compute_geo
    for r in rows:
        if r[0] is None:
            continue
        k = (int(r[R['project_id']]), normalize_sub_id(r[R['sub_id']]))
        m = meta.get(k)
        target = targets.get(k) or research_targets.get(k, {})
        row = [None] * len(COLS)
        put = lambda name, v: row.__setitem__(IDX[name] - 1, v)
        extra = lambda name: r[R[name]] if name in R else None
        put('ID проекта', k[0]); put('SubID корпуса', k[1]); put('ID лота', r[R['lot_id']])
        if m:
            for name in ('Девелопер', 'Название проекта', 'Название корпуса', 'Класс', 'Адрес', 'Квартал ввода',
                         'Год ввода', 'Введен / не введен', 'Общая площадь проекта', 'Площадь офисов проекта',
                         'Общая площадь корпуса', 'Площадь офисов корпуса', 'Округ', 'Район', 'Зона', 'Субрынок',
                         'Широта', 'Долгота'):
                put(name, g(m, name))
        else:
            put('Название проекта', r[R['project']]); put('Название корпуса', r[R['corpus']])
        if target.get('developer'):
            put('Девелопер', target['developer'])
        object_metadata = json.loads(extra('object_metadata') or '{}')
        for name in ('Общая площадь корпуса', 'Площадь офисов корпуса', 'Адрес', 'Класс', 'Квартал ввода',
                     'Год ввода', 'Введен / не введен', 'Фаза проекта', 'Схема продажи'):
            if object_metadata.get(name) is not None:
                put(name, object_metadata[name])
        # Обогащаем каждую строку лота названиями районов через границы слоёв карты.
        lat, lng = g(m, 'Широта') if m else None, g(m, 'Долгота') if m else None
        if k not in geo_by_key:
            try:
                geo_by_key[k] = compute_geo(float(lat), float(lng)) if lat is not None and lng is not None else {}
            except (TypeError, ValueError):
                geo_by_key[k] = {}
        geo = geo_by_key[k]
        put('Деловой район (сформированный)', geo.get('bizFormed') or None)
        put('Деловой район (формирующийся)', geo.get('bizForming') or None)
        record_type = extra('record_type') or 'Блок'
        put('Здание/блок', record_type)
        flags = extra('flags') or ''
        status = 'Требует проверки' if 'УСТАРЕВШИЕ ДАННЫЕ от ' in flags else extra('status')
        put('Статус', status)
        date = collected_date(extra('collected'))
        put('Площадь лота', r[R['area']]); put('Этаж', r[R['floor']])
        put('Отделка', finish_label(r[R['finish']]))
        evidence = extra('finish_evidence') or r[R['finish']]
        finish_rows.append([k[0], k[1], r[R['project']], r[R['lot_id']],
                            finish_label(r[R['finish']]), evidence,
                            extra('finish_source') or ((r[R['url']] or r[R['source']]) if evidence else None),
                            extra('finish_scope') or ('lot' if evidence else None),
                            date,
                            'Определена' if finish_label(r[R['finish']]) else
                            'Не распознана / конфликт' if evidence else 'Нет данных об отделке'])
        terrace = extra('terrace')
        terrace_evidence = extra('terrace_evidence')
        terrace_area = terrace if type(terrace) in (int, float) and terrace > 0 else None
        terrace_status = ('Да' if terrace_area or terrace == 'да' else
                          'Нет' if terrace == 'нет' else
                          'Не определено')
        terrace_rows.append([k[0], k[1], r[R['project']], r[R['lot_id']], terrace_status,
                             terrace_area, terrace_evidence, extra('terrace_source') or
                             ((r[R['url']] or r[R['source']]) if terrace_evidence else None), date])
        n = ws.max_row + 1
        put('Стоимость лота с НДС', r[R['price_total']])
        put('Цена лота без НДС', f'=IF(Z{n}="","",IF(V{n}="ДДУ",Z{n},IF(AA{n}="","",Z{n}/(1+AA{n}))))')
        put('Цена лота руб./кв.м безНДС', f'=IF(OR(W{n}="",S{n}=""),"",W{n}/S{n})')
        put('НДС', f'=IF(OR(V{n}="ДКП",V{n}="ДКПБВ"),0.22,"")')
        put('Дата', date)
        put('Ссылка', r[R['url']] or r[R['source']])
        ws.append(row)
        if date is None:
            flags = '; '.join(filter(None, (flags, 'источник не сохранил дату сбора')))
            ws.cell(n, IDX['Дата']).fill = bad
        if r[R['price_total']] and not object_metadata.get('Схема продажи'):
            ws.cell(n, IDX['Стоимость лота с НДС']).comment = Comment(
                'Опубликованная цена. НДС и схема сделки не подтверждены на момент сбора.', 'Парсер')
        if flags:
            flags_rows.append([k[0], k[1], row[IDX['Название проекта'] - 1], r[R['lot_id']], flags])
            if 'нет цены' in flags:
                ws.cell(n, IDX['Стоимость лота с НДС']).fill = bad
            if 'нет площади' in flags:
                ws.cell(n, IDX['Площадь лота']).fill = bad
        now_by_key[k].append({**dict(zip(rh, r)), 'record_type': record_type, 'slice_date': date,
                              'slice_source': 'Сохранённые данные' if status == 'Требует проверки' else 'Текущая выгрузка'})

    for c in ws[1]:
        c.font = Font(bold=True)
        c.alignment = Alignment(wrap_text=True, vertical='top')
    ws.row_dimensions[1].height = 45
    ws.freeze_panes = 'D2'
    ws.auto_filter.ref = ws.dimensions
    ws.cell(1, IDX['Дата']).comment = Comment(
        'Календарная дата, когда парсер получил сведения о лоте. У сохранённых данных остаётся исходная дата сбора.', 'Парсер')
    ws.cell(1, IDX['Стоимость лота с НДС']).comment = Comment(
        'Если схема сделки не подтверждена, в ячейке показана опубликованная цена с соответствующей пометкой.', 'Парсер')
    fmt = {'Площадь лота': '#,##0.0', 'Стоимость лота с НДС': '#,##0', 'Цена лота без НДС': '#,##0',
           'Цена лота руб./кв.м безНДС': '#,##0', 'НДС': '0%', 'Дата': 'DD.MM.YYYY'}
    for name, f in fmt.items():
        for c in ws[get_column_letter(IDX[name])][1:]:
            c.number_format = f
    for i, w in enumerate([9, 8, 16, 22, 26, 22, 10, 7, 30, 9, 8, 11, 14, 11, 11, 11, 11, 11, 10, 7, 14, 10, 14,
                           14, 6, 15, 7, 14, 14, 12, 16, 24, 24, 10, 10, 11, 8, 8, 8, 8, 40], 1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # --- сопоставление лотов Q3 с текущей выгрузкой
    cmp_ws = wb.create_sheet('Сопоставление с Q3')
    cmp_ws.append(COMPARISON_HEADERS)
    stats = collections.defaultdict(collections.Counter)
    report_notes = {(int(r[0]), normalize_sub_id(r[1])): r[10] or '' for r in report[1:]}
    for k in sorted(now_by_key.keys() | report_notes.keys()):
        current = now_by_key[k]
        note = report_notes.get(k, '')
        fresh = (bool(current) and all(row['slice_source'] == 'Текущая выгрузка' for row in current)
                 and not any(marker in note for marker in ('ОШИБКА:', 'УСТАРЕЛО')))
        for item in comparison_rows(f'{k[0]}|{k[1]}', q3lots[k], current, fresh):
            cmp_ws.append(item)
            stats[k][item.status] += 1
            if item.price_change:
                stats[k]['цена изменилась'] += 1
    cmp_ws.freeze_panes = 'C2'
    cmp_ws.auto_filter.ref = cmp_ws.dimensions
    cmp_ws.row_dimensions[1].height = 30
    for c in cmp_ws[1]:
        c.font = Font(bold=True)
        c.alignment = Alignment(wrap_text=True, vertical='center')
    for i, width in enumerate(COMPARISON_WIDTHS, 1):
        cmp_ws.column_dimensions[get_column_letter(i)].width = width
    for row in cmp_ws.iter_rows(min_row=2):
        for i, code in {8: '#,##0.0', 9: '#,##0.0', 12: '#,##0', 13: '#,##0', 14: '0.0%', 15: 'DD.MM.YYYY'}.items():
            row[i].number_format = code
        row[7].alignment = Alignment(wrap_text=True, vertical='top')

    # --- отчёт по корпусам + что не выгружено
    rep = wb.create_sheet('Отчёт по корпусам')
    rep.append(['ID проекта', 'SubID', 'Проект', 'Корпус', 'Лотов сейчас', 'Лотов Q3', 'Площадь сейчас, м²',
                'Площадь Q3, м²', 'Без цены', 'Без площади', 'Пар по ID', 'Из них цена изменилась', 'Только в Q4',
                'Не найдено', 'Строк для сверки', 'Не проверено в Q4', 'Замечание'])
    done = set()
    for row in report[1:]:
        k = (int(row[0]), normalize_sub_id(row[1]))
        done.add(k)
        s = stats.get(k, collections.Counter())
        note = row[10] or ''
        if k not in meta:
            note = '; '.join(filter(None, (note, 'Корпус вне Q3: метаданные кодификатора требуют сверки')))
        rep.append([row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7], row[8], row[9],
                    s[MATCHED], s['цена изменилась'], s[ONLY_Q4], s[NOT_FOUND], s[REVIEW], s[NOT_CHECKED], note])
    if report_all:
        with open(HERE / 'registry_q3.csv', encoding='utf-8-sig') as registry_file:
            reg = list(csv.DictReader(registry_file, delimiter=';'))
        rep.append([])
        rep.append(['НЕ ВЫГРУЖЕНО (нужна ручная выгрузка или другая сеть)'])
        for r in reg:
            k = (int(r['project_id']), normalize_sub_id(r['sub_id']))
            if k in done:
                continue
            dom = r['domain']
            why = 'сайт не отвечает с этой сети' if dom else 'нет сайта застройщика (данные из прайса/по запросу)'
            if dom in ('www.mr-group.ru',):
                why = 'сайт отвечает 403 (защита), только вручную через браузер'
            rep.append([r['project_id'], k[1], r['project'], r['corpus'], None, r['q3_lots'], None,
                        r['q3_area'], None, None, None, None, None, None, None, None, f'{why} ({dom or "—"})'])
        reg_keys = {(int(r['project_id']), normalize_sub_id(r['sub_id'])) for r in reg}
        for key, target in targets.items():
            if key not in done and key not in reg_keys:
                rep.append([key[0], key[1], target['project'], target['corpus'], None, None, None, None,
                            None, None, None, None, None, None, None, None, 'Корпус вне Q3 не включён в эту выгрузку'])
    for c in rep[1]:
        c.font = Font(bold=True)
    rep.freeze_panes = 'A2'

    fl = wb.create_sheet('Пометки по лотам')
    fl.append(['ID проекта', 'SubID', 'Проект', 'ID лота', 'Пометка'])
    for r in flags_rows:
        fl.append(r)
    for c in fl[1]:
        c.font = Font(bold=True)

    fin = wb.create_sheet('Проверка отделки')
    fin.append(['ID проекта', 'SubID', 'Проект', 'ID лота', 'Отделка', 'Исходное значение',
                'Источник', 'Уровень источника', 'Дата сбора', 'Результат проверки'])
    for row in finish_rows:
        fin.append(row)
    fin.freeze_panes = 'A2'
    fin.auto_filter.ref = fin.dimensions
    for cell in fin[1]:
        cell.font = Font(bold=True)
    for col, width in {'C': 28, 'D': 18, 'E': 22, 'F': 65, 'G': 55, 'J': 30}.items():
        fin.column_dimensions[col].width = width
    for row in fin.iter_rows(min_row=2):
        row[5].alignment = Alignment(wrap_text=True, vertical='top')
        if row[4].value is None:
            row[9].fill = PatternFill('solid', fgColor='FFF2CC')

    ter = wb.create_sheet('Террасы по лотам')
    ter.append(['ID проекта', 'SubID', 'Проект', 'ID лота', 'Есть терраса', 'Площадь террасы, м²',
                'Подтверждение', 'Источник', 'Дата сбора'])
    for row in terrace_rows:
        ter.append(row)
    ter.freeze_panes = 'A2'
    ter.auto_filter.ref = ter.dimensions
    for cell in ter[1]:
        cell.font = Font(bold=True)
    for col, width in {'C': 28, 'D': 18, 'E': 22, 'F': 23, 'G': 60, 'H': 55}.items():
        ter.column_dimensions[col].width = width
    for row in ter.iter_rows(min_row=2):
        if row[4].value == 'Не определено':
            row[4].fill = PatternFill('solid', fgColor='FFF2CC')

    from launches import load_launches
    starts = wb.create_sheet('Новые старты')
    starts.append(['ID проекта', 'SubID', 'Проект', 'Корпус', 'Девелопер', 'Статус', 'Дата старта',
                   'Дата проверки', 'Официальный источник', 'Подтверждение', 'Telegram', 'Парсер подключён', 'Примечание'])
    for launch in load_launches():
        key = (launch['project_id'], launch['sub_id'])
        starts.append([launch['project_id'], launch['sub_id'], launch['project'], launch['corpus'], launch['developer'],
                       launch['status'], launch['launch_date'], launch['checked'], launch['url'], launch['evidence_url'],
                       launch.get('telegram_url'), 'Да' if key in targets else 'Нет', launch['note']])
    starts.freeze_panes = 'A2'
    starts.auto_filter.ref = starts.dimensions
    for cell in starts[1]:
        cell.font = Font(bold=True)
    for col in ('C', 'D', 'E', 'F'):
        starts.column_dimensions[col].width = 26
    for col in ('I', 'J', 'K', 'M'):
        starts.column_dimensions[col].width = 55

    chk = wb.create_sheet('База для проверки')
    chk.append(['ID проекта', 'SubID', 'Проект', 'Корпус', 'Фаза проекта (Q3, не проверена)',
                'Схема продажи (Q3, не проверена)', 'Квартал ввода', 'Год ввода', 'Введен / не введен'])
    for k in sorted(done):
        m = meta.get(k)
        if m:
            chk.append([k[0], k[1], g(m, 'Название проекта'), g(m, 'Название корпуса'), g(m, 'Фаза проекта'),
                        g(m, 'Схема продажи (исходная)') or g(m, 'Схема продажи'), g(m, 'Квартал ввода'),
                        g(m, 'Год ввода'), g(m, 'Введен / не введен')])
    for c in chk[1]:
        c.font = Font(bold=True)

    out = str(out_path) if out_path else str(HERE / 'out' / f'Лоты_41_колонка_{datetime.date.today().strftime("%d.%m.%Y")}.xlsx')
    wb.save(out)
    tot = collections.Counter()
    for st in stats.values():
        tot.update(st)
    return out, {'lots': ws.max_row - 1, 'compare': dict(tot)}


if __name__ == '__main__':
    o, st = build(raw_path())
    print('Файл:', o, st)
