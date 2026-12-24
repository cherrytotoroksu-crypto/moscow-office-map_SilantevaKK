"""Сверка каталога STONE без изменения истории выгрузок."""
import argparse
import json
import os
from pathlib import Path

from targets import T
from sites.stone import run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--project', help='ID проекта')
    args = parser.parse_args()
    os.environ['OFFICE_SNAPSHOT_SLOW'] = '1'
    rows = []
    for target in T:
        if target['site'] != 'stone' or (args.project and str(target['project_id']) != args.project):
            continue
        result = run(target)
        rows.append(dict(project_id=target['project_id'], sub_id=target['sub_id'], project=target['project'], corpus=target['corpus'], url=target['url'],
                         api_projects=target.get('stone_projects'), error=result.error,
                         lots=len(result.lots), notes=result.notes))
        print(target['project'], target['corpus'], len(result.lots), result.error or '', flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
