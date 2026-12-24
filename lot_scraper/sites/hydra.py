"""Платформа Hydra (opus-bc.ru, kobzon.city и др.): один JSON /api/hydra/data.
Поля лота: b корпус, f этаж, n номер, tr_n номер для клиента, sq площадь, st статус,
cpm цена за м², tc цена лота, tcd цена со скидкой, t тип помещения."""
from hashlib import sha256
from urllib.parse import urljoin

from core import get, Result
from finishes import from_fields, finish_fields, normalize_finish


def _terrace_fields(t, lot):
    verified = t.get('terrace_plans', {}).get(lot.get('apt_id'))
    if not verified:
        return {}
    path, digest = verified
    source = urljoin(t['url'], path)
    fields = {'terrace_source': source,
              'terrace_evidence': 'Терраса была отмечена на официальном плане. Текущий план требует проверки'}
    if lot.get('$lot') == path:
        try:
            drawing = get(source, timeout=10, retries=1).content
        except RuntimeError:
            return fields
        if sha256(drawing).hexdigest() == digest:
            fields.update(terrace='да', terrace_evidence='Терраса отмечена на официальном плане этого офиса')
    return fields


def run(t):
    r = Result(t)
    try:
        d = get(t['url']).json()
    except Exception as e:
        r.error = str(e)
        return r
    if not isinstance(d, dict) or not isinstance(d.get('apartments'), dict):
        r.error = 'Ответ Hydra не содержит каталога apartments'
        return r
    free = t.get('free_status', 1)
    other = {}
    for key, v in d.get('apartments', {}).items():
        typ = str(v.get('t') or '')
        if 'офис' not in typ.lower() or v.get('isR') or v.get('isOffice') is False:
            continue
        if t.get('building') and str(v.get('b')) != str(t['building']):
            continue
        if v.get('st') != free:
            other[v.get('st')] = other.get(v.get('st'), 0) + 1
            continue
        flags = []
        if v.get('tcd') and v['tcd'] != v.get('tc'):
            flags.append(f"есть цена со скидкой {v['tcd']}")
        finishing = from_fields(v, t.get('page', t['url']))
        if not finishing and normalize_finish(typ):
            finishing = finish_fields(typ, t.get('page', t['url']))
        identity = v.get('tr_n') or v.get('n')
        r.add(lot_id=str(identity) if identity is not None else None, lot_name=typ, area=v.get('sq'), floor=v.get('f'),
              **finishing, **_terrace_fields(t, v), status='В продаже', price_total=v.get('tc'), price_m2=v.get('cpm'),
              url=t.get('page', t['url']), flags='; '.join(flags) or None)
    if other:
        r.notes.append('не в продаже (код статуса: шт.): ' + ', '.join(f'{k}: {n}' for k, n in sorted(other.items(), key=str)))
    return r
