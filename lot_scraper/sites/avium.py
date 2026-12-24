"""avium.ru: серверный HTML, строки div.table-row-content; берём офисы нужного корпуса."""
import re
from bs4 import BeautifulSoup
from core import get, num, Result
from lot_attributes import card_fields


def run(t):
    r = Result(t)
    try:
        html = get(t['url']).text
    except Exception as e:
        r.error = str(e)
        return r
    rows = BeautifulSoup(html, 'lxml').select('div.table-row-content')
    if not rows:
        r.error = 'Avium: строки каталога не найдены, наличие офисов не подтверждено'
        return r
    seen = set()
    unresolved = 0
    for row in rows:
        txt = [x for x in row.get_text('|', strip=True).split('|') if x]
        line = ' | '.join(txt)
        m_b = re.search(r'Корпус\s*\|\s*(\d+)', line)
        if not m_b:
            unresolved += 1
            continue
        if m_b.group(1) != str(t['avium_building']):
            continue
        if re.search(r'ритейл|кладов|машино|апарт', line, re.I):
            continue
        m_f = re.search(r'(\d+)\s+из\s+\d+', line)
        m_a = re.search(r'([\d.,]+)\s*м²', line)
        m_n = re.search(r'№\s*\|\s*([\w.\-]+)', line)
        if not m_n or not m_a:
            unresolved += 1
            continue
        if m_n.group(1) in seen:
            continue
        seen.add(m_n.group(1))
        nums = [num(x) for x in txt if re.fullmatch(r'[\d ]{6,}', x.replace('\xa0', ' '))]
        a = row.select_one("a[href*='ofis']") or row.find('a')
        r.add(**card_fields(row, t['url']), lot_id=m_n.group(1) if m_n else None, lot_name=line[:80],
              area=num(m_a.group(1)) if m_a else None,
              floor=int(m_f.group(1)) if m_f else None, status='В продаже',
              price_total=max(nums) if nums else None,
              url=('https://avium.ru' + a['href']) if a and a['href'].startswith('/') else t['url'])
    if unresolved or not r.lots:
        r.notes.append('выгрузка неполная: не удалось подтвердить все строки корпуса Avium')
    return r
