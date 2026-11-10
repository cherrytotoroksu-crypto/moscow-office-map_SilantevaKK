"""sminex.com/podbor-nedvizhimosti: список лотов грузится из закрытого для скриптов API, поэтому страницу сохраняет человек
(Chrome: «Сохранить как» → «Веб-страница, полностью»; перед сохранением прокрутить список до конца, чтобы подгрузились все карточки).
Читаем manual/sminex/*.html. Карточка: тип, площадь (на сайте округлена до м²), проект, номер, этаж, потолки, цена (млн/млрд ₽), ₽/м².
Без цены = «Забронировано»: не берём. Террасу карточка не показывает (только в подсказке при наведении), поэтому её даёт фильтр сайта:
страница, сохранённая с включённым фильтром «Преимущества → Терраса», кладётся в файл с 'terrace' в имени (например luzhnetskiy_terrace.html);
все лоты оттуда получают terrace='да'. Нужен beautifulsoup4 + lxml.
В target: sminex_project='Лужнецкий' (название проекта на карточке)."""
import re, glob
from pathlib import Path
from core import num, Result

BASE = Path(__file__).resolve().parent.parent / 'manual' / 'sminex'


def _money(s):
    m = re.search(r'([\d\s]+[.,]?\d*)\s*(млрд|млн|тыс)', s or '')
    if not m:
        return None
    v = num(m.group(1).replace(' ', '').replace('\xa0', ''))
    return v * {'млрд': 1e9, 'млн': 1e6, 'тыс': 1e3}[m.group(2)] if v is not None else None


def parse_file(path):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(Path(path).read_text(encoding='utf-8', errors='ignore'), 'lxml')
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
                         total=total, ppm=ppm, ceiling=field.get('потолки'), url=a['href'])
    return out


def run(t):
    r = Result(t)
    files = sorted(glob.glob(str(BASE / '*.html')))
    if not files:
        r.error = 'нет сохранённых страниц в manual/sminex/ (сохранить список с сайта и положить туда)'
        return r
    lots, terr_codes, seen_files = {}, set(), 0
    for f in files:
        got = parse_file(f)
        seen_files += 1
        for code, x in got.items():
            lots.setdefault(code, x)
            if 'terrace' in Path(f).name.lower():
                terr_codes.add(code)
    mine = [x for x in lots.values() if x['project'] == t['sminex_project']]
    for x in sorted(mine, key=lambda x: (x['floor'] or 0, x['number'] or '')):
        if not x['total']:
            continue                                     # «Забронировано»: цены нет
        r.add(lot_id=x['number'], lot_name='Офис', area=x['area'], floor=x['floor'], status='В продаже', price_total=x['total'],
              price_m2=x['ppm'], url=x['url'], terrace='да' if x['code'] in terr_codes else None,
              flags='сохранённая страница; площадь на сайте округлена до м²' + ('' if terr_codes else '; террасы: нужна страница с фильтром «Терраса»'))
    skipped = len([x for x in lots.values() if x['project'] == t['sminex_project'] and not x['total']])
    r.notes.append(f'файлов {seen_files}, карточек проекта {len(mine)}, без цены (бронь) {skipped}')
    if not mine:
        r.error = f'в сохранённых страницах нет карточек проекта «{t["sminex_project"]}»'
    return r
