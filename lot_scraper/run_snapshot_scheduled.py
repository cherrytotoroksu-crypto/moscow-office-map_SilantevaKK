"""Run a local snapshot with a dated log. Intended for Windows Task Scheduler."""
import datetime as dt
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
logs = here / 'snapshots' / 'logs'
logs.mkdir(parents=True, exist_ok=True)
with (logs / (dt.datetime.now().strftime('%Y-%m-%d_%H-%M-%S') + '.log')).open('w', encoding='utf-8') as log:
    result = subprocess.run(
        [sys.executable, '-X', 'utf8', '-u', str(here / 'snapshot_history.py'), 'collect'],
        cwd=here, stdout=log, stderr=subprocess.STDOUT,
    )
    if result.returncode == 0:
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', '-u', str(here / 'snapshot_history.py'), 'retry', '--workers', '2'],
            cwd=here, stdout=log, stderr=subprocess.STDOUT,
        )
    if result.returncode == 0:
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', str(here / 'analytics_series.py'), '--latest'],
            cwd=here, stdout=log, stderr=subprocess.STDOUT,
        )
sys.exit(result.returncode)
