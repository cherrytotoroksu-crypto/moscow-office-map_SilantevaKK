"""pioneer.ru/commercial-offices: каталог офисов застройщика «Пионер» (Норд Гейт, ОПУС, Ostankino business park).
Список рисуется скриптом и виртуализирован: все предложения есть в странице как пустые <div class="ParamsCard" data-id="проект-корпус-секция-этаж-помещение">,
но содержимое (проект, корпус, этаж, площадь, цена) заполняется только у карточек, попавших в экран (ParamsCard-visible). Поэтому страницу прокручиваем и собираем карточки по data-id.
Число предложений сайт пишет в «N предложений»; если собрали меньше, это ошибка, а не частичная выгрузка.
Номера помещения в карточке нет: lot_id = data-id карточки. Корпус берём из колонки «Корпус»."""
import os, re, time
from core import num, Result

URL = 'https://pioneer.ru/commercial-offices?projectsType=offices'
_cache = {}

JS_READ = """() => [...document.querySelectorAll('.ParamsCard[data-id]')].map(c => ({
    id: c.dataset.id,
    project: (c.querySelector('.ParamsCard_col_pn .main') || {}).textContent || '',
    corpus: (c.querySelector('.ParamsCard_col.b') || {}).textContent || '',
    floor: (c.querySelector('.ParamsCard_col.f') || {}).textContent || '',
    area: (c.querySelector('.ParamsCard_col.sq') || {}).textContent || '',
    price: (c.querySelector('.ParamsCard_col.tc') || {}).textContent || ''}))"""


def _collect():
    if 'rows' in _cache:
        return _cache['rows']
    from playwright.sync_api import sync_playwright
    proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    with sync_playwright() as p:
        from interactive_browser import goto_with_manual, launch_options
        from timeout_policy import browser_timeout_ms
        b = p.chromium.launch(proxy={'server': proxy} if proxy else None, **launch_options())
        pg = b.new_page(viewport={'width': 1400, 'height': 900})
        try:
            goto_with_manual(pg, URL, wait_until='domcontentloaded', timeout=browser_timeout_ms(60000))
            pg.wait_for_selector('.ParamsCard', state='attached', timeout=browser_timeout_ms(40000))
            pg.wait_for_timeout(2500)
            body = pg.inner_text('body')
            m = re.search(r'(\d+)\s*предложени', body)
            claimed = int(m.group(1)) if m else None
            total_cards = pg.evaluate("() => document.querySelectorAll('.ParamsCard').length")
            rows, still = {}, 0
            for _ in range(80):
                before = len(rows)
                for r in pg.evaluate(JS_READ):
                    if r['id'] and r['project'].strip():
                        rows[r['id']] = r
                if claimed and len(rows) >= claimed:
                    break
                still = still + 1 if len(rows) == before else 0
                if still >= 6:
                    break
                pg.mouse.move(700, 600)
                pg.mouse.wheel(0, 500)
                pg.wait_for_timeout(350)
            _cache['rows'] = (rows, claimed, total_cards)
        finally:
            b.close()
    return _cache['rows']


def run(t):
    r = Result(t)
    try:
        rows, claimed, total_cards = _collect()
    except Exception as e:                           # noqa: BLE001
        r.error = f'{type(e).__name__}: {str(e)[:150]}'
        return r
    want = t['pioneer_project'].lower()
    wc = t.get('pioneer_corpus')
    for x in rows.values():
        if x['project'].strip().lower() != want:
            continue
        corp = re.sub(r'\D', '', x['corpus'])
        if wc is not None and corp != str(wc):
            continue
        area = num(re.sub(r'[^\d.,]', '', x['area'].replace('\xa0', ' ').split('м')[0]))
        price = num(re.sub(r'\D', '', x['price']))
        fl = re.sub(r'\D', '', x['floor'])
        r.add(lot_id=x['id'], lot_name='Офис', area=area, floor=int(fl) if fl else None, status='В продаже', price_total=price,
              price_m2=round(price / area) if price and area else None, url=URL,
              flags='источник: каталог pioneer.ru; номера помещения нет, lot_id = код карточки')
    if claimed and len(rows) < claimed:
        r.notes.append(f'сайт заявил {claimed} предложений, собрано {len(rows)} (карточек в странице {total_cards})')
        r.error = f'собрано {len(rows)} из {claimed} предложений каталога (виртуализированный список не прокрутился целиком)'
    return r
