"""Общее ядро выгрузки лотов: схема, загрузка с повторами, разбор чисел, отчёт."""
import re, time, datetime, threading, requests
from finishes import normalize_finish

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:151.0) Gecko/20100101 Firefox/151.0'
HEAD = {'User-Agent': UA, 'Accept-Language': 'ru'}
_http_local = threading.local()


def _http_get(url, **kwargs):
    """В медленном профиле сохраняем соединения отдельно для каждого потока."""
    import os
    if os.environ.get('OFFICE_SNAPSHOT_SLOW') != '1':
        return requests.get(url, **kwargs)
    session = getattr(_http_local, 'session', None)
    if session is None:
        session = _http_local.session = requests.Session()
    try:
        return session.get(url, **kwargs)
    except requests.RequestException:
        session.close()
        _http_local.session = None
        raise
FIELDS = ['project_id', 'sub_id', 'project', 'corpus', 'lot_id', 'lot_name', 'area', 'floor',
          'finish', 'status', 'price_total', 'price_m2', 'url', 'source', 'collected', 'flags', 'terrace',
          'finish_evidence', 'finish_source', 'finish_scope', 'record_type', 'object_metadata',
          'terrace_evidence', 'terrace_source']


def normalize_sub_id(value):
    sub_id = str(value).strip() if value is not None else ''
    return (sub_id or '01').zfill(2)


def terr(v):
    """Значение специализированного поля террасы: площадь либо явный признак."""
    if v is None or v is False or v == '' or v == 0:
        return None
    if isinstance(v, bool):
        return 'да'
    if isinstance(v, (int, float)):
        return float(v) if v > 0 else None
    if isinstance(v, str):
        value = v.strip().casefold()
        area = re.fullmatch(r'([\d\s.,]+)(?:м\s*(?:²|2)|кв\.?\s*м\.?)?', value)
        if area:
            n = num(area[1])
            return n if n and n > 0 else None
        if value in ('да', 'есть', 'true', 'yes', 'терраса', 'с террасой', 'собственная терраса', 'приватная терраса'):
            return 'да'
    return None


def num(s):
    """'33 837 650 ₽' -> 33837650.0; '56,9' -> 56.9; не число -> None"""
    if s is None:
        return None
    t = re.sub(r'[^\d,.\-]', '', str(s).replace('\xa0', '').replace(' ', ''))
    t = t.replace(',', '.')
    if t.count('.') > 1:
        t = t.replace('.', '', t.count('.') - 1)
    try:
        return float(t) if t not in ('', '.', '-') else None
    except ValueError:
        return None


def interactive_get(url, headers, kwargs, post_body=None):
    """Запрашивает ручную проверку только для публичного GET в интерактивном режиме."""
    import base64, hashlib, json, os, subprocess, sys, uuid
    from pathlib import Path
    from urllib.parse import urlparse, parse_qsl
    if os.name != 'nt' or kwargs.keys() - {'params'} or any(
            k.lower() in ('authorization', 'cookie', 'proxy-authorization') for k in headers):
        raise RuntimeError('Ручной режим доступен только для публичного GET в Windows')
    prepared = requests.Request('GET', url, params=kwargs.get('params')).prepare().url
    parsed = urlparse(prepared)
    if parsed.scheme != 'https' or parsed.username or parsed.password or any(re.search(r'token|secret|password|api.?key|auth', k, re.I)
                                       for k, _ in parse_qsl(parsed.query)):
        raise RuntimeError('Ручной режим не передаёт адреса с учётными данными')
    marker = None
    failed = None
    if os.environ.get('OFFICE_INTERACTIVE_WAIT_DIR'):
        wait_dir = Path(os.environ['OFFICE_INTERACTIVE_WAIT_DIR'])
        failed = wait_dir.parent / ('manual-failed-' + hashlib.sha256(parsed.hostname.encode()).hexdigest())
        if failed.exists():
            raise RuntimeError('Ручная проверка этого источника уже не завершилась в текущем сборе')
        marker = wait_dir / f'interactive-{uuid.uuid4().hex}.wait'
        marker.touch()
    try:
        referer = next((v for k, v in headers.items() if k.lower() == 'referer'), None)
        payload = {'url': prepared, 'referer': referer}
        if post_body is not None:
            if not referer or urlparse(referer).scheme != 'https':
                raise RuntimeError('Для ручного POST нужна публичная HTTPS-страница источника')
            payload.update(method='POST', data=post_body, headers=headers)
        p = subprocess.run([sys.executable, str(Path(__file__).with_name('interactive_browser.py'))],
                           input=json.dumps(payload), text=True,
                           capture_output=True, timeout=1250)
        if p.returncode:
            if failed:
                failed.touch()
            raise RuntimeError('Ручная проверка не завершена')
        data = json.loads(p.stdout)
        response = requests.Response()
        response.url, response.status_code = data['url'], data['status']
        response.headers = requests.structures.CaseInsensitiveDict(data['headers'])
        response._content = base64.b64decode(data['body'])
        response.encoding = requests.utils.get_encoding_from_headers(response.headers)
        return response
    finally:
        if marker:
            marker.unlink(missing_ok=True)


def get(url, retries=3, timeout=25, headers=None, status_codes=(200,), **kw):
    import os
    from interactive_browser import is_challenge
    from timeout_policy import request_timeout
    timeout = request_timeout(timeout)
    interactive = os.environ.get('OFFICE_INTERACTIVE_BROWSER') == '1'
    last = None
    timed_out = False
    for i in range(retries):
        try:
            r = _http_get(url, headers={**HEAD, **(headers or {})}, timeout=timeout, **kw)
        except Exception as e:
            last = type(e).__name__
            timed_out = isinstance(e, (requests.exceptions.Timeout, requests.exceptions.ConnectionError))
        else:
            timed_out = False
            content_type = r.headers.get('Content-Type', '')
            challenge = interactive and (
                r.status_code in (403, 429) or
                ('html' in content_type.lower() and is_challenge(r.status_code, content_type, r.content)))
            if challenge and r.status_code != 404:
                return interactive_get(url, headers or {}, kw)
            if r.status_code in status_codes:
                return r
            last = f'HTTP {r.status_code}'
        if i + 1 < retries:
            time.sleep(1.5 * (i + 1))
    if interactive and timed_out and os.environ.get('OFFICE_BROWSER_ON_TIMEOUT') == '1':
        return interactive_get(url, headers or {}, kw)
    raise RuntimeError(f'{url}: {last}')


def post(url, *, headers, timeout, json=None, data=None):
    """POST публичного каталога с ручной проверкой при блокировке."""
    import os
    from interactive_browser import is_challenge
    from timeout_policy import request_timeout
    timeout = request_timeout(timeout)
    try:
        response = requests.post(url, headers=headers, timeout=timeout, json=json, data=data)
    except requests.exceptions.Timeout:
        if (os.environ.get('OFFICE_INTERACTIVE_BROWSER') != '1' or
                os.environ.get('OFFICE_BROWSER_ON_TIMEOUT') != '1'):
            raise
        body = {'json': json} if json is not None else {'form': data}
        return interactive_get(url, headers, {}, post_body=body)
    if os.environ.get('OFFICE_INTERACTIVE_BROWSER') == '1' and is_challenge(
            response.status_code, response.headers.get('Content-Type', ''), response.content):
        body = {'json': json} if json is not None else {'form': data}
        return interactive_get(url, headers, {}, post_body=body)
    return response


class Result:
    """Результат по одному корпусу: лоты + замечания."""
    def __init__(self, target):
        self.t = target
        self.lots = []
        self.notes = []
        self.error = None
        self.stale = None
        self.prev = None

    def add(self, **kw):
        row = {k: None for k in FIELDS}
        row.update(project_id=self.t['project_id'], sub_id=self.t['sub_id'], project=self.t['project'],
                   corpus=self.t['corpus'], source=self.t['url'],
                   collected=datetime.date.today().isoformat())
        row.update(kw)
        flags = []
        original_finish = row['finish']
        row['finish'] = normalize_finish(original_finish)
        if original_finish is not None and not row['finish_evidence']:
            import json
            row['finish_evidence'] = (json.dumps(original_finish, ensure_ascii=False)
                                      if isinstance(original_finish, (dict, list)) else str(original_finish))
        if row['finish_evidence']:
            row['finish_source'] = row['finish_source'] or row['url'] or row['source']
            row['finish_scope'] = row['finish_scope'] or 'lot'
            if not row['finish']:
                flags.append('отделка не распознана или противоречива: см. проверку отделки')
        if row['terrace_evidence']:
            row['terrace_source'] = row['terrace_source'] or row['url'] or row['source']
        if not row['area']:
            flags.append('нет площади')
        if not row['price_total']:
            flags.append('нет цены')
        if row['area'] and row['price_total'] and not row['price_m2']:
            row['price_m2'] = round(row['price_total'] / row['area'])
        if row['area'] and row['price_total'] and row['price_m2']:
            if abs(row['price_total'] / row['area'] - row['price_m2']) / row['price_m2'] > 0.03:
                flags.append('цена и ₽/м² не сходятся')
        row['flags'] = '; '.join(flags + ([row['flags']] if row['flags'] else []))
        self.lots.append(row)
