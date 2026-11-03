"""MR Group: каталог за защитой от ботов (проверка, которую человек проходит сам), поэтому сайт не парсим.
Страницы каталога https://www.mr-group.ru/offices/pomeshcheniya/page-N/ сохраняются в обычном браузере (Ctrl+S, «Веб-страница, полностью»)
в lot_scraper/manual/mr-group/*.html; здесь разбираются уже сохранённые файлы. 24 карточки на страницу, дубли по ссылке схлопываются.
Карточка: «Офис 249,2 м² | метро | N мин | ПРОЕКТ | Проект | 22/47 этаж | Срок сдачи | цена ₽ | или | ₽/м²»."""
import re
from pathlib import Path
from core import num, Result

DIR = Path(__file__).resolve().parent.parent / 'manual' / 'mr-group'
_cache = {}


def _txt(p):
    p = re.sub(r'<script.*?</script>|<style.*?</style>|<svg.*?</svg>', '', p, flags=re.S)
    p = re.sub(r'<[^>]+>', '\n', p).replace('&nbsp;', ' ').replace('\xa0', ' ')
    return re.sub(r'\s*\n\s*', '|', p).strip('|')


def parse_html(html):
    cards = []
    for part in re.split(r'(?=<a class="_card_v2wiu_9")', html)[1:]:
        m = re.match(r'<a class="_card_v2wiu_9"[^>]*href="([^"]+)"', part)
        end = part.find('</a>')
        t = _txt(part[:end] if end > 0 else part)
        area = re.search(r'(?:Офис|Помещение)[^|]*?([\d]+[.,]?\d*)\s*м', t)
        fl = re.search(r'(-?\d+)\s*/\s*(\d+)\s*этаж', t)
        proj = re.search(r'мин\|([^|]+)\|', t)
        prices = re.findall(r'(\d[\d ]{4,}?)\s*₽(?!\s*/)', t.split('или')[0])
        pm2 = re.search(r'или\|?\s*([\d ]+)\s*₽\s*/\s*м', t)
        due = re.search(r'Срок сдачи:\s*([^|]+)', t)
        if not (m and area and prices):
            continue
        cards.append(dict(url=m.group(1), area=num(area.group(1)), floor=int(fl.group(1)) if fl else None,
                          project=proj.group(1).strip() if proj else None, prices=[num(x) for x in prices],
                          price_m2=num(pm2.group(1)) if pm2 else None, due=due.group(1).strip() if due else None))
    return cards


def _load():
    if 'all' not in _cache:
        by_url, files, claimed = {}, 0, []
        for f in sorted(DIR.glob('*.htm*')):
            html = f.read_text(encoding='utf-8', errors='ignore')
            if '_card_v2wiu_9' not in html:
                continue                                       # страница проверки на бота или не каталог
            files += 1
            m = re.search(r'Найдено\s*(?:<[^>]+>\s*)*(\d+)\s*офис', html)
            if m:
                claimed.append(int(m.group(1)))
            for c in parse_html(html):
                by_url[c['url']] = c
        _cache['all'] = (list(by_url.values()), files, max(claimed) if claimed else None)
    return _cache['all']


def run(t):
    r = Result(t)
    cards, files, claimed = _load()
    if not files:
        r.error = 'нет сохранённых страниц каталога в lot_scraper/manual/mr-group (сохрани страницы после прохождения проверки сайта)'
        return r
    mine = [c for c in cards if (c['project'] or '').lower() == t['mr_project'].lower()]
    if t.get('mr_url_re'):
        mine = [c for c in mine if re.search(t['mr_url_re'], c['url'])]
    for c in mine:
        flags = ['из сохранённых страниц MR Group']
        if len(c['prices']) > 1 and c['prices'][0] != c['prices'][-1]:
            flags.append(f"цена до скидки {c['prices'][0]:,.0f} ₽".replace(',', ' '))
        if c['due']:
            flags.append('срок сдачи: ' + c['due'])
        r.add(lot_id=c['url'].rstrip('/').split('/')[-1], lot_name='Офис', area=c['area'], floor=c['floor'], status='В продаже',
              price_total=c['prices'][-1], price_m2=c['price_m2'], url=c['url'], flags='; '.join(flags))
    if claimed and len(cards) < claimed:
        r.notes.append(f'сохранено страниц: {files}; лотов в них {len(cards)} из {claimed} на сайте: данные неполные')
    return r
