"""Проверка публичных страниц трёх проектов."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import requests
from bs4 import BeautifulSoup

URLS = {
    'city4': 'https://sezar-group.ru/commercial?project=city4',
    'omni': 'https://omnitower.moscow/offices/',
    'varst': 'https://wwgroup.ru/varst',
}
OUT = Path(__file__).resolve().parent.parent / 'outputs' / 'three_catalogs'


def fetch(item):
    name, url = item
    try:
        r = requests.get(url, timeout=(15, 45), headers={'User-Agent': 'Mozilla/5.0'})
        r.raise_for_status()
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / (name + '.html')).write_text(r.text, encoding='utf-8')
        soup = BeautifulSoup(r.text, 'html.parser')
        scripts = [s.get('src') for s in soup.select('script[src]')]
        print(name, r.status_code, len(r.content), 'scripts', scripts[:18], flush=True)
    except requests.RequestException as exc:
        print(name, type(exc).__name__, flush=True)


if __name__ == '__main__':
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(fetch, URLS.items()))
