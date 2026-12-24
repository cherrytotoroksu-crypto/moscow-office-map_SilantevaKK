"""Автодетектор лотов: в произвольном JSON (ответ API, __NEXT_DATA__, встроенный в HTML JSON) находит массивы объектов,
похожие на лоты (есть площадь и цена/этаж), и сопоставляет их поля со схемой core.FIELDS по названию и значениям.
Ничего не знает о конкретном сайте: используется и офлайн (по снимкам recon), и онлайн (по ответам страницы в браузере)."""
import re, json
from core import terr

AREA = re.compile(r'(^|_)(area|square|sq|sqm|plosh\w*|s_?total|total_?area|actual_?area|area_?total|areatotal|size)(_|$)', re.I)
PRICE = re.compile(r'(price|cost|stoim\w*|summ?a?|total_?price|full_?price)', re.I)
PRICE_M2 = re.compile(r'(price_?m($|_)|price_?m2|price_?per|ppm|meter_?(price|cost)|cost_?m2|price_?sqm|per_?m)', re.I)
PRICE_OLD = re.compile(r'(old|base|before|start|origin|без_?скид)', re.I)
FLOOR = re.compile(r'(^|_)(floor|etazh|level|storey)(_?number|_?num|_?no)?($|_)', re.I)
ID = re.compile(r'(^|_)(number|num|no|article|lot_?id|flat_?id|id|name|title|code)($|_)', re.I)
STATUS = re.compile(r'(status|state|sold|booked|reserv|available|is_?free)', re.I)
SKIP_KEYS = re.compile(r'(coord|lat|lng|lon|phone|zip|year|quarter|count|rooms|percent|rate|discount_?p)', re.I)


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        t = re.sub(r'[^\d,.\-]', '', v.replace('\xa0', '').replace(' ', '')).replace(',', '.')
        if t.count('.') > 1:
            t = t.replace('.', '', t.count('.') - 1)
        try:
            return float(t) if t not in ('', '.', '-') else None
        except ValueError:
            return None
    if isinstance(v, list):                                   # этаж ["2"] / [2, 3]: берём первый
        return _num(v[0]) if v and not isinstance(v[0], (list, dict)) else None
    if isinstance(v, dict):                                   # {"value": 12.3} / {"area": 12.3}
        for k in ('value', 'val', 'amount', 'total', 'area'):
            if k in v:
                return _num(v[k])
    return None


def _flat(d, prefix='', depth=0):
    """Плоский вид объекта: вложенные словари разворачиваются до глубины 2 (layout.area -> layout_area)."""
    out = {}
    for k, v in d.items():
        key = f'{prefix}{k}'
        if isinstance(v, dict) and depth < 2 and len(v) <= 40:
            out.update(_flat(v, key + '_', depth + 1))
            out.setdefault(key, v)
        else:
            out[key] = v
    return out


def _walk(o, path='$', depth=0):
    if depth > 9:
        return
    if isinstance(o, list):
        if len(o) >= 2 and sum(isinstance(x, dict) for x in o) >= 0.9 * len(o):
            yield path, o
        for i, x in enumerate(o[:50]):
            yield from _walk(x, f'{path}[]', depth + 1)
    elif isinstance(o, dict):
        for k, v in o.items():
            yield from _walk(v, f'{path}.{k}', depth + 1)
    elif isinstance(o, str) and len(o) > 200 and o[:1] in '[{' and depth < 3:     # JSON внутри строки
        try:
            yield from _walk(json.loads(o), path + '(json)', depth + 1)
        except ValueError:
            pass


def _pick(keys_vals, rx, lo, hi, exclude=None):
    """Лучшее поле по имени + правдоподобному диапазону значений (по медиане)."""
    best = None
    for k, vals in keys_vals.items():
        if SKIP_KEYS.search(k) and not rx.search(k):
            continue
        if not rx.search(k) or (exclude and exclude.search(k)):
            continue
        nums = sorted(n for n in (_num(v) for v in vals) if n is not None)
        if len(nums) < 0.6 * len(vals):
            continue
        med = nums[len(nums) // 2]
        if not lo <= med <= hi:
            continue
        score = len(nums) / len(vals) + (0.3 if k.lower() in ('area', 'price', 'floor') else 0) - 0.02 * k.count('_')
        if not best or score > best[0]:
            best = (score, k)
    return best[1] if best else None


def analyse(arr):
    """Схема массива: какие поля соответствуют площади/цене/этажу/номеру/статусу; None, если не похоже на лоты."""
    rows = [_flat(x) for x in arr[:400] if isinstance(x, dict)]
    if len(rows) < 2:
        return None
    kv = {}
    for r in rows:
        for k, v in r.items():
            kv.setdefault(k, []).append(v)
    kv = {k: v for k, v in kv.items() if len(v) >= 0.6 * len(rows)}
    area = _pick(kv, AREA, 3, 20000)
    price_m2 = _pick(kv, PRICE_M2, 20000, 3_000_000)
    price = _pick(kv, PRICE, 300_000, 50_000_000_000, exclude=re.compile(PRICE_OLD.pattern + '|' + PRICE_M2.pattern, re.I))
    floor = _pick(kv, FLOOR, -5, 150)
    if not area or not (price or price_m2):
        return None
    ident = None
    for k in kv:
        if ID.search(k) and not SKIP_KEYS.search(k):
            vals = [r.get(k) for r in rows]
            if all(isinstance(v, (str, int)) for v in vals if v is not None) and len({str(v) for v in vals}) > 0.8 * len(vals):
                ident = k
                if re.search(r'number|num|article|lot', k, re.I):
                    break
    status = next((k for k in kv if STATUS.search(k)), None)
    old = _pick(kv, re.compile(r'price|cost', re.I), 300_000, 50_000_000_000, exclude=PRICE_M2)
    return dict(n=len(arr), area=area, price=price, price_m2=price_m2, floor=floor, id=ident, status=status,
                score=len(arr) * (1 + (price is not None) + (floor is not None) + (ident is not None)))


def find_lot_arrays(obj):
    """Все правдоподобные массивы лотов в объекте: [(путь, массив, схема)], лучшие первыми."""
    res = []
    for path, arr in _walk(obj):
        sch = analyse(arr)
        if sch:
            res.append((path, arr, sch))
    res.sort(key=lambda x: -x[2]['score'])
    return res


def json_blobs(html):
    """JSON, встроенный в HTML: __NEXT_DATA__, window.__X__ = {...}, <script type=application/json|ld+json>."""
    out = []
    for m in re.finditer(r'<script[^>]*(?:type="application/(?:json|ld\+json)"|id="__NEXT_DATA__")[^>]*>(.*?)</script>', html, re.S):
        try:
            out.append(json.loads(m.group(1)))
        except ValueError:
            pass
    for m in re.finditer(r'(?:window\.[\w$]+|var\s+\w+|const\s+\w+)\s*=\s*([\[{].{200,}?[\]}])\s*;?\s*</script>', html, re.S):
        try:
            out.append(json.loads(m.group(1)))
        except ValueError:
            pass
    return out


def embedded_arrays(html, limit=600):
    """Массивы объектов, лежащие в тексте страницы как данные (Next.js flight `self.__next_f.push`, window-переменные и т.п.),
    включая экранированные \\" . Только разбор JSON (raw_decode), никакой исполнение чужого кода."""
    out, dec = [], json.JSONDecoder()
    for text in (html, html.replace('\\"', '"')):
        n = 0
        for m in re.finditer(r'\[\s*\{\s*"', text):
            if n >= limit:
                break
            try:
                arr, _ = dec.raw_decode(text, m.start())
            except ValueError:
                continue
            if isinstance(arr, list) and len(arr) >= 2 and all(isinstance(x, dict) for x in arr):
                out.append(arr)
                n += 1
        if out:
            break
    return out


def merge_floor_blocks(arr, sch):
    """Сайт показывает один лот на нескольких этажах («17-24») и в данных повторяет строку по этажам: совпадают все поля, кроме этажа,
    и есть общий идентификатор. Такие строки схлопываем в одну (этаж = минимальный) и говорим об этом."""
    fk = sch.get('floor')
    if not fk or len(arr) < 3:
        return arr, []
    groups, order = {}, []
    for x in arr:
        f = _flat(x) if isinstance(x, dict) else {}
        key = json.dumps({k: v for k, v in f.items() if k != fk and not isinstance(v, (dict, list))}, sort_keys=True, default=str)
        if not any(k in f and f[k] not in (None, '') for k in ('id', 'number', 'num')):
            key += f'#{len(order)}'                    # без идентификатора не склеиваем
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(x)
    out, notes = [], []
    for k in order:
        g = groups[k]
        out.append(g[0])
        if len(g) > 1:
            fl = sorted(n for n in (_num(_flat(x).get(fk)) for x in g) if n is not None)
            if fl:
                notes.append(f'{len(g)} строк с этажами {fl[0]:g}–{fl[-1]:g} -> 1 лот')
    return out, notes


TERR_KEY = re.compile(r'(terrac|terras|террас)', re.I)
NAME_KEY = re.compile(r'(^|_)(name|title|lot_?name|flat_?name)($|_)', re.I)
NON_PRIVATE = re.compile(r'общ\w*|обществен\w*|common|shared|без\s+террас|выход\s+на\s+стилобат', re.I)
PRIVATE_LABEL = re.compile(r'с\s+(?:(?:приватной|собственной)\s+)?террасой|(?:приватная|собственная)\s+терраса', re.I)


def terrace_of(f):
    """Терраса у лота по плоской строке: поле «terrace/with_terrace/…» (число -> площадь, True -> 'да'), список опций со словом
    «терраса», либо слово в названии лота (не в длинном описании — там маркетинг проекта)."""
    labels = []
    for k, v in f.items():
        if TERR_KEY.search(k) and not NON_PRIVATE.search(k):
            value = terr(v)
            if isinstance(value, (int, float)):
                return value
            if value:
                labels.append(value)
        if NAME_KEY.search(k) and isinstance(v, str) and len(v) < 120:
            labels.append(v)
        if isinstance(v, list) and re.search(r'features|options|advantages', k, re.I):
            labels.extend(i for i in v if isinstance(i, str))
    return 'да' if any(not NON_PRIVATE.search(label) and (label == 'да' or PRIVATE_LABEL.search(label))
                      for label in labels) else None


def to_lots(arr, sch):
    """Сопоставление строк массива полям core.FIELDS. Возвращает список dict для Result.add()."""
    from finishes import from_fields
    lots = []
    for x in arr:
        if not isinstance(x, dict):
            continue
        f = _flat(x)
        terrace = terrace_of(f)
        lots.append(dict(lot_id=f.get(sch['id']) if sch['id'] else None, area=_num(f.get(sch['area'])),
                         floor=_num(f.get(sch['floor'])) if sch['floor'] else None,
                         price_total=_num(f.get(sch['price'])) if sch['price'] else None,
                         price_m2=_num(f.get(sch['price_m2'])) if sch['price_m2'] else None,
                         terrace=terrace, terrace_evidence='Признак из полей или названия лота' if terrace else None,
                         **from_fields(x),
                         _status=f.get(sch['status']) if sch['status'] else None))
    return lots


GROUP = re.compile(r'(house_?name|building|bulk|korp|corpus|tower|section_?name|bld)', re.I)
KIND = re.compile(r'^(type|type_?name|purpose|appointment|category|profile|kind)$', re.I)
OFFICE = re.compile(r'(office|офис)', re.I)


def _norm(v):
    t = re.sub(r'(корпус|башня|здание|секция|tower|building|bld|№)', ' ', str(v).lower())
    return re.sub(r'\s+', ' ', t).strip()


def filter_rows(arr, corpus, project=''):
    """Если на странице несколько корпусов или кроме офисов есть розница — оставить строки нужного корпуса и только офисы.
    Возвращает (строки, замечания). Поле корпуса ищется по названию; если на странице другой корпус — строк нет (с пояснением)."""
    notes, rows = [], list(arr)
    flat = [_flat(x) if isinstance(x, dict) else {} for x in rows]
    want = _norm(corpus)
    tok = want.split()[-1] if want else ''
    best, other = None, None
    kind = lambda v: next((w for w in ('башня', 'корпус', 'секция', 'здание') if w in str(v).lower()), None)      # noqa: E731
    for k in sorted({k for f in flat for k in f if GROUP.search(k) and not SKIP_KEYS.search(k)}):
        vals = [str(f.get(k)) if f.get(k) is not None else None for f in flat]
        distinct = {v for v in vals if v and len(v) < 40}
        if not distinct or len(distinct) > 15:
            continue
        idx = [i for i, v in enumerate(vals) if v and (_norm(v) == want or (tok and _norm(v).split()[-1:] == [tok]))]
        if idx and len(idx) < len(rows):                          # поле реально выбирает корпус; берём самое селективное
            if not best or len(idx) < len(best[1]):
                best = (k, idx)
        elif not idx and want:
            ours = kind(corpus)
            if len(distinct) >= 2 or (ours and all(kind(v) == ours for v in distinct)):
                other = (k, sorted(distinct))
    if best:
        rows = [rows[i] for i in best[1]]
        flat = [flat[i] for i in best[1]]
        notes.append(f'оставлен корпус «{corpus}» по полю {best[0]} ({len(rows)} строк)')
    elif other and len(other[1]) <= 3:
        notes.append(f'на странице другие корпуса ({", ".join(other[1])}), «{corpus}» не найден')
        return [], notes
    for k in {k for f in flat for k in f if KIND.match(k)}:
        vals = [f.get(k) for f in flat]
        if all(isinstance(v, str) for v in vals if v is not None):
            off = [bool(OFFICE.search(v or '')) for v in vals]
            if any(off) and not all(off) and len({v for v in vals}) <= 8:
                rows = [r for r, o in zip(rows, off) if o]
                notes.append(f'оставлены только офисы по полю {k} ({len(rows)} из {len(off)})')
                break
    return rows, notes
