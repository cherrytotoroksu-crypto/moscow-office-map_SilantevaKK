"""Каталог COLДY: прайсовые цены без скидки, отдельные корпуса Taller."""
import re
import threading
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from core import get, num, Result
from finishes import finish_fields, normalize_finish
from browser import render

CATALOG = 'https://coldy.city/offices'
SELECTOR = 'article.offices-card'
_catalog_lock = threading.Lock()
_catalog_html = None


def clear_catalog_cache():
    global _catalog_html
    with _catalog_lock:
        _catalog_html = None


def catalog_declared_count(html):
    soup = BeautifulSoup(html, 'lxml')
    text = soup.get_text(' ', strip=True)
    declared = re.search(r'Найдено\s+(\d+)\s+офис', text, re.I)
    return int(declared.group(1)) if declared else None


def catalog_size_matches(html):
    count = catalog_declared_count(html)
    return count is not None and count > 0 and count == len(BeautifulSoup(html, 'lxml').select(SELECTOR))


def catalog_html():
    """Сначала пробуем HTML каталога, затем браузер для динамической страницы."""
    global _catalog_html
    with _catalog_lock:
        if _catalog_html is not None:
            return _catalog_html
        try:
            response = get(CATALOG, retries=1, timeout=15)
            html = response.text
            if catalog_size_matches(html):
                _catalog_html = html
                return html
        except Exception:
            pass
        # Не ждём загрузки сторонних ресурсов до начала разбора документа.
        html = render(CATALOG, SELECTOR, wait_until='commit', selector_timeout=45000)
        cards = BeautifulSoup(html, 'lxml').select(SELECTOR)
        if not cards:
            raise RuntimeError('Каталог COLДY не содержит карточек')
        declared = catalog_declared_count(html)
        if declared is not None and declared != len(cards):
            raise RuntimeError(f'Каталог COLДY загрузился частично: {len(cards)} из {declared}')
        _catalog_html = html
        return html


def run(t):
    r = Result(t)
    try:
        html = catalog_html()
    except Exception as e:
        r.error = f'{type(e).__name__}: {str(e)[:80]}'
        return r
    cards = BeautifulSoup(html, 'lxml').select('article.offices-card')
    reserved = 0
    for c in cards:
        txt = c.get_text(' | ', strip=True)
        if t['coldy_project'].casefold() not in txt.casefold():
            continue
        if t.get('coldy_corpus') and t['coldy_corpus'].casefold() not in txt.casefold():
            continue
        if 'offices-card--reserved' in (c.get('class') or []) or 'Бронь' in txt:
            reserved += 1
            continue
        m_a = re.search(r'(?:Офис|Этаж),\s*([\d.,]+)\s*м²', txt)
        m_f = re.search(r'Этаж\s*(?:\|\s*)?([\d–-]+)', txt, re.I)
        m_n = re.search(r'из\s*\d+\s*\|\s*(\d+\.\d+)(?!\d)', txt, re.I)
        clean = txt.replace('\xa0', ' ').replace('\u202f', ' ')
        prices = [num(x) for x in re.findall(r'(?<![\d.,])(\d[\d ]{4,}\d)\s*₽(?!\s*/)', clean)]
        fin = next((part.strip() for part in txt.split('|') if normalize_finish(part)), None)
        flags = None
        if len(prices) >= 2:
            total = max(prices)          # цена без скидки за 100% оплату
            flags = f'на сайте есть цена со скидкой {min(prices):,.0f}'.replace(',', ' ')
        else:
            total = prices[0] if prices else None
            if total and re.search(r'-\s*\d+(?:[.,]\d+)?\s*%', clean):
                flags = 'Прайсовая цена без скидки не подтверждена'
                total = None
        a = next((a for a in c.select('a[href]') if re.search(r'/offices/\d+(?:[/?#]|$)', a['href'])), None)
        url = urljoin(CATALOG, a['href']) if a else t['url']
        path = urlparse(url).path if urlparse(url).hostname == 'coldy.city' else ''
        lot_id = m_n.group(1) if m_n else None
        if not lot_id:
            match = re.fullmatch(r'/offices/(\d+)/?', path)
            lot_id = match.group(1) if match else None
        area = num(m_a.group(1)) if m_a else None
        r.add(lot_id=lot_id, lot_name=re.search(r'(?:Офис|Этаж),[^|]*', txt).group(0) if m_a else None,
              area=area, floor=(int(m_f.group(1)) if m_f.group(1).isdigit() else m_f.group(1)) if m_f else None,
              **finish_fields(fin, t['url']),
              status='В продаже', price_total=total, price_m2=round(total / area) if total and area else None,
              url=url, flags=flags)
    if reserved:
        r.notes.append(f'бронь, не взято: {reserved}')
    if not r.lots:
        r.notes.append('Нет активных карточек проекта, требуется проверка')
    return r
