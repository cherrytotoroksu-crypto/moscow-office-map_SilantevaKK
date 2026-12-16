"""Парсер списка Sminex: живой рендер через Chromium или сохранённые HTML-снимки.
Для Тишинского используем страницу визуального подбора и проверяем ожидаемые 13 офисных карточек.
Карточка: тип, площадь, проект, номер, этаж, потолки, цена, ₽/м².
Без цены = «Забронировано»: не берём. Террасу карточка не показывает (только в подсказке при наведении), поэтому её даёт фильтр сайта:
страница, сохранённая с включённым фильтром «Преимущества → Терраса», кладётся в файл с 'terrace' в имени (например luzhnetskiy_terrace.html);
все лоты оттуда получают terrace='да'. Нужен Playwright, beautifulsoup4 + lxml.
В target: sminex_project — точное название проекта на карточке."""
import re, glob
import subprocess, sys
from pathlib import Path
from core import num, Result

BASE = Path(__file__).resolve().parent.parent / 'manual' / 'sminex'


def _money(s):
    m = re.search(r'([\d\s]+[.,]?\d*)\s*(млрд|млн|тыс)', s or '')
    if not m:
        return None
    v = num(m.group(1).replace(' ', '').replace('\xa0', ''))
    return v * {'млрд': 1e9, 'млн': 1e6, 'тыс': 1e3}[m.group(2)] if v is not None else None


def parse_html(html):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, 'lxml')
    out = {}
    for c in soup.select('div[class*="RoompickerLotItem_card__"]'):
        a = c.select_one('a[href*="podbor-nedvizhimosti/"]')
        if not a:
            continue
        code = a['href'].rstrip('/').split('/')[-1]
        t = re.sub(r'\s+', ' ', c.get_text('|', strip=True).replace('\xa0', ' '))
        field = {}
        for m in re.finditer(r'\|([^|]+)\|(номер|корпус|этаж|потолки)\|', '|' + t):
            field[m.group(2)] = m.group(1).strip()
        area = re.search(r'([\d ]+[.,]?\d*)\s*м²\|', t)
        proj = c.select_one('[class*="projectName"]')
        prices = [x.get_text(' ', strip=True) for x in c.select('[class*="LowerSection_prices"] span')]
        total = _money(prices[0]) if prices else None
        ppm = _money(prices[1]) if len(prices) > 1 else None
        tip = [e.get('data-tooltip-content') for e in c.select('[data-tooltip-content]') if e.get('data-tooltip-content')]
        number = tip[0] if tip else field.get('номер')            # в подсказке полный номер («О22+О23+О24»), на карточке он обрезан
        out[code] = dict(code=code, project=proj.get_text(strip=True) if proj else None, number=number,
                         floor=num(field.get('этаж')), area=num(area.group(1)) if area else None,
                         total=total, ppm=ppm, ceiling=field.get('потолки'), url=a['href'],
                         terrace=bool(c.select('[class*="RoompickerLotTags"]') and
                                      any('террас' in e.get_text(' ', strip=True).casefold()
                                          for e in c.select('[class*="RoompickerLotTags"]'))))
    return out


def parse_file(path):
    return parse_html(Path(path).read_text(encoding='utf-8', errors='ignore'))


def _render_live(url):
    # Keep a stuck Playwright driver from holding the whole scheduled parser run open.
    root = Path(__file__).resolve().parent.parent
    code = ("import sys; from browser import render; "
            "sys.stdout.write(render(sys.argv[1], sys.argv[2], scroll=True, timeout=8000, wait_ms=300))")
    proc = subprocess.Popen([sys.executable, '-u', '-c', code, url,
                             'div[class*="RoompickerLotItem_card__"]'],
                            cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding='utf-8', errors='replace',
                            creationflags=getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0))
    try:
        stdout, stderr = proc.communicate(timeout=20)
    except subprocess.TimeoutExpired as exc:
        # Playwright may leave Chromium descendants holding the captured pipes open.
        try:
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(proc.pid)],
                           capture_output=True, timeout=5, check=False)
        except Exception:  # noqa: BLE001
            pass
        if proc.poll() is None:
            proc.kill()
        for stream in (proc.stdout, proc.stderr):
            if stream:
                stream.close()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        raise RuntimeError('Chromium не ответил за 20 секунд') from exc
    if proc.returncode:
        detail = (stderr or stdout or f'код {proc.returncode}').strip()[-500:]
        raise RuntimeError(f'Chromium завершился с ошибкой: {detail}')
    return stdout


def _saved_project(target):
    lots, terr_codes = {}, set()
    files = sorted(glob.glob(str(BASE / '*.html')))
    for f in files:
        for code, x in parse_file(f).items():
            if x['project'] != target['sminex_project']:
                continue
            lots.setdefault(code, x)
            if 'terrace' in Path(f).name.casefold():
                terr_codes.add(code)
    return lots, terr_codes, len(files)


def run(t):
    r = Result(t)
    terr_codes, seen_files = set(), 0
    if t.get('sminex_live'):
        expected = t.get('sminex_expected_lots')
        source_label = 'живая страница Sminex'
        static_note = None
        try:
            from core import get
            page = get(t['url'], timeout=8, retries=1)
            lots = parse_html(page.text)
            count = sum(x['project'] == t['sminex_project'] for x in lots.values())
            if expected and count != expected:
                static_note = f'обычный HTTP-ответ содержит {count} карточек проекта'
                lots = None
            else:
                source_label = 'HTML страницы Sminex'
        except Exception as exc:  # noqa: BLE001
            static_note = f'обычный HTTP-запрос: {exc}'
            lots = None
        if lots is None:
            try:
                html = _render_live(t['url'])
                lots = parse_html(html)
                source_label = 'живая страница Chromium'
            except Exception as exc:  # noqa: BLE001
                lots, terr_codes, seen_files = _saved_project(t)
                count = len(lots)
                if expected and count == expected:
                    source_label = 'сохранённые HTML Sminex'
                    r.stale = True
                else:
                    r.error = (f'не удалось загрузить список Sminex: {exc}; {static_note}; '
                               f'в локальных HTML найдено {count} из {expected or "неизвестно"} карточек')
                    r.no_retry = True
                    return r
        if expected:
            count = sum(x['project'] == t['sminex_project'] for x in lots.values())
            if count != expected:
                r.error = f'неполный список Sminex: ожидалось {expected} карточек, найдено {count}'
                r.no_retry = True
                return r
        if not seen_files:
            seen_files = 1
    else:
        r.stale = True
        files = sorted(glob.glob(str(BASE / '*.html')))
        if not files:
            r.error = 'нет сохранённых страниц в manual/sminex/'
            return r
        lots = {}
        for f in files:
            got = parse_file(f)
            seen_files += 1
            for code, x in got.items():
                lots.setdefault(code, x)
                if 'terrace' in Path(f).name.lower():
                    terr_codes.add(code)
    mine = [x for x in lots.values() if x['project'] == t['sminex_project']]
    expected = t.get('sminex_expected_lots')
    if expected and len(mine) != expected:
        r.error = f'неполный список Sminex: ожидалось {expected} карточек проекта, найдено {len(mine)}'
        r.notes.append(f'файлов/страниц {seen_files}')
        return r
    for x in sorted(mine, key=lambda x: (x['floor'] or 0, x['number'] or '')):
        if not x['total']:
            continue                                     # «Забронировано»: цены нет
        origin = source_label if t.get('sminex_live') else 'сохранённая страница'
        terrace_flag = 'да' if (x['terrace'] or x['code'] in terr_codes) else None
        r.add(lot_id=x['number'], lot_name='Офис', area=x['area'], floor=x['floor'], status='В продаже', price_total=x['total'],
              price_m2=x['ppm'], url=x['url'], terrace=terrace_flag,
              flags=origin + '; площадь на сайте округлена до м²' +
                    ('' if terrace_flag else '; террасы: нужна страница с фильтром «Терраса»'))
    skipped = len([x for x in lots.values() if x['project'] == t['sminex_project'] and not x['total']])
    r.notes.append(f'файлов {seen_files}, карточек проекта {len(mine)}, без цены (бронь) {skipped}')
    if not mine:
        r.error = f'в сохранённых страницах нет карточек проекта «{t["sminex_project"]}»'
    return r
