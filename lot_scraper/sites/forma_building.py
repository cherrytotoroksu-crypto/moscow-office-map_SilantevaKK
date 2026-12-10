"""Продажа здания FORMA целиком: данные конкретного проекта из __NEXT_DATA__."""
import json
import re
from urllib.parse import unquote

from bs4 import BeautifulSoup
from core import Result, get, num


def parse_page(html, slug):
    soup = BeautifulSoup(html, 'lxml')
    script = soup.find('script', id='__NEXT_DATA__')
    if not script:
        raise ValueError('FORMA: данные проекта не найдены')
    props = json.loads(script.string)['props']['pageProps']
    item = next((item for item in props.get('projectsItem', []) if item.get('slug') == unquote(slug)), None)
    if not item or item.get('hide') or item.get('status') is False:
        raise ValueError('FORMA: предложение нужного здания недоступно')
    about = BeautifulSoup(item.get('about_project_short') or '', 'lxml').get_text(' ', strip=True)
    if 'здание целиком' not in about.lower():
        raise ValueError('FORMA: продажа здания целиком больше не подтверждается')
    metrics = {BeautifulSoup(row.get('title') or '', 'lxml').get_text(' ', strip=True): row.get('sticker')
               for row in props.get('projectBlockInfo', [])}
    gross, office = num(metrics.get('Общая площадь')), num(metrics.get('Офисная площадь'))
    if not gross or not office or office > gross:
        raise ValueError('FORMA: общая и офисная площади отсутствуют или противоречат друг другу')
    # Цена карточек других проектов из меню и min_price проекта не являются ценой здания.
    offer = soup.select_one('[class*="ProjectInfoContainer_container__left"]')
    if not offer or not re.search(r'Цена\s+по\s+запросу', offer.get_text(' ', strip=True), re.I):
        raise ValueError('FORMA: условия цены изменились, требуется проверка предложения')
    metadata = {'Общая площадь корпуса': gross, 'Площадь офисов корпуса': office,
                'Адрес': metrics.get('Адрес')}
    if re.search(r'класса\s+[АA]\b', about):
        metadata['Класс'] = 'A'
    deadline = metrics.get('Ввод в эксплуатацию') or ''
    match = re.search(r'([1-4])\s*квартал\s*(20\d{2})', deadline)
    if match:
        metadata.update({'Квартал ввода': int(match.group(1)), 'Год ввода': int(match.group(2))})
    return {'lot_id': None, 'lot_name': item.get('title_get_front') or item['title'],
            'area': gross, 'floor': None, 'price_total': None, 'record_type': 'Здание',
            'object_metadata': json.dumps(metadata, ensure_ascii=False),
            'flags': f'здание целиком; общая площадь {gross:g} м², офисная {office:g} м²; цена по запросу; ID лота не опубликован'}


def run(target):
    result = Result(target)
    try:
        row = parse_page(get(target['url'], timeout=40).text, target['forma_slug'])
        result.add(**row, status='В продаже', url=target['url'])
        result.notes.append('Один объект — здание целиком. В площадь лота записана общая площадь здания; офисная площадь хранится отдельно')
    except Exception as exc:
        result.error = str(exc)
    return result
