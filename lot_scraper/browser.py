"""Отрисовка страниц обычным Chromium (Playwright) для сайтов, где лоты строит JS.
Ничего не обходим: открываем страницу как обычный посетитель, ждём карточки, листаем вниз."""
import os, threading
from playwright.sync_api import sync_playwright
from interactive_browser import goto_with_manual, launch_options
from timeout_policy import browser_timeout_ms

_lock = threading.Lock()
_cache = {}


def clear_render_cache():
    """Начать новую выгрузку без HTML предыдущего запуска."""
    with _lock:
        _cache.clear()


def stone_catalog_page(url, timeout=45000):
    """Прочитать публичный каталог STONE через Chrome при сетевом сбое."""
    import json
    from urllib.parse import urlparse
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.netloc != 'stone.ru' or parsed.path != '/api/lots':
        raise ValueError('Ожидается публичный каталог STONE')
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='chrome', headless=True)
        try:
            page = browser.new_page(extra_http_headers={'Accept': 'application/json'})
            response = page.goto(url, wait_until='commit', timeout=timeout, referer='https://stone.ru/')
            if not response or response.status != 200 or urlparse(response.url).netloc != 'stone.ru':
                raise RuntimeError('Chrome не получил каталог STONE')
            data = json.loads(response.body())
            if not isinstance(data, dict) or not isinstance(data.get('data'), list) or not isinstance(data.get('meta'), dict):
                raise RuntimeError('Chrome получил ответ без данных каталога STONE')
            return data
        finally:
            browser.close()


def public_peredelkino_pages(urls, concurrency=4, timeout=60000):
    """Прочитать публичные страницы каталога одним сеансом Chrome."""
    import asyncio
    from urllib.parse import urlparse
    from playwright.async_api import async_playwright

    for url in urls:
        parsed = urlparse(url)
        if (parsed.scheme != 'https' or parsed.netloc != 'peredelkino-park.ru'
                or not parsed.path.startswith('/vybor-po-parametram/')):
            raise ValueError('Ожидается публичная карточка Переделкино')

    async def fetch():
        async with async_playwright() as p:
            browser = await p.chromium.launch(channel='chrome', headless=True)
            context = await browser.new_context()
            gate = asyncio.Semaphore(concurrency)

            async def one(url):
                async with gate:
                    last = None
                    for _ in range(2):
                        page = await context.new_page()
                        try:
                            response = await page.goto(url, wait_until='commit', timeout=timeout)
                            if not response or response.status != 200 or response.url.rstrip('/') != url.rstrip('/'):
                                raise ValueError('Страница недоступна или перенаправлена')
                            body = await response.body()
                            if b'__NUXT_DATA__' not in body:
                                raise ValueError('Данные каталога отсутствуют')
                            return body
                        except Exception as exc:
                            last = type(exc).__name__
                        finally:
                            await page.close()
                    return RuntimeError(f'Карточка недоступна через Chrome: {last}')

            try:
                return await asyncio.gather(*(one(url) for url in urls))
            finally:
                await browser.close()

    return asyncio.run(fetch())


def public_svg(url, timeout=60000):
    """Загрузить публичную SVG-инфографику Tilda через Chrome после сетевого сбоя."""
    from urllib.parse import urlparse
    parsed = urlparse(url)
    if (parsed.scheme != 'https' or parsed.netloc != 'static.tildacdn.com'
            or not parsed.path.lower().endswith('.svg') or parsed.query or parsed.fragment):
        raise ValueError('Ожидается публичный SVG-файл Tilda')
    with sync_playwright() as p:
        proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
        options = {'proxy': {'server': proxy}} if proxy else {}
        try:
            browser = p.chromium.launch(channel='chrome', headless=True, **options)
        except Exception:
            browser = p.chromium.launch(headless=True, **options)
        try:
            page = browser.new_page()
            response = page.goto(url, wait_until='commit', timeout=timeout)
            if not response or response.status != 200 or response.url != url:
                raise ValueError('SVG-файл недоступен или перенаправлен')
            body = response.body()
            if b'<svg' not in body[:4096].lower():
                raise ValueError('Вместо SVG получен другой документ')
            return body
        finally:
            browser.close()


def render(url, selector, scroll=True, timeout=45000, wait_ms=2500, click=None,
           wait_until='domcontentloaded', selector_timeout=15000):
    """Вернуть HTML после появления selector и дозагрузки прокруткой. Результат кешируется на запуск."""
    key = (url, selector, click, wait_until, selector_timeout)
    with _lock:
        if key in _cache:
            return _cache[key]
        with sync_playwright() as p:
            proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
            b = p.chromium.launch(proxy={'server': proxy} if proxy else None,
                                  timeout=min(timeout, 15000), **launch_options())
            pg = b.new_page()
            try:
                goto_with_manual(pg, url, wait_until=wait_until, timeout=browser_timeout_ms(timeout))
                pg.wait_for_selector(selector, timeout=browser_timeout_ms(selector_timeout))
                if click:
                    for _ in range(60):
                        btn = pg.query_selector(click)
                        if not btn or not btn.is_visible():
                            break
                        try:
                            btn.click(timeout=4000)
                        except Exception:
                            btn.evaluate('e => e.click()')
                        pg.wait_for_timeout(wait_ms)
                if scroll:
                    # Подгрузка может запаздывать на один цикл прокрутки.
                    prev, stable = -1, 0
                    for _ in range(40):
                        n = len(pg.query_selector_all(selector))
                        stable = stable + 1 if n == prev else 0
                        if stable >= 3:
                            break
                        prev = n
                        pg.mouse.wheel(0, 20000)
                        pg.wait_for_timeout(wait_ms)
                html = pg.content()
            finally:
                b.close()
        _cache[key] = html
        return html
