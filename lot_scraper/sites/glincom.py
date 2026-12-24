"""glincom.com/solo-office/plans (Solo): этажи рисует скрипт (SVG, лот = <g class="room-item active|sold" data-room-id>),
данные лота (этаж, статус, площадь, цена) отдаёт /src/ajax/get_room_info.php?room_id=...&logo=...&logo_plan=... (HTML-фрагмент).
Запрос с голым room_id вне страницы данных не возвращает, поэтому читаем фрагменты изнутри открытой страницы (fetch).
Берём только room-item active (в продаже); sold пропускаем."""
import os, re, html
from urllib.parse import urlencode
from core import num, Result
from lot_attributes import structured_fields

NAME = re.compile(r'Помещение\s+([\d.]+)')


def parse_detail(fragment):
    t = re.sub(r'<script.*?</script>|<style.*?</style>', '', fragment, flags=re.S)
    t = html.unescape(re.sub(r'<[^>]+>', '|', t)).replace('\xa0', ' ')
    t = re.sub(r'\s+', ' ', t)
    t = re.sub(r'(\| ?)+', '|', t)

    def g(label):
        m = re.search(r'(?:^|\|)\s*' + label + r'\s*\|\s*([^|]+)', t, re.I)
        return m.group(1).strip() if m else None
    n = NAME.search(t)
    area = re.search(r'площадь\s*\|\s*([\d ]+[.,]?\d*)\s*кв', t)
    price = re.search(r'\|\s*цена\s*\|\s*([\d ]+?)\s*руб', t)
    pm = re.search(r'цена за кв\. м\s*\|\s*([\d ]+?)\s*руб', t)
    fl = g('этаж')
    return dict(number=n.group(1) if n else None, floor=int(fl) if fl and fl.lstrip('-').isdigit() else None,
                status=g('статус'), area=num(area.group(1)) if area else None, price=num(price.group(1)) if price else None,
                price_m2=num(pm.group(1)) if pm else None,
                attributes={key: value for label, key in [('отделка', 'finish'), ('терраса', 'terrace'),
                            ('площадь террасы', 'terrace_area')] if (value := g(label))})


def _fetch_all(url):
    from playwright.sync_api import sync_playwright
    proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    with sync_playwright() as p:
        from interactive_browser import goto_with_manual, launch_options
        b = p.chromium.launch(proxy={'server': proxy} if proxy else None, **launch_options())
        pg = b.new_page()
        try:
            goto_with_manual(pg, url, wait_until='domcontentloaded', timeout=60000)
            pg.wait_for_selector('.room-item', state='attached', timeout=40000)
            pg.wait_for_timeout(2500)
            rooms = pg.evaluate("""() => [...document.querySelectorAll('g.room-item')].map(g => ({
                id: g.dataset.roomId, cls: g.getAttribute('class'), logo: g.dataset.logo || '', plan: g.dataset.logo_plan || ''}))""")
            out, queries = {}, {}
            for r in rooms:
                if 'sold' in r['cls'] or not r['id'] or r['id'] in queries:
                    continue
                queries[r['id']] = '/src/ajax/get_room_info.php?' + urlencode(
                    {'room_id': r['id'], 'logo': r['logo'], 'logo_plan': r['plan']})
            items = list(queries.items())
            for start in range(0, len(items), 4):
                batch = items[start:start + 4]
                fragments = pg.evaluate("""async urls => Promise.all(urls.map(async url => {
                    try {
                        const response = await fetch(url, {signal: AbortSignal.timeout(20000)});
                        return response.ok ? await response.text() : '';
                    } catch (_) { return ''; }
                }))""", [url for _, url in batch])
                out.update((rid, fragment) for (rid, _), fragment in zip(batch, fragments))
            return len(rooms), out
        finally:
            b.close()


def run(t):
    r = Result(t)
    try:
        total, frags = _fetch_all(t['url'])
    except Exception as e:                           # noqa: BLE001
        r.error = f'{type(e).__name__}: {str(e)[:120]}'
        return r
    bad = 0
    for rid, frag in frags.items():
        d = parse_detail(frag)
        if not (d['area'] and d['number'] and d['status']):
            bad += 1
            continue
        if d['status'].strip().casefold() not in ('в продаже', 'продажа'):
            continue
        r.add(**structured_fields(d['attributes'], t['url']),
              lot_id=d['number'], lot_name='Офис', area=d['area'], floor=d['floor'], status='В продаже', price_total=d['price'],
              price_m2=d['price_m2'], url=t['url'])
    r.notes.append(f'на странице {total} помещений, не продано {len(frags)}')
    if bad:
        r.notes.append(f'не разобраны данные у {bad} помещений')
        r.notes.append('выгрузка неполная: отсутствуют данные или статус помещений')
        if bad == len(frags):
            r.error = 'данные помещений не получены (вёрстка могла измениться)'
    return r
