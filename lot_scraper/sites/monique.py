"""Платформа «Monique/Ida» (KORP, Плюс Девелопмент / РЕ:ПОРТ): список карточек отрисовывается скриптом (16 на странице,
остальные по кнопке «Показать ещё»). Открываем страницу обычным Chromium, догружаем, разбираем текст карточек.
В карточке: № помещения, этаж X/Y, площадь, цена до скидки и цена со скидкой (если скидка), ₽/м². Счётчик «Смотреть N объектов» —
контрольное число: если карточек меньше, корпус помечается ошибкой (неполная выгрузка не подсовывается)."""
import os, re
from core import num, Result

MORE = re.compile(r'(показать|загрузить)\s+ещ', re.I)


def _squash(text):
    t = text.replace('\xa0', ' ').replace('&nbsp;', ' ')
    t = re.sub(r'[ \t\r\f\v]+', ' ', t)
    t = re.sub(r'\s*\n\s*', '|', t)
    return re.sub(r'\|+', '|', t)


def parse_text(text):
    """Из текста страницы -> [(номер, этаж, тип, площадь, цена_до, цена, цена_м2, хвост)] по каждой карточке «№ ...»."""
    t = _squash(text)
    out = []
    for p in re.split(r'(?=№\s*[^|]{1,30}\|)', t)[1:]:
        p = p[:400]
        mn = re.match(r'№\s*([^|]+?)\s*\|', p)
        fl = re.search(r'Этаж\s*(-?\d+)', p)
        ar = re.search(r'\|\s*([\d]+[.,]?\d*)\s*м\s*\|?\s*2', p)
        pm = re.search(r'или\s*([\d ]+?)\s*\|?\s*руб', p)
        prices = [num(x) for x in re.findall(r'(\d[\d ]{4,}?)\s*\|?\s*руб\.', p.split('или')[0])]
        kind = re.search(r'\|\s*(Офис[^|]*|[^|]*помещени[^|]*|[^|]*Здание[^|]*)\|', p)
        if not (mn and fl and ar and prices):
            continue
        out.append((mn.group(1).strip(), int(fl.group(1)), kind.group(1).strip() if kind else 'Офис', num(ar.group(1)),
                    prices[0], prices[1] if len(prices) > 1 else prices[0], num(pm.group(1)) if pm else None, p[-60:]))
    return out


def _render(url):
    from playwright.sync_api import sync_playwright
    proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    with sync_playwright() as p:
        b = p.chromium.launch(proxy={'server': proxy} if proxy else None)
        pg = b.new_page()
        try:
            pg.goto(url, wait_until='domcontentloaded', timeout=60000)
            pg.wait_for_selector('[class$="Realty__Commercial__Item__wrapper"]', timeout=40000)
            prev = -1
            for _ in range(60):
                pg.mouse.wheel(0, 5000)
                pg.wait_for_timeout(900)
                n = len(pg.query_selector_all('[class$="Realty__Commercial__Item__wrapper"]'))
                btn = next((e for e in pg.query_selector_all('button, a') if e.is_visible() and MORE.search((e.inner_text() or ''))), None)
                if btn:
                    try:
                        btn.click(timeout=3000)
                        pg.wait_for_timeout(1500)
                        continue
                    except Exception:                    # noqa: BLE001
                        pass
                if n == prev:
                    break
                prev = n
            cards = [e.inner_text() for e in pg.query_selector_all('[class$="Realty__Commercial__Item__wrapper"]')]
            return pg.inner_text('body'), cards
        finally:
            b.close()


def run(t):
    r = Result(t)
    try:
        text, dom_cards = _render(t['url'])
    except Exception as e:                           # noqa: BLE001
        r.error = f'{type(e).__name__}: {str(e)[:120]}'
        return r
    cards = parse_text(text)
    got = {c[0] for c in cards}
    lost = [c for c in dom_cards if not any(f'№ {g}' in c.replace(' ', ' ') for g in got)]
    for c in lost[:3]:                               # карточки, которые не разобрались: показываем текст, чтобы поправить разбор
        r.notes.append('не разобрана карточка: ' + re.sub(r'\s+', ' ', c)[:160])
    m = re.search(r'Смотреть\s+(\d+)\s+объект', text)
    expected = int(m.group(1)) if m else None
    for num_, floor, kind, area, p_old, p_new, pm2, tail in cards:
        if 'офис' not in kind.lower():
            continue
        flags = []
        if p_old and p_new and p_old != p_new:
            flags.append(f"цена до скидки {p_old:,.0f} ₽".replace(',', ' '))
        r.add(lot_id=num_, lot_name='Офис', area=area, floor=floor, status='В продаже', price_total=p_new, price_m2=pm2,
              url=t['url'], flags='; '.join(flags) or None)
    if expected is not None and expected != len(cards):
        r.notes.append(f'сайт заявил {expected}, разобрано карточек {len(cards)}')
        if len(cards) < expected:
            r.error = f'получено {len(cards)} из {expected}: не удалось догрузить список'
    return r
