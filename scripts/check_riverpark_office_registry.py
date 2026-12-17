"""Verify the River Park office registry against the published declarations.

Run `python scripts/check_riverpark_office_registry.py` from the repository root.
Requires requests and PyMuPDF. For offline verification pass `--pdf-dir DIR`
with files named 7.pdf, 12.pdf and 14.pdf. The default checks SHA-256, row
counts, uniqueness and the complete generated mapping without changing files.

For a new declaration, update its URL in SOURCES and download/review the PDF.
Run with `--propose` to print candidate hashes, counts and number ranges.
Inspect the changed rows against the declaration, update SOURCES and
OFFICE_NUMBERS, then run the default check again. A changed PDF layout can
make extraction fail and requires manual review of the extraction pattern.
"""
import argparse
import hashlib
import importlib.util
import json
import re
from collections import defaultdict
from pathlib import Path

REGISTRY = Path(__file__).resolve().parents[1] / 'lot_scraper/sites/riverpark_office_registry.py'
spec = importlib.util.spec_from_file_location('riverpark_registry', REGISTRY)
registry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(registry)

OFFICE_LABEL = r'Офисное\s+помещение'
ROW = re.compile(r'(\d+)\s+Нежилое\s+помещение\s+(\d+)\s+(\d+)\s+'
                 r'(\d+\.\d+)\s+' + OFFICE_LABEL + r'\s+(\d+\.\d+)', re.I)


def ranges(numbers):
    spans = []
    for n in sorted(numbers):
        if spans and n == spans[-1][-1] + 1:
            spans[-1].append(n)
        else:
            spans.append([n])
    return ','.join(str(s[0]) if len(s) == 1 else f'{s[0]}-{s[-1]}' for s in spans)


def extract_office_numbers(text):
    text = text.replace('\xad', '')
    rows = ROW.findall(text)
    labels = len(re.findall(OFFICE_LABEL, text, re.I))
    keys = [(int(section), int(floor), int(number)) for number, floor, section, _, _ in rows]
    if not keys or len(keys) != labels or len(set(keys)) != labels:
        raise ValueError(f'Office rows missing or duplicated: parsed={len(keys)}, labels={labels}, unique={len(set(keys))}')
    groups = defaultdict(list)
    for section, floor, number in keys:
        groups[(section, floor)].append(number)
    return {f'{s}:{f}': ranges(ns) for (s, f), ns in sorted(groups.items())}, len(keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf-dir', type=Path, help='Read local PDFs instead of downloading')
    parser.add_argument('--propose', action='store_true', help='Print candidates even if source hashes differ')
    args = parser.parse_args()
    import pymupdf
    if not args.pdf_dir:
        import requests
    candidates = {}
    errors = []
    for building, (url, expected_hash, expected_count) in registry.SOURCES.items():
        if args.pdf_dir:
            content = (args.pdf_dir / f'{building}.pdf').read_bytes()
        else:
            response = requests.get(url, timeout=60)
            response.raise_for_status()
            content = response.content
        digest = hashlib.sha256(content).hexdigest()
        with pymupdf.open(stream=content, filetype='pdf') as doc:
            text = '\n'.join(page.get_text() for page in doc)
        groups, count = extract_office_numbers(text)
        candidates[building] = dict(url=url, sha256=digest, count=count, groups=groups)
        if digest != expected_hash:
            errors.append(f'{building}: SHA-256 changed ({digest})')
        if count != expected_count:
            errors.append(f'{building}: expected {expected_count} rows, got {count}')
        if groups != registry.OFFICE_NUMBERS.get(building):
            errors.append(f'{building}: room ranges differ')
    if args.propose:
        print(json.dumps(candidates, ensure_ascii=False, indent=2))
        return
    if errors:
        raise SystemExit('\n'.join(errors))
    print('River Park declarations and registry match:', ', '.join(map(str, candidates)))


if __name__ == '__main__':
    main()
