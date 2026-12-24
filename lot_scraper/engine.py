"""Движок выгрузки лотов: каталог корпусов, запуск парсеров, сырой xlsx, таблица в 41 колонку.
Используется веб-интерфейсом (server.py + scraper.html) и командной строкой:
    python engine.py --all            выгрузить всё, что есть парсер
    python engine.py 216|04 279|02    только перечисленные корпуса (project_id|sub_id)
    python engine.py --terraces       выгрузить всё и сохранить только лоты с террасами (out/Террасы_*.xlsx)
"""
import re, sys, csv, json, io, collections, time, socket, statistics, datetime, importlib, threading, concurrent.futures as cf
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
OUT = HERE / 'out'
HISTORY = HERE / 'history'      # последний удачный результат по каждому корпусу (в git не попадает)
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'sites'))

from core import FIELDS, Result, normalize_sub_id          # noqa: E402
from targets import T                     # noqa: E402

WORKERS = 6


class NetworkPreflightError(RuntimeError):
    """Сетевая среда Python не может подключиться к большинству целевых доменов."""


# в реестре Q3 один девелопер записан по-разному (латиница/кириллица, бренд/группа) — для интерфейса сводим
DEV_ALIAS = {'A101': 'А101', 'AFI Девелопмент': 'AFI Development', 'ГК Пионер': 'Пионер', 'PIONEER': 'Пионер',
             'Группа Родина': 'Родина'}


def key_of(pid, sub):
    return f'{int(pid)}|{normalize_sub_id(sub)}'


def ensure_registry():
    if not (HERE / 'registry_q3.csv').exists():
        try:
            import make_registry
            make_registry.build()
        except FileNotFoundError:
            return False
    return True


def public_registry_reader():
    """Build a catalog in memory from the public Q3 snapshot when no workbook exists."""
    snapshot = HERE.parent / 'data' / 'buildings_202609.json'
    rows = json.loads(snapshot.read_text(encoding='utf-8-sig'))
    stream = io.StringIO(newline='')
    fields = ['project_id', 'sub_id', 'developer', 'project', 'corpus', 'q3_lots', 'q3_area', 'domain', 'url']
    writer = csv.DictWriter(stream, fieldnames=fields, delimiter=';')
    writer.writeheader()
    for row in rows:
        pid, sub = row.get('canonical_project_id'), row.get('subid')
        if not str(pid or '').isdigit() or not sub:
            continue
        writer.writerow(dict(project_id=pid, sub_id=sub, developer=row.get('developer') or '',
                             project=row.get('name_orig') or row.get('name'), corpus=row.get('name'),
                             q3_lots=row.get('lots') or 0, q3_area=row.get('volume') or 0,
                             domain='', url=''))
    stream.seek(0)
    return stream


def open_registry():
    if ensure_registry():
        return open(HERE / 'registry_q3.csv', encoding='utf-8-sig', newline='')
    return public_registry_reader()


def catalog():
    """Все корпуса из реестра Q3 + признак, есть ли парсер."""
    parsers = {key_of(t['project_id'], t['sub_id']): t for t in T}
    rows = []
    with open_registry() as f:
        for r in csv.DictReader(f, delimiter=';'):
            k = key_of(r['project_id'], r['sub_id'])
            t = parsers.get(k)
            if t:
                note = 'универсальный сборщик (автоопределение), результат проверять' if t.get('auto') else ''
            elif r['domain']:
                note = 'парсера пока нет (сайт ' + r['domain'] + ')'
            else:
                note = 'нет сайта застройщика: данные из прайса / по запросу'
            rows.append({'key': k, 'project_id': int(r['project_id']), 'sub_id': normalize_sub_id(r['sub_id']),
                         'developer': t.get('developer', DEV_ALIAS.get(r['developer'], r['developer'])) if t else DEV_ALIAS.get(r['developer'], r['developer']), 'project': r['project'], 'corpus': r['corpus'],
                         'q3_lots': int(r['q3_lots']), 'q3_area': float(r['q3_area']), 'domain': r['domain'],
                         'url': t.get('page', t['url']) if t else r['url'], 'has_parser': bool(t), 'site': t['site'] if t else None, 'note': note})
    # Каталог Q3 — база сравнения, а не ограничение списка новых продаж.
    have = {row['key'] for row in rows}
    developers = {int(row['project_id']): row['developer'] for row in rows}
    for target in T:
        key = key_of(target['project_id'], target['sub_id'])
        if key in have:
            continue
        rows.append({'key': key, 'project_id': int(target['project_id']), 'sub_id': target['sub_id'],
                     'developer': target.get('developer') or developers.get(int(target['project_id'])) or 'Уточняется',
                     'project': target['project'], 'corpus': target['corpus'], 'q3_lots': 0, 'q3_area': 0,
                     'domain': urlparse(target['url']).netloc, 'url': target.get('page', target['url']),
                     'has_parser': True, 'site': target['site'], 'note': 'Корпус вне базы сравнения Q3'})
        have.add(key)
    from launches import load_launches
    for launch in load_launches():
        key = key_of(launch['project_id'], launch['sub_id'])
        if key in have:
            row = next(row for row in rows if row['key'] == key)
            row['note'] = '; '.join(filter(None, (row['note'], launch['status'], launch['note'])))
            continue
        rows.append({'key': key, 'project_id': launch['project_id'], 'sub_id': launch['sub_id'],
                     'developer': launch['developer'], 'project': launch['project'], 'corpus': launch['corpus'],
                     'q3_lots': 0, 'q3_area': 0, 'domain': urlparse(launch['url']).netloc, 'url': launch['url'],
                     'has_parser': False, 'site': None, 'note': launch['status'] + '; ' + launch['note']})
        have.add(key)
    for row in rows:
        row['shared_section'] = bool(parsers.get(row['key'], {}).get('shared_section'))
    return rows


def _hist_path(t):
    return HISTORY / (key_of(t['project_id'], t['sub_id']).replace('|', '_') + '.json')


def load_last(t):
    try:
        return json.loads(_hist_path(t).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def incomplete(r):
    return any('выгрузка неполная' in str(note).casefold() for note in r.notes)


def save_last(r):
    if r.error or getattr(r, 'stale', None) or incomplete(r) or not r.lots:
        return
    HISTORY.mkdir(exist_ok=True)
    _hist_path(r.t).write_text(json.dumps({'date': datetime.date.today().isoformat(), 'lots': r.lots},
                                          ensure_ascii=False), encoding='utf-8')


def _fmt_date(iso):
    y, m, d = iso.split('-')
    return f'{d}.{m}.{y}'


def preflight(targets, timeout=6):
    """Какие домены отвечают (TCP :443). {домен: True/False}. Не обходит ничего, просто проверка связи."""
    hosts = sorted({urlparse(t['url']).hostname for t in targets if t.get('url')})

    def ping(h):
        try:
            socket.create_connection((h, 443), timeout=timeout).close()
            return h, True
        except OSError:
            return h, False
    with cf.ThreadPoolExecutor(16) as ex:
        return dict(ex.map(ping, hosts))


def stale_fallback(r):
    """Сайт не ответил: берём последний удачный результат с пометкой, чтобы корпус не пропал из таблицы."""
    last = load_last(r.t)
    if not last or not last.get('lots'):
        return r
    r.lots = [{**{f: None for f in FIELDS}, **lot} for lot in last['lots']]     # старые выгрузки без новых колонок (terrace)
    for lot in r.lots:
        lot['collected'] = lot.get('collected') or last['date']
        lot['flags'] = ((lot.get('flags') or '') + '; ' if lot.get('flags') else '') + f'УСТАРЕВШИЕ ДАННЫЕ от {_fmt_date(last["date"])}'
    # Старые снимки иногда содержат буквальные повторы лота. Убираем только
    # полностью идентичные записи с ID; разные карточки с одним номером сохраняем для проверки.
    unique, seen = [], set()
    for lot in r.lots:
        signature = tuple((name, repr(value)) for name, value in sorted(lot.items()))
        if lot.get('lot_id') not in (None, '') and signature in seen:
            continue
        if lot.get('lot_id') not in (None, ''):
            seen.add(signature)
        unique.append(lot)
    removed = len(r.lots) - len(unique)
    r.lots = unique
    if removed:
        r.notes.append(f'Удалено точных дублей из сохранённого снимка: {removed}')
    r.notes.append(f'УСТАРЕЛО: сайт не ответил ({r.error}); показаны данные последней удачной выгрузки от {_fmt_date(last["date"])}')
    r.stale = last['date']
    r.error = None
    return r


M2_MIN, M2_MAX = 40_000, 2_500_000      # коридор ₽/м² для офисов; вне него — подозрение на ошибку разбора


def check_anomalies(r, prev=None):
    """Пометки о подозрительных данных. prev — прошлая удачная выгрузка (до этого запуска)."""
    if r.error or getattr(r, 'stale', None):
        return
    n = len(r.lots)
    if n == 0:
        r.notes.append('0 лотов: вёрстка могла измениться или лотов нет, проверить вручную')
        return
    ids = {}
    missing_ids = []
    whole_offer = re.compile(r'здание целиком|мфк целиком|whole building', re.I)
    for lot in r.lots:
        lot_id = str(lot.get('lot_id') or '').strip()
        lot_name = str(lot.get('lot_name') or '')
        if not lot_id:
            if re.search(r'офис', lot_name, re.I) and not whole_offer.search(lot_name):
                missing_ids.append(lot)
            continue
        ids.setdefault(lot_id.casefold(), []).append(lot)
    duplicate_groups = {lot_id: group for lot_id, group in ids.items() if len(group) > 1}
    for lot_id, group in duplicate_groups.items():
        for lot in group:
            lot['flags'] = ((lot.get('flags') + '; ') if lot.get('flags') else '') + f'повтор ID лота в корпусе: {lot_id}'
    for lot in missing_ids:
        lot['flags'] = ((lot.get('flags') + '; ') if lot.get('flags') else '') + 'ID лота не найден в источнике'
    if duplicate_groups:
        r.notes.append(f'повтор ID внутри корпуса: {len(duplicate_groups)} значений; проверить карточки')
    if missing_ids:
        r.notes.append(f'ID лота отсутствует у офисных карточек: {len(missing_ids)}')
    bad = 0
    for lot in r.lots:
        m2 = lot.get('price_m2')
        if m2 and not (M2_MIN <= m2 <= M2_MAX):
            lot['flags'] = ((lot['flags'] + '; ') if lot['flags'] else '') + f'₽/м² вне коридора {M2_MIN:,}–{M2_MAX:,}'.replace(',', ' ')
            bad += 1
    if bad:
        r.notes.append(f'{bad} лотов с ₽/м² вне разумного коридора: проверить разбор цены/площади')
    if prev and prev.get('lots'):
        pn = len(prev['lots'])
        if pn and abs(n - pn) / pn > 0.3:
            r.notes.append(f'число лотов изменилось сильно относительно прошлой выгрузки от {_fmt_date(prev["date"])}: {pn} -> {n}')
        a = [l['price_m2'] for l in prev['lots'] if l.get('price_m2')]
        b = [l['price_m2'] for l in r.lots if l.get('price_m2')]
        if len(a) >= 3 and len(b) >= 3:
            ma, mb = statistics.median(a), statistics.median(b)
            if abs(mb - ma) / ma > 0.25:
                r.notes.append(f'медианный ₽/м² изменился на {round((mb - ma) / ma * 100)}% с прошлой выгрузки ({round(ma):,} -> {round(mb):,})'.replace(',', ' '))


def _run_one(t, dead=False, attempts=2):
    # Do not call a parser when its host failed the TCP preflight. Several adapters
    # retry internally with long timeouts, so the former "one attempt" still took
    # minutes before the engine could fall back to the last snapshot.
    if dead:
        r = Result(t)
        r.error = 'домен не отвечает (проверка связи)'
        return r
    # Most adapters retry their own requests; keep the outer retry budget small.
    for attempt in range(attempts):
        try:
            r = importlib.import_module(t['site']).run(t)
        except Exception as e:                      # noqa: BLE001 - парсер не должен ронять весь запуск
            r = Result(t)
            r.error = f'сбой парсера: {e}'
        if not r.error or getattr(r, 'no_retry', False):
            break
        time.sleep(4 * (attempt + 1))
    return r


def run_targets(targets, on_update=None):
    """Запустить парсеры для targets (элементы targets.T). on_update(key, state, result|None) для прогресса.
    Перед запуском проверяется связь с доменами (мёртвые не мучаем повторами), после — контроль аномалий;
    если сайт не ответил, берётся последняя удачная выгрузка с пометкой «устарело»."""
    targets = list(targets)
    if 'browser' in sys.modules:
        sys.modules['browser'].clear_render_cache()
    if 'coldy' in sys.modules:
        sys.modules['coldy'].clear_catalog_cache()
    emit = on_update or (lambda *a: None)
    alive = preflight(targets)
    # Сбой сети, прокси или DNS среды запуска может сделать недоступными сразу все сайты.
    # Не превращаем такой общий сбой в сотню ошибок проектов и строк со старыми данными.
    checked_hosts = len(alive)
    failed_hosts = sum(not ok for ok in alive.values())
    if checked_hosts >= 10 and failed_hosts / checked_hosts >= 0.9:
        raise NetworkPreflightError(
            f'Сетевая проверка Python не прошла для {failed_hosts} из {checked_hosts} доменов. '
            'Похоже на ограничение сети среды запуска; парсеры не запускались, '
            'устаревшие снимки не подставлялись. Запустите из среды с доступом к сайтам.'
        )
    dead = lambda t: not alive.get(urlparse(t['url']).hostname, True)     # noqa: E731
    results = {}
    prevs = {key_of(t['project_id'], t['sub_id']): load_last(t) for t in targets}

    def finish(k, r):
        r.prev = prevs[k]
        results[k] = r
        if r.error:
            r = stale_fallback(r)
            results[k] = r
        else:
            check_anomalies(r, prevs[k])
            save_last(r)
        emit(k, 'stale' if getattr(r, 'stale', None) else 'error' if r.error else 'done', r)

    def work(t):
        k = key_of(t['project_id'], t['sub_id'])
        emit(k, 'running', None)
        r = _run_one(t, dead(t))
        results[k] = r
        if r.error:
            emit(k, 'error', r)               # промежуточно: покажем ошибку, второй проход ещё впереди
        else:
            finish(k, r)
        return k

    with cf.ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(work, targets))
    # второй проход: упавшие корпуса по одному, когда нагрузка спала (мёртвые домены пропускаем)
    for t in targets:
        k = key_of(t['project_id'], t['sub_id'])
        if results[k].error:
            if not getattr(results[k], 'no_retry', False) and not dead(t):
                emit(k, 'retry', None)
                time.sleep(8)
                r2 = _run_one(t, attempts=1)
                if not r2.error:
                    r2.notes.append('получено со второго прохода')
                    results[k] = r2
            finish(k, results[k])
    return [results[key_of(t['project_id'], t['sub_id'])] for t in targets]


def _lot_key(lot):
    if lot.get('lot_id'):
        return ('id', str(lot['lot_id']))
    return ('fa', lot.get('floor'), round(lot['area'], 1) if lot.get('area') else None)


def compare_runs(results):
    """Сравнение каждого корпуса с его прошлой удачной выгрузкой (r.prev, своя дата у каждого корпуса)."""
    rows, dates = [], []
    for r in results:
        if r.error or r.stale or incomplete(r) or not r.prev or not r.prev.get('lots'):
            continue
        dates.append(r.prev['date'])
        old = {_lot_key(l): l for l in r.prev['lots']}
        new = {_lot_key(l): l for l in r.lots}
        t = r.t
        head = [t['project_id'], t['sub_id'], t['project'], t['corpus']]
        for lk, lot in new.items():
            o = old.get(lk)
            if not o:
                rows.append(['новый'] + head + [lot['lot_id'], lot['area'], lot['floor'], None, lot['price_total'], None])
            elif o.get('price_total') and lot.get('price_total') and abs(o['price_total'] - lot['price_total']) / o['price_total'] > 0.005:
                rows.append(['цена изменилась'] + head + [lot['lot_id'], lot['area'], lot['floor'], o['price_total'], lot['price_total'],
                                                          round((lot['price_total'] - o['price_total']) / o['price_total'] * 100, 1)])
        for lk, o in old.items():
            if lk not in new:
                rows.append(['ушёл из продажи'] + head + [o['lot_id'], o['area'], o['floor'], o['price_total'], None, None])
    return rows, (min(dates) if dates else None)


def add_compare_sheet(table_path, rows, prev_date):
    """Лист со сравнением: у каждого корпуса своя прошлая дата, в названии самая ранняя."""
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.load_workbook(table_path)
    ws = wb.create_sheet(f'Сравнение с {_fmt_date(prev_date)}'[:31])
    ws.append(['Что', 'ID проекта', 'SubID', 'Проект', 'Корпус', 'ID лота', 'Площадь', 'Этаж', 'Цена раньше', 'Цена сейчас', 'Изменение, %'])
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in sorted(rows, key=lambda x: (x[1], x[2], x[0])):
        ws.append(r)
    ws.freeze_panes = 'A2'
    wb.save(table_path)


def write_raw(results, path):
    """Сырой xlsx: лист «Лоты (сырые)» + «Отчёт» (сверка с Q3)."""
    import openpyxl
    from openpyxl.styles import Font
    ensure_registry()
    q3 = {}
    with open(HERE / 'registry_q3.csv', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f, delimiter=';'):
            q3[(int(r['project_id']), normalize_sub_id(r['sub_id']))] = (int(r['q3_lots']), float(r['q3_area']))
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Лоты (сырые)'
    ws.append(FIELDS)
    rep = wb.create_sheet('Отчёт')
    rep.append(['ID проекта', 'SubID', 'Проект', 'Корпус', 'Лотов сейчас', 'Лотов Q3', 'Площадь сейчас',
                'Площадь Q3', 'Без цены', 'Без площади', 'Замечание',
                'Без данных об отделке', 'Без данных о террасе', 'Терраса подтверждена'])
    for sh in (ws, rep):
        for c in sh[1]:
            c.font = Font(bold=True)
    for r in results:
        for lot in r.lots:
            metadata = lot.get('object_metadata')
            if isinstance(metadata, dict):
                lot = {**lot, 'object_metadata': json.dumps(metadata, ensure_ascii=False)}
            ws.append([lot.get(f) for f in FIELDS])
        n = len(r.lots)
        area = sum(lot['area'] or 0 for lot in r.lots)
        q = q3.get((int(r.t['project_id']), r.t['sub_id']), (None, None))
        msg = []
        if r.error:
            msg.append('ОШИБКА: ' + r.error)
        elif n == 0:
            msg.append('0 лотов: проверить вручную')
        elif q[0] and abs(n - q[0]) / q[0] > 0.3:
            msg.append(f'число лотов изменилось сильно (Q3 {q[0]} -> {n})')
        msg += r.notes
        rep.append([r.t['project_id'], r.t['sub_id'], r.t['project'], r.t['corpus'], n, q[0], round(area, 1), q[1],
                    sum(1 for lot in r.lots if not lot['price_total']), sum(1 for lot in r.lots if not lot['area']),
                    '; '.join(msg),
                    sum(not lot.get('finish') for lot in r.lots),
                    sum(lot.get('terrace') is None for lot in r.lots),
                    sum(bool(lot.get('terrace')) and lot.get('terrace') != 'нет' for lot in r.lots)])
    ws.freeze_panes = 'A2'
    wb.save(path)


def export(results, label=''):
    """Результаты -> (сырой xlsx, таблица 41 колонка). Возвращает имена файлов в out/ и сводку."""
    import build_39
    OUT.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().strftime('%d.%m.%Y_%H%M')
    raw = OUT / f'lots_raw_{stamp}{label}.xlsx'
    write_raw(results, raw)
    table, st = build_39.build(str(raw), OUT / f'Лоты_41_колонка_{stamp}{label}.xlsx')
    rows, pdate = compare_runs(results)
    if pdate:
        add_compare_sheet(table, rows, pdate)
        c = collections.Counter(r[0] for r in rows)
        st['prev_run'] = {'date': _fmt_date(pdate), 'новый': c['новый'], 'цена изменилась': c['цена изменилась'], 'ушёл из продажи': c['ушёл из продажи']}
    return raw.name, Path(table).name, st


def summary(results):
    return {'buildings': len(results), 'ok': sum(1 for r in results if not r.error),
            'errors': sum(1 for r in results if r.error), 'stale': sum(1 for r in results if r.stale), 'lots': sum(len(r.lots) for r in results),
            'no_price': sum(1 for r in results for lot in r.lots if not lot['price_total']),
            'no_area': sum(1 for r in results for lot in r.lots if not lot['area'])}


TERRACE_SOURCE = {'stone': 'Поле terrace в карточке STONE', 'level': 'Поле terrace в каталоге Level',
                  'chalet': 'Параметры и описание конкретного офиса', 'forma': 'Поле terrasaForma в карточке',
                  'euler': 'Инфографика конкретного офиса «Эйлера»',
                  'upside_business': 'Поле TERRACE_SIZE', 'sminex_manual': 'Сохранённый фильтр Sminex',
                  'auto': 'Поля и преимущества лота, извлечённые автоматически'}
TERRACE_REVIEW_SITES = {'sminex_manual', 'mr_api', 'mr_price_pdf', 'manual_csv', 'manual_lots', 'auto', 'roomfi'}


def terrace_review_reason(result, lot, today):
    if not lot.get('terrace') or lot.get('terrace') == 'нет':
        return 'Терраса не подтверждена источником'
    if result.error or result.stale or lot.get('collected') != today:
        return 'Требуется повторная проверка наличия'
    if result.t['site'] in TERRACE_REVIEW_SITES:
        return 'Требуется проверка карточки по исходному источнику'
    if lot.get('status') != 'В продаже':
        return lot.get('status') or 'Статус продажи не подтверждён'
    if 'забронирован' in (lot.get('flags') or '').casefold():
        return 'Забронирован'
    return None


def export_terraces(results):
    """Только лоты с террасой -> out/Террасы_<дата>.xlsx: лист лотов, сводка по корпусам и покрытие источников."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    from build_39 import collected_date
    OUT.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().strftime('%d.%m.%Y_%H%M')
    path = OUT / f'Террасы_{stamp}.xlsx'
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Лоты с террасами'
    head = ['Проект', 'Корпус', 'Лот', 'Площадь, м²', 'Есть терраса', 'Площадь террасы, м²', 'Этаж', 'Отделка',
            'Цена, ₽', 'Цена, ₽/м²', 'Ссылка', 'Дата выгрузки', 'Пометки', 'Основание', 'Статус проверки',
            'Ссылка на подтверждение']
    ws.append(head)
    review = wb.create_sheet('Требуют проверки')
    review.append(head)
    rows, review_rows = [], []
    today = datetime.date.today().isoformat()
    counts = collections.defaultdict(list)
    for r in results:
        for lot in r.lots:
            terrace = lot.get('terrace')
            evidence = lot.get('terrace_evidence')
            if terrace == 'нет':
                continue
            if not terrace and not evidence:
                continue
            reason = terrace_review_reason(r, lot, today)
            row = [lot['project'], lot['corpus'], lot['lot_id'], lot['area'], 'да' if terrace else None,
                   terrace if isinstance(terrace, (int, float)) else None, lot['floor'], lot['finish'],
                   lot['price_total'], lot['price_m2'], lot['url'], collected_date(lot['collected']), lot['flags'],
                   evidence or TERRACE_SOURCE.get(r.t['site']), reason or 'В продаже',
                   lot.get('terrace_source') or lot['url']]
            if reason:
                review_rows.append(row)
            else:
                rows.append(row)
            counts[key_of(r.t['project_id'], r.t['sub_id'])].append((lot, reason))
    rows.sort(key=lambda x: (str(x[0]), str(x[1]), -(x[3] or 0)))
    for x in rows:
        ws.append(x)
    for x in review_rows:
        review.append(x)
    ws2 = wb.create_sheet('Сводка по корпусам')
    ws2.append(['Проект', 'Корпус', 'Лотов в выгрузке', 'С террасой', 'Площадь лотов с террасой, м²',
                'Площадь террас, м²', 'Источник признака террасы', 'Замечание', 'Требуют проверки'])
    for r in results:
        relevant = counts[key_of(r.t['project_id'], r.t['sub_id'])]
        n = [lot for lot, reason in relevant if not reason]
        src = TERRACE_SOURCE.get(r.t['site'], 'Признак террасы не проверен')
        if r.t.get('terrace_plans'):
            src = 'Сверка с официальным планом конкретного офиса'
        ws2.append([r.t['project'], r.t['corpus'], len(r.lots), len(n), round(sum(x['area'] or 0 for x in n), 1) or None,
                    round(sum(x['terrace'] for x in n if isinstance(x['terrace'], (int, float))), 1) or None, src,
                    ('ОШИБКА: ' + r.error) if r.error else ('; '.join(r.notes)[:200] or None),
                    sum(bool(reason) for _, reason in relevant)])
    for w in (ws, review, ws2):
        for c in w[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill('solid', fgColor='DDEBF7')
        w.freeze_panes = 'A2'
        w.auto_filter.ref = w.dimensions
        for col in 'ABCDEFGHIJKLM':
            w.column_dimensions[col].width = 18
    for w in (ws, review):
        w.column_dimensions['K'].width = 45
        w.column_dimensions['N'].width = 56
        w.column_dimensions['O'].width = 38
        w.column_dimensions['P'].width = 52
        for cell in w['L'][1:]:
            cell.number_format = 'dd.mm.yyyy'
        for column in ('K', 'P'):
            for cell in w[column][1:]:
                if isinstance(cell.value, str) and cell.value.startswith(('https://', 'http://')):
                    cell.hyperlink = cell.value
                    cell.style = 'Hyperlink'
    wb.save(path)
    return path.name, len(rows)


# Корпуса без своего парсера, но со ссылкой на сайт застройщика — универсальный сборщик (sites/auto.py).
# Сайты с защитой от ботов (403) не трогаем: обход запрещён правилами проекта.
AUTO_SKIP = ('mr-group.ru', 'cian.ru')


def add_auto_targets():
    have = {key_of(t['project_id'], t['sub_id']) for t in T}
    with open_registry() as f:
        for r in csv.DictReader(f, delimiter=';'):
            m = re.match(r'https?://\S+', (r['url'] or '').strip())
            if not m or not r['domain'] or any(d in r['domain'] for d in AUTO_SKIP) or key_of(r['project_id'], r['sub_id']) in have:
                continue
            T.append(dict(site='auto', auto=True, project_id=int(r['project_id']), sub_id=normalize_sub_id(r['sub_id']), project=r['project'],
                          corpus=r['corpus'], url=m.group(0)))
            have.add(key_of(r['project_id'], r['sub_id']))
    # Public URLs let cloud runners discover the same review-only targets without a private workbook.
    public_targets = HERE / 'public_auto_targets.json'
    if public_targets.exists():
        for t in json.loads(public_targets.read_text(encoding='utf-8')):
            k = key_of(t['project_id'], t['sub_id'])
            if k not in have:
                T.append(dict(t, site='auto', auto=True))
                have.add(k)


add_auto_targets()


if __name__ == '__main__':
    import os
    args = sys.argv[1:]
    if '--interactive' in args:
        os.environ['OFFICE_INTERACTIVE_BROWSER'] = '1'
        args.remove('--interactive')
    if not args:
        print(__doc__)
        sys.exit(0)
    terr_only = '--terraces' in args
    args = [a for a in args if a != '--terraces'] or (['--all'] if terr_only else [])
    chosen = T if args == ['--all'] else [t for t in T if key_of(t['project_id'], t['sub_id']) in args]
    if not chosen:
        sys.exit('Нет парсеров для указанных корпусов')
    from broker_recovery import remind_official_sources
    remind_official_sources()
    try:
        res = run_targets(chosen, lambda k, s, r: print(k, s, (len(r.lots) if r else '')))
    except NetworkPreflightError as e:
        sys.exit(str(e))
    if terr_only:
        name, n = export_terraces(res)
        print(summary(res))
        print('Лотов с террасой:', n, '. Файл в', OUT, ':', name)
        sys.exit(0)
    raw, table, st = export(res, '' if args == ['--all'] else '_выборка')
    print(summary(res))
    print('Файлы в', OUT, ':', raw, table)
