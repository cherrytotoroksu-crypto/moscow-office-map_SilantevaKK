"""chalet40.moscow/office/<корпус>: список помещений корпуса и страница каждого лота (HTML). Раньше брали Google-таблицу застройщика,
но она расходилась с сайтом (площади, состав лотов), поэтому читаем сами страницы сайта.
Площадь и цена: список «Другие помещения» (площадь) и «N ₽ / м²» + «итого ₽» на странице лота; площадь × цена за м² = итого (сверяем).
Терраса: поле «Терраса…» на странице лота. Забронированный лот: «Забронировано», цены на странице нет.
Не берём: СПА (не офис). Текст страницы разбираем регулярками, поэтому при смене вёрстки лоты не выгрузятся (ошибка), а не уйдут неверными."""
import re, html
from bs4 import BeautifulSoup
from core import get, num, terr, Result

BASE = 'https://chalet40.moscow'
SKIP = ('spa',)


def _text(h):
    h = re.sub(r'<(script|style|nav|dialog)\b.*?</\1>', ' ', h, flags=re.S | re.I)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h))).strip()


def _terrace_metrics(raw):
    soup = BeautifulSoup(raw, 'lxml')
    lot = soup.select_one('main .property-layout')
    if not lot:
        return None, None
    description = ' '.join(x.get_text(' ', strip=True) for x in lot.select('figcaption.lot-description'))
    areas = {}
    for metric in lot.select('.property-details .metric'):
        label = metric.select_one('dt.metric-label')
        value = metric.select_one('dd.metric-value')
        if not label or not value:
            continue
        key = label.get_text(' ', strip=True).casefold()
        if key == 'терраса' or (key == 'терраса на кровле' and re.search(r'собственн\w+ террас', description, re.I)):
            text = value.get_text(' ', strip=True)
            area = terr(text)
            if isinstance(area, (int, float)):
                areas[key] = (area, text)
    if areas:
        return round(sum(a for a, _ in areas.values()), 2), '. '.join(f'{key.capitalize()} {s}' for key, (_, s) in areas.items())
    if re.search(r'с (?:собственной |приватной )?террасой', description, re.I):
        return 'да', description
    return None, None


def run(t):
    r = Result(t)
    sec = t['chalet_section']
    try:
        lst = get(f'{BASE}/office/{sec}').content.decode('utf-8', 'replace')
    except Exception as e:                           # noqa: BLE001
        r.error = f'{type(e).__name__}: {str(e)[:150]}'
        return r
    slugs = []
    for m in re.finditer(r'href="(?:https://chalet40\.moscow)?/office/' + sec + r'/([a-z0-9\-]+)"', lst):
        if m.group(1) not in slugs:
            slugs.append(m.group(1))
    if not slugs:
        r.error = 'на странице корпуса не найдено ссылок на лоты (верстка изменилась?)'
        return r
    skipped = []
    for s in slugs:
        if s in SKIP:
            skipped.append(s)
            continue
        url = f'{BASE}/office/{sec}/{s}'
        try:
            raw = get(url).content.decode('utf-8', 'replace')
            x = _text(raw)
        except Exception as e:                       # noqa: BLE001
            r.notes.append(f'{s}: не открылась ({type(e).__name__})')
            continue
        m_main = re.search(r'Общая площадь лота\s*([\d,.]+)\s*м', x)
        m_name = re.search(r'Архитектура проекта · визуализация\s*(\S+)', x)
        m_floor = re.search(r'Этаж\s*([\d–\-]+)', x)
        terrace, terrace_evidence = _terrace_metrics(raw)
        m_ppm = re.search(r'([\d ]+)\s*₽ / м²', x)
        m_tot = re.search(r'([\d ]{6,})\s*₽ \(включая НДС\)', x)
        booked = 'Забронировано' in x
        name = (m_name.group(1) if m_name else s.capitalize())
        # площадь для сверки с ценой: из списка «Name N м²» на странице корпуса
        ml = re.search(r'<title>[^<]*?[—–-]\s*([\d,.]+)\s*м', raw)
        area = num(ml.group(1)) if ml else (num(m_main.group(1)) if m_main else None)
        ppm, tot = (num(m_ppm.group(1)) if m_ppm else None), (num(m_tot.group(1)) if m_tot else None)
        flags = []
        if m_main and area and isinstance(terrace, (int, float)) and abs(num(m_main.group(1)) - area - terrace) < 0.6:
            flags.append(f'общая площадь лота с террасой {m_main.group(1)} м²; цена считана от площади без террасы ({area} м²)')
        elif m_main and area and abs(num(m_main.group(1)) - area) > 0.5:
            flags.append(f'площадь расходится: список {area} м², страница лота {m_main.group(1)} м²')
        if tot and ppm and area and abs(tot - area * ppm) > 2e5:
            flags.append('цена и ₽/м² не сходятся с площадью')
        if not booked and not tot:
            flags.append('цены на странице нет')
        fl = m_floor.group(1) if m_floor else None
        r.add(lot_id=s, lot_name=name, area=area, floor=num(fl) if fl and fl.isdigit() else None, status='Забронирован' if booked else 'В продаже',
              price_total=tot, price_m2=ppm, url=url, flags='; '.join(flags + (['этаж: ' + fl] if fl and not fl.isdigit() else [])) or None,
              terrace=terrace, terrace_evidence=terrace_evidence)
    if skipped:
        r.notes.append('не взято (не офис): ' + ', '.join(skipped))
    return r
