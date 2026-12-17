"""Verified VÁLTRI matches between Q4 rows and official office cards.

Only exact project, building, floor, area and total-price matches are amended.
Unmatched rows are left untouched when the source changes.
"""

ANCHORS = {
    ('209', '01', 8, 1209.3, 855960679): ('8', 'https://valtri.moscow/offices/2'),
    ('209', '01', 9, 1209.3, 863518804): ('9', 'https://valtri.moscow/offices/3'),
    ('209', '01', 16, 1245.9, 944161708): ('16', 'https://valtri.moscow/offices/82'),
    ('209', '01', 17, 9009.3, 7184916750): ('17', 'https://valtri.moscow/offices/6'),
}


def _identity(row):
    return (str(row.get('canonical_project_id')), str(row.get('subid')).zfill(2),
            row.get('floor'), row.get('area'), row.get('total'))


def apply_valtri_anchors(lots):
    """Apply verified anchors atomically, rejecting duplicate or conflicting IDs."""
    rows = [row for group in lots.values() for row in group]
    updates = []
    for key, (number, url) in ANCHORS.items():
        matches = [row for row in rows if _identity(row) == key]
        if len(matches) > 1:
            raise ValueError(f'VÁLTRI: duplicate Q4 anchor {key}')
        if not matches:
            continue
        row = matches[0]
        if row.get('lot_id') not in (None, '', number, int(number)):
            raise ValueError(f'VÁLTRI: conflicting lot ID for {key}')
        if row.get('source_url') not in (None, '', url):
            raise ValueError(f'VÁLTRI: conflicting source URL for {key}')
        if any(other is not row and _identity(other)[:2] == key[:2]
               and str(other.get('lot_id')) == number for other in rows):
            raise ValueError(f'VÁLTRI: lot ID {number} already used')
        updates.append((row, number, url))
    for row, number, url in updates:
        row.update(lot_id=number, source_url=url)
    return len(updates)
