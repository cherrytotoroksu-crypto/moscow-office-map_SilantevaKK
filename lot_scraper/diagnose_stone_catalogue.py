"""Read-only inspection of registered STONE catalogue scopes."""
import argparse
from collections import Counter
import json

import snapshot_history as history
from sites import stone


def inspect(keys):
    if not keys or len(keys) > 8:
        raise ValueError('Specify between 1 and 8 registered STONE targets')
    targets = {history.key(t): t for t, _ in history.targets() if t['site'] == 'stone'}
    if any(k not in targets for k in keys):
        raise ValueError('All targets must be registered STONE corpora')
    output = []
    for k in keys:
        t = targets[k]
        if t.get('stone_whole'):
            output.append(dict(target=k, scope='building_card'))
            continue
        try:
            lots, total = stone._load(t['stone_projects'], t.get('stone_direction', '1,4'))
            counts = Counter((str(x.get('housing') or '')[:60], str(x.get('type_name') or '')[:60]) for x in lots)
            output.append(dict(target=k, expected_housing=t.get('stone_housing'), total=total,
                               scopes=[dict(housing=h, type_name=n, count=c)
                                       for (h, n), c in counts.most_common(80)],
                               omitted_scopes=max(0, len(counts) - 80)))
        except Exception as exc:
            output.append(dict(target=k, error=history.failure_reason(str(exc))))
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('targets', help='Comma-separated registered project_id|sub_id values')
    args = parser.parse_args()
    print(json.dumps(inspect(args.targets.split(',')), ensure_ascii=True))
