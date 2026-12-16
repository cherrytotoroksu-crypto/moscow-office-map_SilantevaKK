"""Conservative crosswalk from legacy map records to numeric project IDs.

Legacy IDs and project_no are not numeric registry IDs. Exact normalized names
corroborate legacy links. Ambiguous records remain unresolved.
"""
import json
from collections import defaultdict
from pathlib import Path
from unified_building_identity import normalize_label, normalize_address

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'


def load(name):
    return json.loads((DATA / (name + '.json')).read_text(encoding='utf-8'))


def build(layer, audited, q4):
    by_legacy = defaultdict(list)
    qnames = defaultdict(list)
    qprojects = defaultdict(set)
    for r in audited:
        for legacy in r.get('legacy_ids') or []:
            by_legacy[legacy].append(r)
    for r in q4:
        if r.get('identity_review'):
            continue
        for name in (r.get('name'), r.get('project_name')):
            if normalize_label(name):
                qnames[normalize_label(name)].append(r)
        qprojects[str(r.get('canonical_project_id'))].add(normalize_label(r.get('project_name')))
    result = []
    for i, r in enumerate(layer):
        names = {normalize_label(v) for v in [r.get('canonical_name'), r.get('raw_name'), *(r.get('aliases') or [])]} - {''}
        legacy = r.get('canonical_project_id')
        candidates = [u for u in by_legacy.get(legacy, [])
                      if normalize_label(u.get('name')) in names and u.get('canonical_project_id')]
        # A Q4 exact name may establish identity even where legacy references are absent.
        legacy_pids = {str(u['canonical_project_id']) for u in candidates}
        address = normalize_address(r.get('address'))
        candidates_q = [q for n in names for q in qnames.get(n, [])
                        if normalize_label(q.get('name')) in names
                        and (str(q['canonical_project_id']) in legacy_pids or
                             bool(address and address == normalize_address(q.get('address'))))]
        ids = {(str(q['canonical_project_id']), str(q['subid']).zfill(2)) for q in candidates_q}
        if not ids:
            for u in candidates:
                pid = str(u['canonical_project_id'])
                # Reject an audited numeric ID reused by a different Q4 project.
                if pid in qprojects and normalize_label(u.get('project_name') or u.get('name')) not in qprojects[pid]:
                    continue
                ids.add((pid, str(u.get('subid') or '').zfill(2)))
        status = 'matched' if len(ids) == 1 else 'unresolved'
        pid, subid = next(iter(ids)) if status == 'matched' else (None, None)
        if r.get('entity_grain') == 'project':
            subid = None
        result.append(dict(layer_index=i, layer_project_id=legacy,
                           layer_building_id=r.get('canonical_building_id'), layer_subid=r.get('subid'),
                           canonical_project_id=pid, subid=subid, status=status,
                           evidence=('q4_exact_name' if candidates_q else 'audited_legacy_and_name') if status == 'matched' else None))
    return result


if __name__ == '__main__':
    rows = build(load('all_projects_layer'), load('unified_classifier_audited_2026-08-27')['records'], load('buildings_202612'))
    (DATA / 'project_identity_crosswalk.json').write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Matched', sum(r['status'] == 'matched' for r in rows), 'of', len(rows))
