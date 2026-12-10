"""Сверка предложений Q3 с выгрузкой одного корпуса."""
import collections
import re
import unicodedata
from typing import NamedTuple

from core import normalize_sub_id, num


MATCHED = 'Сопоставлен'
REVIEW = 'Требует сверки'
ONLY_Q4 = 'Есть только в данных Q4'
NOT_FOUND = 'Не найден в проверенной выгрузке'
NOT_CHECKED = 'Не проверен в Q4'

COMPARISON_HEADERS = [
    'ID проекта', 'ID корпуса (SubID)', 'Проект', 'Корпус', 'ID лота Q3', 'ID лота Q4',
    'Результат сверки', 'Основание', 'Площадь Q3, м²', 'Площадь Q4, м²', 'Этаж Q3', 'Этаж Q4',
    'Цена Q3, ₽', 'Цена Q4, ₽', 'Изменение цены, %', 'Дата данных Q4', 'Актуальность Q4',
]
COMPARISON_WIDTHS = [11, 12, 31, 24, 21, 21, 34, 41, 15, 15, 12, 12, 18, 18, 15, 17, 30]


class ComparisonRow(NamedTuple):
    project_id: int
    sub_id: str
    project: str | None
    corpus: str | None
    q3_id: str | None
    q4_id: str | None
    status: str
    reason: str
    q3_area: float | None
    q4_area: float | None
    q3_floor: object
    q4_floor: object
    q3_price: float | None
    q4_price: float | None
    price_change: float | None
    q4_date: object
    q4_source: str | None


def text_id(value):
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value if value is not None else '').strip().lstrip('№').strip()
    return unicodedata.normalize('NFC', text).casefold()


def normalized_floor(value):
    text = unicodedata.normalize('NFKC', str(value if value is not None else '')).strip()
    if re.fullmatch(r'-?\d+(?:[.,]0+)?', text):
        return str(int(num(text)))
    return re.sub(r'\s*[-–—]\s*', '-', text).casefold() or None


def parameter_conflicts(prior, now):
    q3_type = prior.get('Здание/блок') or 'Блок'
    q4_type = now.get('record_type') or 'Блок'
    q3_area, q4_area = num(prior.get('Площадь лота')), num(now.get('area'))
    q3_floor, q4_floor = normalized_floor(prior.get('Этаж')), normalized_floor(now.get('floor'))
    fields = []
    if q3_type != q4_type:
        fields.append('тип предложения')
    if q3_area and q4_area and abs(q3_area - q4_area) > 2:
        fields.append('площадь')
    if q3_type != 'Здание' and q3_floor and q4_floor and q3_floor != q4_floor:
        fields.append('этаж')
    return ', '.join(fields)


def comparison_rows(key, old, new, current_coverage, *, date_value=None):
    """Одна строка содержит пару только при однозначном ID и согласованных параметрах."""
    pid, sub = key.split('|')
    old_ids = collections.Counter(text_id(row.get('ID лота')) for row in old)
    new_by_id = collections.defaultdict(list)
    for j, row in enumerate(new):
        new_by_id[text_id(row.get('lot_id'))].append(j)
    used = set()
    conflicts = {}
    sample_old, sample_new = (old[0] if old else {}), (new[0] if new else {})
    project = sample_old.get('Название проекта') or sample_new.get('project')
    corpus = sample_old.get('Название корпуса') or sample_new.get('corpus')

    def make(prior, now, status, reason):
        q3_id, q4_id = prior.get('ID лота'), now.get('lot_id')
        q3_price, q4_price = num(prior.get('Стоимость лота с НДС')), num(now.get('price_total'))
        delta = (q4_price / q3_price - 1 if status == MATCHED and (q3_price or 0) > 0
                 and (q4_price or 0) > 0 else None)
        date = now.get('slice_date')
        return ComparisonRow(
            int(pid), normalize_sub_id(sub), project, corpus,
            str(q3_id) if q3_id is not None else None, str(q4_id) if q4_id is not None else None,
            status, reason, num(prior.get('Площадь лота')), num(now.get('area')), prior.get('Этаж'), now.get('floor'),
            q3_price, q4_price, delta, date_value(date) if date_value else date, now.get('slice_source'),
        )

    for prior in old:
        identity = text_id(prior.get('ID лота'))
        matches = new_by_id.get(identity, [])
        if not identity:
            yield make(prior, {}, REVIEW, 'В Q3 отсутствует ID лота')
        elif old_ids[identity] > 1 or len(matches) > 1:
            yield make(prior, {}, REVIEW, 'ID лота повторяется в Q3 или Q4')
        elif matches:
            j = matches[0]
            conflict = parameter_conflicts(prior, new[j])
            if conflict:
                conflicts[j] = f'Одинаковый ID, расходятся параметры: {conflict}'
                yield make(prior, {}, REVIEW, conflicts[j])
            else:
                used.add(j)
                yield make(prior, new[j], MATCHED, 'Совпал уникальный ID лота внутри корпуса')
        else:
            status = NOT_FOUND if current_coverage else NOT_CHECKED
            yield make(prior, {}, status, 'ID лота отсутствует в данных Q4')

    for j, now in enumerate(new):
        if j in used:
            continue
        identity = text_id(now.get('lot_id'))
        if not identity:
            yield make({}, now, REVIEW, 'В Q4 отсутствует ID лота')
        elif j in conflicts:
            yield make({}, now, REVIEW, conflicts[j])
        elif old_ids[identity] > 1 or len(new_by_id[identity]) > 1:
            yield make({}, now, REVIEW, 'ID лота повторяется в Q3 или Q4')
        else:
            yield make({}, now, ONLY_Q4, 'ID лота отсутствует в данных Q3')
