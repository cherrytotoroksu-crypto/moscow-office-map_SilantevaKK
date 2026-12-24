"""aheadmoscow.ru: серверный HTML, строки .shoplist__item, берём тип Office."""
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from core import get, num, Result
from lot_attributes import card_fields, structured_fields


def parse_detail(html, lot_id, url):
    soup = BeautifulSoup(html, 'lxml')
    fields = {}
    for label in soup.select('.lot2-top__info-label'):
        value = label.parent.select_one('.lot2-top__info-value')
        if value:
            key = label.get_text(' ', strip=True).casefold().strip(' :')
            fields.setdefault(key, set()).add(value.get_text(' ', strip=True))
    if fields.get('№ офиса') != {str(lot_id)}:
        raise ValueError('Ahead: номер на странице не совпал с каталогом')
    attrs = {}
    for label, key in [('отделка', 'finish'), ('терраса', 'terrace'), ('площадь террасы', 'terrace_area')]:
        values = fields.get(label, set())
        if len(values) == 1:
            attrs[key] = next(iter(values))
    return structured_fields(attrs, url)


def _detail(item):
    lot_id, url = item
    try:
        html = get(url, retries=1, timeout=15).content
        return parse_detail(html, lot_id, url), None
    except Exception as exc:
        return {}, f'Карточка Ahead {lot_id}: {type(exc).__name__}'


def run(t):
    r = Result(t)
    try:
        html = get(t['url']).text
    except Exception as e:
        r.error = str(e)
        return r
    pending = []
    for row in BeautifulSoup(html, 'lxml').select('.shoplist__item:not(.shoplist__table_head)'):
        txt = [x for x in row.get_text('|', strip=True).split('|') if x]
        line = ' | '.join(txt)
        if 'Office' not in line:
            r.notes.append(f'не офис: {line[:40]}')
            continue
        m_a = re.search(r'([\d,]+)\s*\|\s*м²', line)
        m_f = re.search(r'(\d+)\s*\|\s*этаж', line)
        m_p = re.search(r'([\d ]{6,})\s*\|?\s*руб', line.replace('\xa0', ' '))
        a = row if row.name == 'a' and row.get('href') else row.find('a', href=True)
        url = urljoin(t['url'], a['href']) if a else t['url']
        if urlparse(url).hostname != urlparse(t['url']).hostname:
            url = t['url']
        attrs = card_fields(row, url)
        r.add(**attrs, lot_id=txt[0], lot_name=line[:60], area=num(m_a.group(1)) if m_a else None,
              floor=int(m_f.group(1)) if m_f else None, status='В продаже',
              price_total=num(m_p.group(1)) if m_p else None,
              url=url)
        if a and url != t['url']:
            pending.append((len(r.lots) - 1, txt[0], url))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for (index, _, _), (attrs, error) in zip(pending, pool.map(_detail, ((i, u) for _, i, u in pending))):
            if error:
                r.notes.append(error)
                continue
            lot = r.lots[index]
            if attrs:
                merged = {**lot, **attrs}
                merged['flags'] = '; '.join(filter(None, [lot.get('flags'), attrs.get('flags')])) or None
                normalized = Result(t)
                normalized.add(**merged)
                r.lots[index] = normalized.lots[0]
    return r
