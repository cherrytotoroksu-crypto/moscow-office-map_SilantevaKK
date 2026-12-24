"""Проверка доступности каталогов без записи изменений в свод."""
from concurrent.futures import ThreadPoolExecutor
import requests

URLS = [
    'https://omnitower.moscow/wp-json/wp/v2/offices?per_page=1',
    'https://omni.ava-case.site/wp-json/wp/v2/offices?per_page=1',
    'https://sezar-group.ru/commercial?project=city4',
    'https://sezar-group.ru/projects/city4/commercial/2200238472',
]


def probe(url):
    try:
        r = requests.get(url, timeout=15)
        return (url, r.status_code, len(r.content), r.headers.get('X-WP-Total'))
    except requests.RequestException as exc:
        return (url, type(exc).__name__)


if __name__ == '__main__':
    for result in ThreadPoolExecutor(4).map(probe, URLS):
        print(*result)
