"""krost.ru: GET /api/commercial/building/<id>/ (floor_set с total_count) -> /api/commercial/floor/<id>/ (commercial_set), JSON без куки.
Берём только этажи, где total_count > 0, и продажу (deal_type=1) со статусом «свободно» (status=1)."""
from concurrent.futures import ThreadPoolExecutor
import time

from core import get, num, Result

BASE = 'https://krost.ru/api/commercial/'
HDR = {'Accept': 'application/json'}


def run(t):
    r = Result(t)
    try:
        b = get(f"{BASE}building/{t['krost_building']}/", retries=1, timeout=15, headers=HDR).json()
        floors = [f for f in b.get('floor_set', []) if f.get('total_count')]
        def floor_items(floor):
            try:
                data = get(f"{BASE}floor/{floor['id']}/", retries=1, timeout=15, headers=HDR).json()
                if not isinstance(data.get('commercial_set'), list):
                    raise ValueError('нет списка помещений')
                return data['commercial_set'], None
            except Exception as exc:  # noqa: BLE001
                return [], f"этаж {floor['id']}: {exc}"
        with ThreadPoolExecutor(max_workers=min(6, max(1, len(floors)))) as pool:
            batches = list(pool.map(floor_items, floors))
        retry_indices = [i for i, (_, error) in enumerate(batches)
                         if error and any(s in error.casefold() for s in ('timeout', 'connectionerror'))]
        if retry_indices:
            time.sleep(2)
            with ThreadPoolExecutor(max_workers=2) as pool:
                for i, batch in zip(retry_indices, pool.map(floor_items, (floors[i] for i in retry_indices))):
                    if not batch[1]:
                        batches[i] = batch
        items = [item for batch, _ in batches for item in batch]
        failures = [error for _, error in batches if error]
        if failures:
            r.notes.append('выгрузка неполная: ' + '; '.join(failures))
    except Exception as e:                           # noqa: BLE001
        r.error = str(e)
        if any(marker in r.error.casefold() for marker in ('timeout', 'connectionerror', 'connection refused', 'name resolution')):
            r.no_retry = True
        return r
    for x in items:
        if x.get('deal_type') != 1 or x.get('status') != 1 or not x.get('available_on_site', True):
            continue
        flags = []
        if x.get('has_discount') and x.get('old_price'):
            flags.append(f"цена до скидки {x['old_price']:,.0f} ₽".replace(',', ' '))
        if x.get('has_special_offer'):
            flags.append('на сайте спецпредложение')
        hidden = x.get('hide_price') or x.get('hide_price_on_site')
        if hidden:
            flags.append('сайт скрывает цену')
        r.add(lot_id=x.get('number'), lot_name='Офис', area=num(x.get('area')), floor=x.get('floor_number'),
              status='В продаже', price_total=None if hidden else num(x.get('price')), price_m2=num(x.get('ppm')) or None,
              url=t['url'], flags='; '.join(flags) or None)
    expected = sum(f['total_count'] for f in floors)
    if expected != len(r.lots):
        r.notes.append(f'по этажам заявлено {expected}, взято {len(r.lots)}')
    return r
