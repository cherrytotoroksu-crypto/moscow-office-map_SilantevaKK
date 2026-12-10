"""Общее ядро выгрузки лотов: схема, загрузка с повторами, разбор чисел, отчёт."""
import re, time, datetime, requests
from finishes import normalize_finish

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:151.0) Gecko/20100101 Firefox/151.0'
HEAD = {'User-Agent': UA, 'Accept-Language': 'ru'}
FIELDS = ['project_id', 'sub_id', 'project', 'corpus', 'lot_id', 'lot_name', 'area', 'floor',
          'finish', 'status', 'price_total', 'price_m2', 'url', 'source', 'collected', 'flags', 'terrace',
          'finish_evidence', 'finish_source', 'finish_scope', 'record_type', 'object_metadata',
          'terrace_evidence', 'terrace_source']


def normalize_sub_id(value):
    sub_id = str(value).strip() if value is not None else ''
    return (sub_id or '01').zfill(2)


def terr(v):
    """Значение специализированного поля террасы: площадь либо явный признак."""
    if v is None or v is False or v == '' or v == 0:
        return None
    if isinstance(v, bool):
        return 'да'
    if isinstance(v, (int, float)):
        return float(v) if v > 0 else None
    if isinstance(v, str):
        value = v.strip().casefold()
        area = re.fullmatch(r'([\d\s.,]+)(?:м(?:²|2)|кв\.?\s*м\.?)?', value)
        if area:
            n = num(area[1])
            return n if n and n > 0 else None
        if value in ('да', 'есть', 'true', 'yes', 'терраса', 'с террасой', 'собственная терраса', 'приватная терраса'):
            return 'да'
    return None


def num(s):
    """'33 837 650 ₽' -> 33837650.0; '56,9' -> 56.9; не число -> None"""
    if s is None:
        return None
    t = re.sub(r'[^\d,.\-]', '', str(s).replace('\xa0', '').replace(' ', ''))
    t = t.replace(',', '.')
    if t.count('.') > 1:
        t = t.replace('.', '', t.count('.') - 1)
    try:
        return float(t) if t not in ('', '.', '-') else None
    except ValueError:
        return None


def get(url, retries=3, timeout=25, headers=None, status_codes=(200,), **kw):
    last = None
    for i in range(retries):
        try:
            r = requests.get(url, headers={**HEAD, **(headers or {})}, timeout=timeout, **kw)
            if r.status_code in status_codes:
                return r
            last = f'HTTP {r.status_code}'
        except Exception as e:
            last = type(e).__name__
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f'{url}: {last}')


class Result:
    """Результат по одному корпусу: лоты + замечания."""
    def __init__(self, target):
        self.t = target
        self.lots = []
        self.notes = []
        self.error = None
        self.stale = None
        self.prev = None

    def add(self, **kw):
        row = {k: None for k in FIELDS}
        row.update(project_id=self.t['project_id'], sub_id=self.t['sub_id'], project=self.t['project'],
                   corpus=self.t['corpus'], source=self.t['url'],
                   collected=datetime.date.today().isoformat())
        row.update(kw)
        flags = []
        original_finish = row['finish']
        row['finish'] = normalize_finish(original_finish)
        if original_finish is not None and not row['finish_evidence']:
            import json
            row['finish_evidence'] = (json.dumps(original_finish, ensure_ascii=False)
                                      if isinstance(original_finish, (dict, list)) else str(original_finish))
        if row['finish_evidence']:
            row['finish_source'] = row['finish_source'] or row['url'] or row['source']
            row['finish_scope'] = row['finish_scope'] or 'lot'
            if not row['finish']:
                flags.append('отделка не распознана или противоречива: см. проверку отделки')
        if not row['area']:
            flags.append('нет площади')
        if not row['price_total']:
            flags.append('нет цены')
        if row['area'] and row['price_total'] and not row['price_m2']:
            row['price_m2'] = round(row['price_total'] / row['area'])
        if row['area'] and row['price_total'] and row['price_m2']:
            if abs(row['price_total'] / row['area'] - row['price_m2']) / row['price_m2'] > 0.03:
                flags.append('цена и ₽/м² не сходятся')
        row['flags'] = '; '.join(flags + ([row['flags']] if row['flags'] else []))
        self.lots.append(row)
