"""Проверка открытого каталога Upside для будущего проекта на Ленинградском."""
import json
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from core import Result, get, num

CATALOG = 'https://upside.ru/podbor-nedvizhimosti/ofisy/'
NAME = re.compile(r'(?:upside\s+grande|апсайд\s+гранде|upside\s+на\s+ленинградском|апсайд\s+ленинградский)', re.I)


def project_links(html, base=CATALOG):
    """Принимаем только ссылки официального сайта с явным названием проекта."""
    soup = BeautifulSoup(html, 'lxml')
    links = []
    for a in soup.select('a[href]'):
        url = urljoin(base, a['href'])
        parsed = urlparse(url)
        if (parsed.scheme == 'https' and parsed.hostname in {'upside.ru', 'www.upside.ru'}
                and NAME.search(a.get_text(' ', strip=True))):
            links.append(url)
    return list(dict.fromkeys(links))


def office_offers(html, page_url):
    """Читаем только явно опубликованные свободные офисы с ID и ценой."""
    soup = BeautifulSoup(html, 'lxml')
    found = {}
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(tag.get_text())
        except (ValueError, TypeError):
            continue
        objects = data if isinstance(data, list) else [data]
        for offer in objects:
            if not isinstance(offer, dict) or offer.get('@type') != 'Offer':
                continue
            item = offer.get('itemOffered') or {}
            if not isinstance(item, dict) or not re.search(r'офис|office', str(item.get('name', '')), re.I):
                continue
            if re.search(r'ритейл|retail|аренда|rent', str(item.get('name', '')), re.I):
                continue
            if str(offer.get('availability', '')).rstrip('/').rsplit('/', 1)[-1] != 'InStock':
                continue
            function = str(offer.get('businessFunction', '')).rstrip('/').rsplit('/', 1)[-1].rsplit('#', 1)[-1]
            sale = function.casefold() == 'sell'
            sale = sale or bool(re.search(r'продаж|for sale', str(offer.get('name', '')), re.I))
            if not sale:
                continue
            identifier = item.get('identifier') or item.get('sku')
            size = item.get('floorSize') or {}
            area = num(size.get('value')) if isinstance(size, dict) else None
            price = num(offer.get('price'))
            url = urljoin(page_url, offer.get('url') or page_url)
            if (not isinstance(identifier, (str, int)) or not area or area <= 0 or not price or price <= 0
                    or urlparse(url).hostname not in {'upside.ru', 'www.upside.ru'}
                    or offer.get('priceCurrency') != 'RUB'):
                continue
            found[str(identifier)] = dict(lot_id=str(identifier), lot_name=item['name'],
                area=area, price_total=price, status='В продаже', url=url)
    return list(found.values())


def run(target):
    result = Result(target)
    try:
        page = get(CATALOG, timeout=20, retries=1)
        links = project_links(page.content, page.url)
        if not links:
            result.error = 'Upside: проект не найден в публичном каталоге, открытые продажи не подтверждены'
            return result
        seen = set()
        for link in links:
            response = get(link, timeout=20, retries=1)
            if urlparse(response.url).hostname not in {'upside.ru', 'www.upside.ru'}:
                raise ValueError('перенаправление с официального сайта')
            for lot in office_offers(response.content, response.url):
                if lot['lot_id'] not in seen:
                    seen.add(lot['lot_id'])
                    result.add(**lot)
        if not result.lots:
            result.error = 'Upside: проект найден, но свободные офисы с ID и ценами не опубликованы'
    except Exception as exc:  # noqa: BLE001
        result.error = f'Upside: {exc}'
    return result
