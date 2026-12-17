"""Inspect one registered parser without changing snapshots or publishing lots."""
import argparse
import importlib
import json
import re
import time


def safe_error_summary(error):
    text = str(error or '')
    # Only expose adapter-authored messages, never request URLs or arbitrary exceptions.
    if not re.match(r'^(?:STONE|A101|Upside Tech|TWIST|Twist|FORMA|Forma|Sminex|SMINEX|ССК|SSK|AFI|Afi):', text, re.I):
        return None
    text = re.sub(r'https?://\S+', '[URL]', text, flags=re.I)
    text = re.sub(r'\b(token|key|password|authorization)\s*[:=]\s*\S+', r'\1=[redacted]', text, flags=re.I)
    return text[:200]

import snapshot_history as history


def diagnose(target_key):
    matches = [t for t, _ in history.targets() if history.key(t) == target_key]
    if len(matches) != 1:
        raise ValueError('Target must identify one registered corpus')
    target = matches[0]
    started = time.monotonic()
    result = importlib.import_module(target['site']).run(target)
    lots = [r for r in result.lots if str(r.get('status') or '').strip().casefold() == 'в продаже']
    issues = history.identity_issues([r.get('lot_id') for r in lots])
    missing = [dict(name=str(r.get('lot_name') or '')[:100], floor=r.get('floor'), area=r.get('area'))
               for r in lots if not str(r.get('lot_id') or '').strip()][:3]
    error = str(result.error or '')
    http = re.search(r'\bHTTP\s*([45]\d\d)\b', error, re.I)
    return dict(target=target_key, site=target['site'], count=len(lots), identity=issues,
                missing_examples=missing, failed=bool(error),
                reason=history.failure_reason(error) if error else None,
                http_status=int(http[1]) if http else None,
                error_summary=safe_error_summary(error),
                elapsed_seconds=round(time.monotonic() - started, 1))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('target', help='Registered project_id|sub_id, or up to 8 comma-separated targets')
    args = parser.parse_args()
    keys = args.target.split(',')
    if len(keys) > 8:
        parser.error('At most 8 targets per run')
    results = []
    for key in keys:
        try:
            results.append(diagnose(key))
        except Exception as exc:
            results.append(dict(target=key, failed=True, reason=history.failure_reason(str(exc)),
                                error_summary=safe_error_summary(exc)))
    print(json.dumps(results[0] if len(keys) == 1 else results, ensure_ascii=True))
