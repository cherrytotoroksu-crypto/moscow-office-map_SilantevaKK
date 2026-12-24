"""Платформа «Monique/Ida» (KORP, Плюс Девелопмент / РЕ:ПОРТ): список карточек отрисовывается скриптом (16 на странице,
остальные по кнопке «Показать ещё»). Открываем страницу обычным Chromium, догружаем, разбираем текст карточек.
В карточке: № помещения, этаж X/Y, площадь, цена до скидки и цена со скидкой (если скидка), ₽/м². Счётчик «Смотреть N объектов» —
контрольное число: если карточек меньше, корпус помечается ошибкой (неполная выгрузка не подсовывается)."""
import os, re
from bs4 import BeautifulSoup
from core import get, num, Result
from finishes import finish_fields, normalize_finish

MORE = re.compile(r'(показать|загрузить)\s+ещ', re.I)
CARD_SELECTOR = '[class$="Realty__Commercial__Item__wrapper"], a.Monique__Realty__Commercial__Item'

KORP_PROJECT = '6c794e12-457e-499b-a35a-bc6433474b72'
KORP_MOLODEZHNAYA = '2aba5b11-40fa-4365-a539-ff5a43983f39'
KORP_ENDPOINT = '/api/commercial/filter/real-estates'


def korp_molodezhnaya_pages(fetch_page):
    """Read the scoped sale catalog, rejecting mixed projects and broken pagination."""
    filters = [
        {'id': 'status', 'type': 'system', 'filter_type': 'select', 'value': ['free']},
        {'id': 'complex_id', 'type': 'system', 'filter_type': 'select', 'value': [KORP_MOLODEZHNAYA]},
        {'id': 'offer_type', 'type': 'system', 'filter_type': 'select', 'value': ['sale']},
    ]
    rows, seen = [], set()
    for offset in range(0, 1600, 16):
        page = fetch_page({'project_id': KORP_PROJECT, 'filters': filters,
                           'order_by': None, 'limit': 16, 'offset': offset})
        if not isinstance(page, list) or len(page) > 16:
            raise ValueError('Некорректная страница каталога KORP')
        for item in page:
            if not isinstance(item, dict):
                raise ValueError('Некорректный лот KORP')
            name = re.sub(r'[\W_]+', '', str(item.get('complex_name') or '').casefold().replace('ё', 'е'))
            if (item.get('complex_id') != KORP_MOLODEZHNAYA or name != 'корпмолодежная'
                    or item.get('building_number') != 'К2' or item.get('status') != 'free'
                    or 'sale' not in (item.get('offer_types') or [])):
                raise ValueError('Не подтверждена принадлежность лота башне К2 КОРП.Молодёжная')
            uid = item.get('id')
            if not uid or uid in seen:
                raise ValueError('Повтор или отсутствие ID при пагинации KORP')
            seen.add(uid)
            rows.append(item)
        if len(page) < 16:
            return rows
    raise ValueError('Превышен предел пагинации KORP')


def run_korp_molodezhnaya(t):
    from playwright.sync_api import sync_playwright
    result = Result(t)
    proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    try:
        with sync_playwright() as p:
            from interactive_browser import goto_with_manual, launch_options
            browser = p.chromium.launch(proxy={'server': proxy} if proxy else None, **launch_options())
            try:
                page = browser.new_page()
                goto_with_manual(page, t['url'], wait_until='commit', timeout=65000)
                def fetch(payload):
                    return page.evaluate("""async ({path, payload}) => {
                      const response = await fetch(path, {method: 'POST',
                        headers: {'Content-Type': 'application/json'}, body: JSON.stringify(payload)});
                      if (!response.ok) throw new Error('HTTP ' + response.status);
                      return await response.json();
                    }""", {'path': KORP_ENDPOINT, 'payload': payload})
                rows = korp_molodezhnaya_pages(fetch)
            finally:
                browser.close()
        numbers = set()
        for item in rows:
            if item.get('purpose') != 'office':
                continue
            number, area, price = item.get('number'), num(item.get('total_area')), num(item.get('price'))
            if not number or number in numbers or not area or not price:
                raise ValueError('Неоднозначный номер, площадь или цена офиса KORP')
            numbers.add(number)
            finish = {}
            if item.get('finishing_type') == 'finished':
                finish = finish_fields('Готовая отделка', t['url'])
                finish['finish_evidence'] = 'finishing_type=finished'
            result.add(lot_id=number, lot_name='Офис', area=area, floor=item.get('floor_number'),
                       status='В продаже', price_total=price, price_m2=round(price / area),
                       source_building_code=item['building_number'],
                       flags='Корпус источника: ' + item['building_number'], url=t['url'], **finish)
        if not rows:
            result.error = 'Пустой каталог KORP.Молодёжная требует проверки'
    except Exception as exc:  # noqa: BLE001
        result.error = f'{type(exc).__name__}: {str(exc)[:120]}'
    return result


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
        if not (mn and fl and ar):
            continue
        out.append((mn.group(1).strip(), int(fl.group(1)), kind.group(1).strip() if kind else 'Офис', num(ar.group(1)),
                    prices[0] if prices else None, prices[1] if len(prices) > 1 else prices[0] if prices else None,
                    num(pm.group(1)) if pm else None, p[-60:]))
    return out


def _render(url):
    from playwright.sync_api import sync_playwright
    proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
    with sync_playwright() as p:
        from interactive_browser import goto_with_manual, launch_options
        b = p.chromium.launch(proxy={'server': proxy} if proxy else None, **launch_options())
        pg = b.new_page()
        try:
            goto_with_manual(pg, url, wait_until='domcontentloaded', timeout=60000)
            pg.wait_for_selector(CARD_SELECTOR, timeout=40000)
            prev = -1
            for _ in range(60):
                pg.mouse.wheel(0, 5000)
                pg.wait_for_timeout(900)
                n = len(pg.query_selector_all(CARD_SELECTOR))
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
            cards = [e.inner_text() for e in pg.query_selector_all(CARD_SELECTOR)]
            return pg.inner_text('body'), cards
        finally:
            b.close()


def office_gallery_finish(html, url):
    soup = BeautifulSoup(html, 'lxml')
    labels = set()
    for section in soup.select('section.PromoGalleryE__MoniqueType3'):
        active = section.select_one('.PromoGalleryE__MoniqueType3__CategoryButton.--is-active')
        if not active or ' '.join(active.get_text(' ', strip=True).split()) != 'Офисы в Башне А':
            continue
        for title in section.select('.PromoGalleryE__MoniqueType3__CategoryCard__title'):
            match = re.fullmatch(r'Отделка\s+(Shell\s*&\s*Core)', title.get_text(' ', strip=True), re.I)
            if match:
                labels.add(match[1])
    if len(labels) != 1:
        raise ValueError('не найдена однозначная подпись отделки офисов башни А')
    return finish_fields(labels.pop(), url, scope='building')


def project_matches(raw, project):
    """Project must be the card's own label, immediately after its number."""
    lines = [line.strip() for line in _squash(raw).split('|') if line.strip()]
    if len(lines) < 2 or not lines[0].startswith('№'):
        return False
    return lines[1].casefold() == project.casefold() or lines[1].casefold().startswith(project.casefold() + ',')


def run(t):
    r = Result(t)
    try:
        text, dom_cards = _render(t['url'])
    except Exception as e:                           # noqa: BLE001
        r.error = f'{type(e).__name__}: {str(e)[:120]}'
        return r
    if t.get('monique_project') and (not dom_cards or not all(project_matches(c, t['monique_project']) for c in dom_cards)):
        r.error = 'Не подтверждена принадлежность всех карточек целевому проекту'
        return r
    # Текст каждой карточки отдельно: подпись следующего лота не должна менять отделку предыдущего.
    cards = [(row, raw) for raw in dom_cards for row in parse_text(raw)] if dom_cards else [(row, '') for row in parse_text(text)]
    cards = list({row[0]: (row, raw) for row, raw in cards}.values())
    got = {row[0] for row, _ in cards}
    lost = [c for c in dom_cards if not any(f'№ {g}' in c.replace(' ', ' ') for g in got)]
    for c in lost[:3]:                               # карточки, которые не разобрались: показываем текст, чтобы поправить разбор
        r.notes.append('не разобрана карточка: ' + re.sub(r'\s+', ' ', c)[:160])
    m = re.search(r'Смотреть\s+(\d+)\s+объект', text)
    expected = int(m.group(1)) if m else None
    gallery_finish = {}
    if t.get('monique_office_gallery'):
        source = t['monique_office_gallery']
        try:
            gallery_finish = office_gallery_finish(get(source, timeout=12, retries=1).content, source)
        except (RuntimeError, ValueError) as exc:
            r.notes.append(f'Отделка офисов башни А: {exc}')
    for (num_, floor, kind, area, p_old, p_new, pm2, tail), raw in cards:
        if 'офис' not in kind.lower():
            continue
        flags = []
        if p_old and p_new and p_old != p_new:
            flags.append(f"цена до скидки {p_old:,.0f} ₽".replace(',', ' '))
        # Только явная подпись отделки внутри карточки, без рекламного «в подарок».
        labels = [x.strip() for x in re.split(r'[\n|]', raw)
                  if re.fullmatch(r'Чистовая отделка|Без отделки|Предчистовая(?: отделка)?|White ?box|Shell\s*&\s*Core', x.strip(), re.I)]
        finishing = {}
        if labels:
            finishing = finish_fields(labels, t['url'])
            recognized = {normalize_finish(x) for x in labels}
            finishing['finish'] = next(iter(recognized)) if len(recognized) == 1 else None
        elif gallery_finish and re.search(r'Этаж\s+\d+\s*/\s*42\b', raw):
            finishing = gallery_finish
        r.add(lot_id=num_, lot_name='Офис', area=area, floor=floor, status='В продаже', price_total=p_new, price_m2=pm2,
              **finishing, url=t['url'], flags='; '.join(flags) or None)
    if expected is not None and expected != len(cards):
        r.notes.append(f'сайт заявил {expected}, разобрано карточек {len(cards)}')
        if len(cards) < expected:
            r.error = f'получено {len(cards)} из {expected}: не удалось догрузить список'
    return r
