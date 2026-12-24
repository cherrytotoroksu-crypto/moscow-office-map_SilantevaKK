"""Проверка настроенных каталогов Upside без изменения истории выгрузок."""
import concurrent.futures
import datetime
import importlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'lot_scraper'), str(ROOT / 'lot_scraper/sites')]
from targets import T, RESEARCH_TARGETS


def key(t):
    return f"{t['project_id']}|{t['sub_id']}"


def worker(k):
    t = next(t for t in T + RESEARCH_TARGETS if key(t) == k)
    r = importlib.import_module(t['site']).run(t)
    return dict(key=k, project=t['project'], error=r.error, notes=r.notes,
                lots=len(r.lots), finish=sum(bool(x.get('finish')) for x in r.lots),
                terrace=sum(x.get('terrace') == 'да' for x in r.lots),
                area=round(sum(x.get('area') or 0 for x in r.lots), 2))


def check(t):
    try:
        p = subprocess.run([sys.executable, '-X', 'utf8', __file__, '--worker', key(t)],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=75)
        if p.returncode:
            raise RuntimeError(p.stderr[-500:])
        return json.loads(p.stdout.splitlines()[-1])
    except (subprocess.TimeoutExpired, ValueError, RuntimeError) as exc:
        return dict(key=key(t), project=t['project'], error=str(exc), lots=None)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--worker':
        print(json.dumps(worker(sys.argv[2]), ensure_ascii=True))
    else:
        targets = [t for t in T + RESEARCH_TARGETS if 'upside' in t['project'].lower()]
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(check, targets))
        out = ROOT / 'outputs/upside_audit'
        out.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        (out / f'audit_{stamp}.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(results, ensure_ascii=False, indent=2))
