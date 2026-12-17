"""МФК Крёкшино: предложение здания целиком на сайте застройщика."""
import json
import re

from bs4 import BeautifulSoup

from core import Result, get, num


def parse_page(html):
    soup = BeautifulSoup(html, 'lxml')
    records = soup.select_one('#allrecords')
    text = records.get_text(' ', strip=True) if records else ''
    if ('приобретение здания целиком' not in text or 'Получить предложение' not in text
            or 'ООО СЗ «АЛЬФА»' not in text):
        raise ValueError('Крёкшино: сайт застройщика не подтверждает предложение здания целиком')

    tab = next((item for item in records.select('button[role="tab"][aria-controls]')
                if re.fullmatch(r'1\s*[-–]\s*5\s+этаж', item.get_text(' ', strip=True))), None)
    plan = records.find(id=tab['aria-controls']) if tab else None
    area = re.search(r'([\d\s.,]+)\s*м²', plan.get_text(' ', strip=True)) if plan else None
    gross = re.search(r'общая площадь\s+([\d\s.,]+)\s*м²', text, re.I)
    area = num(area[1]) if area else None
    gross = num(gross[1]) if gross else None
    if not area or not gross or area > gross:
        raise ValueError('Крёкшино: продвигаемая и общая площади здания отсутствуют или не согласуются')

    metadata = {'Общая площадь корпуса': gross}
    if 'объект введен в эксплуатацию' in text:
        metadata.update({'Введен / не введен': 'Введен', 'Фаза проекта': 'сдан'})
    return dict(lot_id='МФК целиком', lot_name='МФК целиком', area=area, status='Наличие уточняется', record_type='Здание',
                object_metadata=json.dumps(metadata, ensure_ascii=False),
                flags='Вариант приобретения целиком; наличие и цена не подтверждены, площадь включает неофисные помещения')


def run(target):
    result = Result(target)
    try:
        result.add(**parse_page(get(target['url']).content), url=target['url'])
        result.notes.append('Сайт показывает варианты приобретения здания и этажей; наличие здания целиком требует подтверждения')
    except Exception as exc:
        result.error = str(exc)
    return result
