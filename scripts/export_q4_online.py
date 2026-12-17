"""Export the Q4 sale snapshot to the public quarterly table formats.

Usage: python scripts/export_q4_online.py path/to/q4_2026_no_project_gaps.json
Only selected market fields are exported. Source comments and local paths stay private.
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from classifier_identity_resolutions import apply_resolutions
from q4_valtri_anchors import apply_valtri_anchors

ROOT = Path(__file__).resolve().parents[1]


def is_excluded_project(name, address):
    text = str(name).casefold()
    return ('смола' in text or 'smola' in text) and 'смольн' in str(address).casefold()


def export(source, destination):
    data = json.loads(source.read_text(encoding='utf-8-sig'))
    projects = {str(r[0]): r for r in data['buildings']}
    groups = defaultdict(list)
    for row in data['q4']:
        if is_excluded_project(row[4], row[8]):
            continue
        groups[(str(row[0]), str(row[1]))].append(row)
    project_counts = defaultdict(int)
    for pid, _ in groups:
        project_counts[pid] += 1
    buildings, lots = [], {}
    for (pid, subid), rows in sorted(groups.items()):
        first = rows[0]
        project = projects[pid]
        name = str(first[4])
        if project_counts[pid] > 1:
            name += ' (' + str(first[5] or subid) + ')'
        if name in lots:
            raise ValueError(f'Ambiguous building name: {name}')
        cards = []
        for r in rows:
            total = r[25] if isinstance(r[25], (int, float)) and r[25] > 0 else None
            area = r[18]
            price = total / area if total and isinstance(area, (int, float)) and area > 0 else None
            cards.append(dict(lot_id=r[2], canonical_project_id=pid, subid=subid,
                              snapshot_as_of=data['as_of'], block=r[6], floor=r[19], area=area,
                              price=price, total=total, scheme=r[21], finish=r[20],
                              status=r[17], source_date=r[35]))
        lots[name] = cards
        priced = [c for c in cards if c['price'] is not None]
        priced_area = sum(c['area'] for c in priced)
        buildings.append(dict(
            name=name, name_orig=first[4], tower_label=first[5], subid=subid,
            canonical_project_id=pid, project_name=first[4], developer=first[3],
            address=first[8], cls=first[7], lat=first[33], lng=first[34],
            gba=first[15], gla=first[16], status=({'Введен': 'Сдан', 'Введён': 'Сдан',
                'Не введен': 'Строится', 'Не введён': 'Строится'}.get(first[11], first[11])), year=first[10],
            zone=first[29], submarket=first[30], biz=first[31] or first[32],
            biz_formed=first[31], biz_forming=first[32], on_sale='да',
            lots=len(cards), volume=sum(c['area'] for c in cards if isinstance(c['area'], (int, float))),
            price=sum(c['total'] for c in priced) / priced_area if priced_area else None,
            priced_area=priced_area, snapshot_status=' / '.join(sorted({str(r[17]) for r in rows})),
            sale_scheme=project[11], snapshot_as_of=data['as_of']))
    destination.mkdir(parents=True, exist_ok=True)
    reviews = [dict(canonical_project_id=str(r[0]), project_name=r[2], sale_scheme=r[11])
               for r in data['buildings'] if not is_excluded_project(r[2], r[4])]
    apply_resolutions(buildings, lots, reviews)
    apply_valtri_anchors(lots)
    for name, value in [('buildings_202612.json', buildings), ('lots_202612.json', lots),
                        ('project_review_202612.json', reviews)]:
        (destination / name).write_text(json.dumps(value, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return len(buildings), sum(map(len, lots.values()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    print('Buildings, lots:', *export(args.source, ROOT / 'data'))
