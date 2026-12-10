"""Отделка лота: нормализация только явных значений и сохранение доказательства."""
import json
import re


def _text(value):
    if isinstance(value, str):
        return re.sub(r'\s+', ' ', value).strip()
    if isinstance(value, dict):
        for key in ('name', 'title', 'label', 'value'):
            if isinstance(value.get(key), str) and value[key].strip():
                return _text(value[key])
    return ''


def normalize_finish(value):
    """Каноническая отделка; тип помещения, коды и boolean не являются отделкой."""
    text = _text(value)
    t = text.lower().replace('ё', 'е')
    if not t or re.search(r'опци|возможн|по запросу|за доп|на выбор|\bили\b|не указан|доступен ремонт|можно заказать', t):
        return None
    if re.search(r'лобби|лифт|фасад|\bмоп\b|общего пользования|паркинг|фойе|дизайн[ -]проект', t):
        return None
    if re.search(r'без\s+(?:внутренней\s+)?(?:отделк|отделочн|ремонт)|чернов|shell\s*(?:&|and|и|[-/])?\s*core', t):
        return 'Без отделки'
    if re.search(r'пред[ -]?чистов|white[ -]?box|вайт[ -]?бокс|под чистовую', t):
        return 'Предчистовая'
    if re.search(r'без.{0,25}отделк|отделк.{0,25}не (?:включ|предусмотр)|не выполн', t):
        return None
    if (re.search(r'готов\w*\s+(?:отделк|ремонт)|чистов|с\s+(?:дизайнерской\s+)?отделк|дизайнерск\w*\s+отделк|офисн\w*\s+отделк|с ремонт|под ключ|fit[ -]?out|с мебелью', t)
            or t in ('отделка', 'готовая', 'дизайнерская')):
        return 'Готовая отделка'
    return None


def finish_fields(value, source=None, scope='lot'):
    """Поля для Result.add; сохраняем и неизвестную исходную формулировку."""
    evidence = (json.dumps(value, ensure_ascii=False, sort_keys=True)
                if isinstance(value, (dict, list)) else _text(value))
    return {'finish': normalize_finish(value), 'finish_evidence': evidence or None,
            'finish_source': source, 'finish_scope': scope if evidence else None}


def from_fields(data, source=None):
    """Читаем только поля отделки, без угадывания по описанию всего проекта."""
    values = [(key, data[key]) for key in
              ('finishing', 'finish', 'facing', 'repair_type', 'finishing_type', 'decoration', 'FINISHING')
              if data.get(key) is not None and data[key] != '']
    recognized = [(key, value, normalize_finish(value)) for key, value in values]
    labels = {label for _, _, label in recognized if label}
    if len(labels) == 1:
        key, value, label = next(x for x in recognized if x[2])
        return {**finish_fields(value, source), 'finish': label,
                'finish_evidence': json.dumps({key: value}, ensure_ascii=False, sort_keys=True)}
    if values:
        return {**finish_fields(dict(values), source), 'finish': None}
    return {}


def forma_finish(lot, source=None):
    """Словарь подтверждён attributesData.finish в ответах FORMA.

    woWhitebox — фильтр сайта, а не доказательство отделки конкретного лота.
    """
    labels, evidence = set(), {}
    attrs = lot.get('attributes') or {}
    if isinstance(attrs, dict):
        for key, label in (('unfinished', 'Без отделки'), ('whiteBox', 'Предчистовая'), ('finish', 'Готовая отделка')):
            if attrs.get(key) in (True, 1, 'true'):
                labels.add(label)
                evidence[key] = attrs[key]
    group = (lot.get('attributesData') or {}).get('finish') or {}
    if isinstance(group, dict):
        for key, item in group.items():
            if isinstance(item, dict) and item.get('value') in (True, 1, 'true'):
                label = normalize_finish(item.get('name'))
                if label:
                    labels.add(label)
                    evidence[key] = item
    if not evidence:
        return from_fields(lot, source)
    return {'finish': next(iter(labels)) if len(labels) == 1 else None,
            'finish_evidence': json.dumps(evidence, ensure_ascii=False, sort_keys=True),
            'finish_source': source, 'finish_scope': 'lot'}
