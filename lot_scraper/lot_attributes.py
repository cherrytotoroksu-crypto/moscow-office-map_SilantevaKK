"""Извлечение подтверждённых атрибутов из одного лота, без догадок по проекту."""
import json
import re

from core import terr
from finishes import from_fields

TERRACE_KEYS = ('terrace_area', 'terrace_size', 'TERRACE_SIZE', 'terrace', 'has_terrace', 'hasTerrace')


def structured_fields(data, source):
    """Принимает только явно названные поля одного лота."""
    out = from_fields(data, source)
    values = {k: data[k] for k in TERRACE_KEYS if k in data and data[k] is not None and data[k] != ''}
    if not values:
        return out
    evidence = json.dumps(values, ensure_ascii=False, sort_keys=True)
    positive, negative = [], False
    for key, value in values.items():
        if key in ('has_terrace', 'hasTerrace') and value in (0, 1):
            value = bool(value)
        if key == 'terrace' and type(value) is int and value in (0, 1):
            # У некоторых API это флаг, единица не подтверждает площадь.
            value = bool(value) if value else None
        if value is False or (isinstance(value, str) and value.strip().lower() in ('нет', 'false', 'no', 'n')):
            negative = True
            continue
        normalized = terr(value)
        if normalized:
            positive.append(normalized)
    areas = {v for v in positive if isinstance(v, (float, int))}
    conflict = (negative and bool(positive)) or len(areas) > 1
    value = None if conflict else (next(iter(areas)) if areas else 'да' if positive else 'нет' if negative else None)
    out.update(terrace=value, terrace_evidence=evidence, terrace_source=source)
    if conflict:
        out['flags'] = 'противоречивые поля террасы'
    return out


def card_fields(card, source):
    """Пары подпись/значение внутри карточки. Балкон и лоджия не считаются террасой."""
    pairs = {}
    labels = {'отделка': 'finish', 'тип отделки': 'finish', 'состояние отделки': 'finish',
              'терраса': 'terrace', 'площадь террасы': 'terrace_area'}
    for label in card.select('dt, th, td, span, div, p, b, strong'):
        if label.find(True):
            continue
        name = label.get_text(' ', strip=True).lower().strip(' :\n\t')
        if name not in labels:
            continue
        sibling = label.find_next_sibling()
        if not sibling:
            continue
        value = sibling.get_text(' ', strip=True)
        if value and len(value) <= 100:
            key = labels[name]
            pairs.setdefault(key, set()).add(value)
    # Несколько разных значений одной подписи требуют ручной проверки.
    ambiguous = {k: sorted(v) for k, v in pairs.items() if len(v) > 1}
    fields = {k: next(iter(v)) for k, v in pairs.items() if len(v) == 1}
    out = structured_fields(fields, source)
    if ambiguous:
        out['flags'] = 'противоречивые подписи карточки'
        if 'finish' in ambiguous:
            out.update(finish=None, finish_evidence=json.dumps(ambiguous['finish'], ensure_ascii=False),
                       finish_source=source, finish_scope='lot')
        for key in ('terrace', 'terrace_area'):
            if key in ambiguous:
                out.update(terrace=None, terrace_evidence=json.dumps(ambiguous, ensure_ascii=False),
                           terrace_source=source)
    return out
