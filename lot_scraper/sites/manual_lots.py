"""Лоты, которые человек снял с сайта вручную (скриншот карточек), когда сайт недоступен парсеру (например, нужен VPN).
Файл manual/<manual_file>.json: {"source": "...", "date": "ДД.ММ.ГГГГ", "lots": [{"lot_id", "area", "floor", "price_total"}]}.
Всё, что на сайте округлено (площадь до м²), так и остаётся; пометка «внесено вручную» попадает в flags каждого лота.
Если настоящий парсер заработает, цель нужно вернуть на него."""
import json
from pathlib import Path
from core import Result

BASE = Path(__file__).resolve().parent.parent / 'manual'


def run(t):
    r = Result(t)
    try:
        d = json.loads((BASE / t['manual_file']).read_text(encoding='utf-8'))
    except Exception as e:                           # noqa: BLE001
        r.error = f'{type(e).__name__}: {str(e)[:150]}'
        return r
    for x in d['lots']:
        area, price = x.get('area'), x.get('price_total')
        r.add(lot_id=x['lot_id'], lot_name='Офис', area=area, floor=x.get('floor'), status='В продаже', price_total=price,
              price_m2=round(price / area) if price and area else None, url=t['url'],
              flags=f"внесено вручную по {d.get('source', 'данным пользователя')} от {d.get('date', '')}; площадь на сайте округлена до м²")
    r.notes.append(f"ручной ввод, {len(d['lots'])} лотов, {d.get('date', '')}")
    return r
