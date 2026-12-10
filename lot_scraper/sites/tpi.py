"""Открытый all-spaces API официальных сайтов TPI; только опубликованные офисы на продажу."""
import json
from collections import Counter

from core import Result, get, num
from finishes import finish_fields, normalize_finish

API = 'https://bd.tpicompany.ru/api/v1/all-spaces'


def parse_payload(payload, target, source):
    settings = payload.get('project_settings') or {}
    project_id = str(target['tpi_project'])
    if str(settings.get('tid')) != project_id:
        raise ValueError('TPI: ответ другого проекта')
    data = payload.get('data')
    if not isinstance(data, list):
        raise ValueError('TPI: отсутствует полный список data')
    result = Result(target)
    metadata = json.dumps({'Адрес': settings.get('address')}, ensure_ascii=False)
    seen, excluded = {}, Counter()
    for item in data:
        if str(item.get('field_object_term_id')) != project_id:
            raise ValueError('TPI: в списке обнаружен лот другого проекта')
        if item.get('field_feed_site') is not True:
            excluded['не опубликован на сайте'] += 1
            continue
        if item.get('field_deal_type') != 'продажа':
            excluded['не продажа'] += 1
            continue
        if item.get('field_lot_status') != 'свободно':
            excluded['не свободен'] += 1
            continue
        if item.get('field_object_type') != 'офис':
            excluded['не офис'] += 1
            continue
        if item.get('field_owner') != 'собственник':
            excluded['нет подтверждения предложения собственника'] += 1
            continue
        identity = item.get('field_lot_id')
        deal = item.get('deal_data')
        if not identity or not isinstance(deal, dict):
            raise ValueError('TPI: офис без ID или данных сделки')
        identity = str(identity)
        if identity in seen:
            if seen[identity] != item:
                raise ValueError('TPI: противоречивые дубли лота ' + identity)
            continue
        seen[identity] = item
        # Официальный сайт показывает field_finishing, затем field_repair.
        # field_finishing_avito — отдельная укрупнённая классификация канала экспорта.
        primary = deal.get('field_finishing') or deal.get('field_repair')
        evidence = {key: deal[key] for key in ('field_finishing', 'field_repair', 'field_finishing_avito')
                    if deal.get(key)}
        finishing = finish_fields(primary, source)
        if evidence:
            finishing['finish_evidence'] = json.dumps(evidence, ensure_ascii=False, sort_keys=True)
            finishing['finish_scope'] = 'lot'
        labels = {normalize_finish(deal[key]) for key in ('field_finishing', 'field_repair')
                  if deal.get(key) and normalize_finish(deal[key])}
        if len(labels) > 1:
            finishing['finish'] = None
        flags = ['Предложение собственника в проекте редевелопмента']
        if deal.get('field_nalog'):
            flags.append('Налоговый режим по источнику: ' + str(deal['field_nalog']))
        if deal.get('field_nalog') != 'ндс включен':
            flags.append('Включение НДС в опубликованную цену не подтверждено')
        if deal.get('field_finishing_avito') and normalize_finish(deal['field_finishing_avito']) != normalize_finish(primary):
            flags.append('отделка в классификации Авито отличается; использовано поле официального сайта')
        price = num(deal.get('field_price'))
        if num(item.get('field_old_price')) and num(item['field_old_price']) != price:
            flags.append('цена до скидки ' + str(item['field_old_price']))
        result.add(lot_id=identity, lot_name='Офис', area=num(deal.get('field_total_square')),
                   floor=num(deal.get('field_floor')), status='В продаже', price_total=price,
                   **finishing, url=target['url'], flags='; '.join(flags), object_metadata=metadata)
    result.notes.append('Источник: ' + source)
    result.notes.append(f'В полном ответе {len(data)} записей; выбрано офисов на продажу: {len(result.lots)}')
    result.notes.extend(f'Исключено ({reason}): {count}' for reason, count in sorted(excluded.items()))
    return result


def run(target):
    source = API + '?tid=' + str(target['tpi_project'])
    try:
        payload = get(source, timeout=45).json()
        return parse_payload(payload, target, source)
    except Exception as exc:
        result = Result(target)
        result.error = str(exc)
        return result
