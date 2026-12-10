"""granelle.ru (Звенигородская от Гранель): серверный HTML, карточки article.FlatsCard*.
На карточке две цены: «от X» со скидкой -5% и зачёркнутая прайсовая. Берём цену «от» (она стоит
в заголовке карточки и совпадает с «цена за м²»), прайсовую пишем в flags."""
import re
from bs4 import BeautifulSoup
from core import get, num, Result
from finishes import finish_fields, normalize_finish


def run(t):
    r = Result(t)
    try:
        html = get(t['url'], timeout=40).text
    except Exception as e:
        r.error = str(e)
        return r
    soup = BeautifulSoup(html, 'lxml')
    seen = set()
    for c in soup.select('article[class*=FlatsCard]'):
        txt = c.get_text(' | ', strip=True).replace('\xa0', ' ')
        if t['granelle_name'] not in txt:
            continue
        if not txt.startswith('Офис'):
            r.notes.append('не офис: ' + txt[:30])
            continue
        m_a = re.search(r'([\d.]+)\s*м\b', txt)
        m_f = re.search(r'Этаж\s*(\d+)', txt)
        m_p = re.search(r'от\s*([\d ]+)\s*₽', txt)
        m_old = re.search(r'-\s*\d+%\s*\|\s*([\d ]+)\s*₽', txt)
        m_ppm = re.search(r'цена за м²:\s*([\d ]+)', txt)
        a = c.find('a', href=True)
        lot_id = a['href'].rstrip('/').split('/')[-1] if a else None
        if lot_id in seen:
            continue
        if lot_id:
            seen.add(lot_id)
        url = ('https://granelle.ru' + a['href']) if a and a['href'].startswith('/') else t['url']
        labels = [p.strip() for p in txt.split('|') if normalize_finish(p.strip())]
        finishing = finish_fields(labels, url) if labels else {}
        if labels:
            recognized = {normalize_finish(p) for p in labels}
            finishing['finish'] = next(iter(recognized)) if len(recognized) == 1 else None
        r.add(lot_id=lot_id, lot_name='Офис',
              area=num(m_a.group(1)) if m_a else None, floor=int(m_f.group(1)) if m_f else None,
              **finishing, status='В продаже',
              price_total=num(m_p.group(1)) if m_p else None,
              price_m2=num(m_ppm.group(1)) if m_ppm else None,
              url=url,
              flags=f'прайсовая цена без скидки {num(m_old.group(1)):.0f}' if m_old else None)
    # Проверять общее число можно только для страницы одного выбранного проекта.
    heading = soup.find('h1')
    expected = re.search(r'Найдено\s+(\d+)\s+объект', soup.get_text(' ', strip=True))
    if heading and t['granelle_name'] in heading.get_text() and expected and len(r.lots) != int(expected.group(1)):
        r.error = f'неполная выгрузка: получено {len(r.lots)} из {expected.group(1)}'
    return r
