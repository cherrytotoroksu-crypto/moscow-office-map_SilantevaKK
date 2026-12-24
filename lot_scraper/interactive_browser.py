"""Ручное прохождение проверки доступа в Chrome. Cookies остаются в памяти браузера."""
import base64
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse


def is_challenge(status, content_type, body):
    if status in (403, 429):
        return True
    if 'html' not in (content_type or '').lower():
        return False
    sample = body[:16000].lower()
    return any(marker in sample for marker in
               (b'cf-chl-', b'challenge-platform', b'showcaptcha', b'verify you are human',
                b'<title>captcha', b'<title>just a moment', b'gorizontal-vertikal'))


def enabled():
    return os.environ.get('OFFICE_INTERACTIVE_BROWSER') == '1'


def launch_options():
    # Для браузерных парсеров проверка проходит в той же сессии, что и загрузка.
    return {'channel': 'chrome', 'headless': False} if enabled() else {}


def goto_with_manual(page, url, **options):
    """Открывает страницу и при проверке доступа ждёт действий пользователя."""
    response = page.goto(url, **options)
    if not enabled() or response is None:
        return response

    def challenged(resp):
        if resp is None:
            return True
        if resp.status in (403, 429):
            return True
        try:
            page.wait_for_load_state('domcontentloaded', timeout=15000)
            return is_challenge(resp.status, resp.headers.get('content-type', ''),
                                page.content().encode('utf-8'))
        except Exception:
            return False

    if not challenged(response):
        return response
    import tkinter as tk
    import uuid
    import msvcrt

    marker = None
    if os.environ.get('OFFICE_INTERACTIVE_WAIT_DIR'):
        marker = Path(os.environ['OFFICE_INTERACTIVE_WAIT_DIR']) / f'interactive-{uuid.uuid4().hex}.wait'
        marker.touch()
    lock = open(Path(tempfile.gettempdir()) / 'office-scraper-interactive.lock', 'a+b')
    try:
        lock.seek(0)
        if not lock.read(1):
            lock.write(b'0')
            lock.flush()
        deadline = time.monotonic() + 600
        while True:
            try:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Истекло ожидание другого диалога')
                time.sleep(0.5)
        root = tk.Tk()
        root.title('Выгрузка офисов')
        root.attributes('-topmost', True)
        tk.Label(root, text='Пройдите проверку в Chrome, затем нажмите «Продолжить».\n' +
                 urlparse(url).hostname, padx=18, pady=12).pack()
        status = tk.Label(root, text='')
        status.pack()
        result = []
        def proceed():
            try:
                resp = page.goto(url, **options)
                if not challenged(resp):
                    result.append(resp)
                    root.destroy()
                    return
            except Exception:
                pass
            status.config(text='Доступ ещё не подтверждён.')
        tk.Button(root, text='Продолжить', command=proceed).pack(side='left', padx=12, pady=12)
        tk.Button(root, text='Пропустить', command=root.destroy).pack(side='right', padx=12, pady=12)
        root.after(120000, root.destroy)
        root.mainloop()
        if not result:
            raise RuntimeError('Проверка доступа не завершена')
        return result[0]
    finally:
        lock.close()
        if marker:
            marker.unlink(missing_ok=True)


def main():
    request = json.load(sys.stdin)
    url = request['url']
    if urlparse(url).scheme != 'https' or os.name != 'nt':
        raise ValueError('Ручной режим доступен для HTTPS в Windows')
    import msvcrt
    from playwright.sync_api import sync_playwright

    # Один диалог на все процессы выгрузки.
    lock = open(Path(tempfile.gettempdir()) / 'office-scraper-interactive.lock', 'a+b')
    lock.seek(0)
    if not lock.read(1):
        lock.write(b'0')
        lock.flush()
    deadline = time.monotonic() + 600
    try:
        while True:
            try:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Истекло ожидание другого диалога')
                time.sleep(0.5)
        with sync_playwright() as p:
            proxy = os.environ.get('HTTPS_PROXY') or os.environ.get('https_proxy')
            browser = p.chromium.launch(channel='chrome', headless=False,
                                        proxy={'server': proxy} if proxy else None)
            try:
                page = browser.new_page()
                def navigate():
                    options = {'referer': request['referer']} if request.get('referer') else {}
                    if request.get('referer'):
                        landing = page.goto(request['referer'], wait_until='domcontentloaded', timeout=45000)
                        if not landing or is_challenge(landing.status, landing.headers.get('content-type', ''),
                                                       landing.body()):
                            return None
                    if request.get('method') == 'POST':
                        body = request['data']
                        payload = {'data': body['json']} if 'json' in body else {'form': body['form']}
                        response = page.context.request.post(url, headers=request['headers'], timeout=45000, **payload)
                    else:
                        response = page.goto(url, wait_until='domcontentloaded', timeout=45000, **options)
                    if not response:
                        return None
                    body = response.body()
                    content_type = response.headers.get('content-type', '')
                    if response.status not in (200, 201) or is_challenge(response.status, content_type, body):
                        return None
                    return dict(url=response.url, status=response.status, headers=response.headers,
                                body=base64.b64encode(body).decode('ascii'))
                try:
                    result = navigate()
                except Exception as exc:
                    raise RuntimeError('Chrome не смог открыть источник') from exc
                if result is None:
                    import tkinter as tk
                    root = tk.Tk()
                    root.title('Выгрузка офисов')
                    root.attributes('-topmost', True)
                    tk.Label(root, text='Пройдите проверку в Chrome, затем нажмите «Продолжить».\n' +
                             urlparse(url).hostname, padx=18, pady=12).pack()
                    status = tk.Label(root, text='')
                    status.pack()
                    holder = {}
                    def proceed():
                        try:
                            value = navigate()
                        except Exception:
                            value = None
                        if value:
                            holder['result'] = value
                            root.destroy()
                        else:
                            status.config(text='Доступ ещё не подтверждён. Проверьте вкладку Chrome.')
                    tk.Button(root, text='Продолжить', command=proceed).pack(side='left', padx=12, pady=12)
                    tk.Button(root, text='Пропустить', command=root.destroy).pack(side='right', padx=12, pady=12)
                    root.after(120000, root.destroy)
                    root.mainloop()
                    result = holder.get('result')
                if result is None:
                    raise RuntimeError('Проверка доступа не завершена')
                print(json.dumps(result))
            finally:
                browser.close()
    finally:
        lock.close()


if __name__ == '__main__':
    main()
