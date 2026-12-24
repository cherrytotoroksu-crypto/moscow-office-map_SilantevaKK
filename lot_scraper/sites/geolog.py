"""geolog2.moscow: строки div.offices__row, кнопка «показать ещё», рендер в браузере."""
import re
from bs4 import BeautifulSoup
from core import num, Result, get
from browser import render

SEL = 'div.offices__row'


def run(t):
    r = Result(t)
    initial = None
    try:
        initial = get('https://geolog2.moscow/', retries=1, timeout=15).text
    except Exception:
        pass
    try:
        if initial and BeautifulSoup(initial, 'lxml').select(SEL) and not BeautifulSoup(initial, 'lxml').select_one('.offices__list-more'):
            html = initial
        else:
            html = render('https://geolog2.moscow/', SEL, scroll=False, click='.offices__list-more button')
            if BeautifulSoup(html, 'lxml').select_one('.offices__list-more button:not([disabled])'):
                r.notes.append('выгрузка неполная: GEOLOG показывает кнопку дозагрузки')
    except Exception as e:
        if initial and BeautifulSoup(initial, 'lxml').select(SEL):
            html = initial
            r.notes.append(f'выгрузка неполная: дозагрузка GEOLOG не завершена ({type(e).__name__})')
        else:
            r.error = f'{type(e).__name__}: {str(e)[:80]}'
            return r
    excluded = 0
    for row in BeautifulSoup(html, 'lxml').select(SEL):
        txt = row.get_text(' | ', strip=True).replace('\xa0', ' ')
        # The same catalogue includes street retail. It is not office supply.
        if re.match(r'^\s*(?:ритейл|торгов\w*|street\s+retail)\b', txt, re.I):
            excluded += 1
            continue
        # Номер может быть составным (например, 17.1+17.4+17.5 или 17.1-17.5).
        # Захватываем всё до разделителя полей, иначе разные лоты получают один ID.
        m_n = re.search(r'№\s*([^|]+)', txt)
        m_f = re.search(r'(\d+)\s*этаж', txt)
        # Допускаем пробелы-разделители тысяч: иначе 1 122,2 м² разбирается как 122,2.
        m_a = re.search(r'([\d\s,.]+)\s*м²', txt)
        prices = [num(x) for x in re.findall(r'([\d ]{6,})\s*₽', txt)]
        flags = None
        total = ppm = None
        if len(prices) >= 3:
            ppm, total = prices[0], prices[1]       # ₽/м², цена лота
            flags = f'вторая цена на сайте {int(prices[2]):,}'.replace(',', ' ')
        elif prices:
            total = prices[0]
        r.add(lot_id=m_n.group(1).strip() if m_n else None, lot_name=txt[:40], area=num(m_a.group(1)) if m_a else None,
              floor=int(m_f.group(1)) if m_f else None, status='В продаже', price_total=total, price_m2=ppm,
              url=t['url'], flags=flags)
    if excluded:
        r.notes.append(f'Исключён ритейл: {excluded}')
    return r
