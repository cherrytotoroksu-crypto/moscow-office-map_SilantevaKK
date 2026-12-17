"""Inspect one registered parser without changing snapshots or publishing lots."""
import argparse
import importlib
import json

import snapshot_history as history


def diagnose(target_key):
    matches = [t for t, _ in history.targets() if history.key(t) == target_key]
    if len(matches) != 1:
        raise ValueError('Target must identify one registered corpus')
    target = matches[0]
    result = importlib.import_module(target['site']).run(target)
    lots = [r for r in result.lots if str(r.get('status') or '').strip().casefold() == 'в продаже']
    issues = history.identity_issues([r.get('lot_id') for r in lots])
    missing = [dict(name=str(r.get('lot_name') or '')[:100], floor=r.get('floor'), area=r.get('area'))
               for r in lots if not str(r.get('lot_id') or '').strip()][:3]
    return dict(target=target_key, site=target['site'], count=len(lots), identity=issues,
                missing_examples=missing, failed=bool(result.error))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('target', help='Registered project_id|sub_id')
    args = parser.parse_args()
    print(json.dumps(diagnose(args.target), ensure_ascii=True))
