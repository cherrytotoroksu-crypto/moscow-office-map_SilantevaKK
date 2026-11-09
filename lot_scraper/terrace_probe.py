"""Проверка пропусков по террасам: прогоняет парсеры как обычно, но запоминает все ответы сайтов и ищет в них слова/поля про террасу
(terrace, террас, patio, loggia, лодж, balcon, балкон, roof, кровл, веранд). Для каждого корпуса пишет, что нашлось и в каком виде —
по этому видно, отдаёт ли сайт признак террасы, который парсер пока не читает.

    python lot_scraper/terrace_probe.py                 все корпуса, у которых нет признака террасы в парсере
    python lot_scraper/terrace_probe.py 139|01 153|01   только выбранные
Результат: lot_scraper/out/terrace_probe_<дата>.txt (и краткая сводка в консоли)."""
import re, sys, json, datetime, threading, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'sites'))
sys.stdout.reconfigure(encoding='utf-8')
import engine, requests, browser                       # noqa: E402

PAT = re.compile(r'(terrac\w*|террас\w*|patio|патио|loggia\w*|лодж\w*|balcon\w*|балкон\w*|roof\w*|кровл\w*|веранд\w*|summer_?prem\w*)', re.I)
HAS_TERRACE = {'stone', 'level', 'chalet', 'auto'}      # здесь признак уже читается
tl = threading.local()
store = collections.defaultdict(list)                  # ключ корпуса -> тексты ответов
lock = threading.Lock()


def keep(text):
    k = getattr(tl, 'key', None)
    if k and isinstance(text, str):
        with lock:
            store[k].append(text[:3_000_000])


_orig_request = requests.sessions.Session.request


def _request(self, method, url, **kw):
    r = _orig_request(self, method, url, **kw)
    try:
        keep(r.text)
    except Exception:                                 # noqa: BLE001
        pass
    return r


requests.sessions.Session.request = _request
_orig_render = browser.render


def _render(*a, **k):
    html = _orig_render(*a, **k)
    keep(html)
    return html


browser.render = _render
_orig_run_one = engine._run_one


def _run_one(t, dead=False):
    tl.key = engine.key_of(t['project_id'], t['sub_id'])
    return _orig_run_one(t, dead)


engine._run_one = _run_one


def contexts(texts):
    found = collections.defaultdict(collections.Counter)
    for t in texts:
        for m in PAT.finditer(t):
            a, b = max(0, m.start() - 30), m.end() + 40
            ctx = re.sub(r'\s+', ' ', t[a:b])
            found[m.group(1).lower()][ctx] += 1
    return found


def main():
    args = sys.argv[1:]
    chosen = [t for t in engine.T if (engine.key_of(t['project_id'], t['sub_id']) in args if args else t['site'] not in HAS_TERRACE)]
    if not chosen:
        sys.exit('нет корпусов для проверки')
    print(f'Корпусов: {len(chosen)}')
    res = engine.run_targets(chosen, lambda k, s, r: print(k, s, (len(r.lots) if r else '')))
    lines, summ = [], []
    for r in res:
        k = engine.key_of(r.t['project_id'], r.t['sub_id'])
        f = contexts(store.get(k, []))
        head = f"{r.t['project']} / {r.t['corpus']} [{k}] сайт={r.t['site']} лотов={len(r.lots)}" + (f' ОШИБКА: {r.error}' if r.error else '')
        lines.append(head)
        if not f:
            lines.append('   признаков террасы/балкона в ответах сайта нет')
        for word, c in sorted(f.items(), key=lambda i: -sum(i[1].values())):
            lines.append(f'   «{word}» x{sum(c.values())}:')
            for ctx, n in c.most_common(3):
                lines.append(f'       {n}x  {ctx}')
        summ.append((head, sorted(f)))
    out = HERE / 'out' / f'terrace_probe_{datetime.datetime.now():%d.%m.%Y_%H%M}.txt'
    out.parent.mkdir(exist_ok=True)
    out.write_text('\n'.join(lines), encoding='utf-8')
    for head, words in summ:
        print(head[:90], '->', ', '.join(words) or 'нет')
    print('Подробно:', out)


if __name__ == '__main__':
    main()
