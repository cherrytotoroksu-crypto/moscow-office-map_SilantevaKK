"""Office room numbers from River Park's published project declarations.

Each group is section:floor and contains BTI room numbers, inclusive ranges.
The source PDFs were checked for unique (number, floor, section) rows explicitly
labelled "Офисное помещение". SHA-256 identifies the reviewed document version.
"""
from functools import lru_cache

SOURCES = {
    7: ("https://river-park.ru/upload/iblock/95c/crject7k6d7r358m3789d0qdxnojll94/MFTS-_River-Park-Kolomenskiy_-_k7_.pdf", "e767712cda657fe3c0c847208777e158e8a9821078a5564f17b9be1cc5b7342d", 282),
    12: ("https://river-park.ru/upload/iblock/4da/gbrjgy32o29n9ob72wxc5i7h743iqqor/ODTS-u-reki-_River-Park-Kolomenskiy_-_K.12_.pdf", "01297e7036c27dc1e33c109cb09e5a482e07d3b23c1cdb3bfc7bd2953e520a87", 156),
    14: ("https://river-park.ru/upload/iblock/89d/qfpdt1u2xyasxyg2bs9rr0lz174y911d/ODTS-_River-Park-Kolomenskiy_-_K14_.pdf", "cb45fa91625975187423bb6efe0c2b4ecf786706b66c0bcb680e1b96ad05083d", 396),
}

OFFICE_NUMBERS = {
    7: {
        "1:2": "1-11",
        "1:3": "12-22",
        "1:4": "23-33",
        "1:5": "34-44",
        "1:6": "45-55",
        "1:7": "56-66",
        "1:8": "67-77",
        "1:9": "78-88",
        "1:10": "89-99",
        "1:11": "100-110",
        "1:12": "111-121",
        "2:2": "122-136",
        "2:3": "137-151",
        "2:4": "152-166",
        "2:5": "167-181",
        "2:6": "182-196",
        "2:7": "197-211",
        "2:8": "212-226",
        "2:9": "227-241",
        "2:10": "242-256",
        "2:11": "257-269",
        "2:12": "270-282",
    },
    12: {
        "1:2": "1-7",
        "1:3": "8-14",
        "1:4": "15-21",
        "1:5": "22-28",
        "1:6": "29-35",
        "1:7": "36-42",
        "1:8": "43-49",
        "1:9": "50-56",
        "1:10": "57-63",
        "1:11": "64-70",
        "1:12": "71-77",
        "1:13": "78-84",
        "2:2": "85-90",
        "2:3": "91-96",
        "2:4": "97-102",
        "2:5": "103-108",
        "2:6": "109-114",
        "2:7": "115-120",
        "2:8": "121-126",
        "2:9": "127-132",
        "2:10": "133-138",
        "2:11": "139-144",
        "2:12": "145-150",
        "2:13": "151-156",
    },
    14: {
        "1:2": "1-15",
        "1:3": "16-30",
        "1:4": "31-45",
        "1:5": "46-60",
        "1:6": "61-75",
        "1:7": "76-90",
        "1:8": "91-105",
        "1:9": "106-120",
        "1:10": "121-135",
        "1:11": "136-150",
        "1:12": "151-166",
        "1:13": "167-182",
        "2:2": "183-200",
        "2:3": "201-218",
        "2:4": "219-236",
        "2:5": "237-254",
        "2:6": "255-272",
        "2:7": "273-290",
        "2:8": "291-308",
        "2:9": "309-326",
        "2:10": "327-344",
        "2:11": "345-362",
        "2:12": "363-379",
        "2:13": "380-396",
    },
}


@lru_cache(maxsize=None)
def office_numbers(building, section, floor):
    spec = OFFICE_NUMBERS.get(building, {}).get(f'{section}:{floor}', '')
    numbers = set()
    for part in filter(None, spec.split(',')):
        bounds = [int(n) for n in part.split('-')]
        numbers.update(range(bounds[0], bounds[-1] + 1))
    return frozenset(numbers)


def is_office_lot(lot):
    """Match the API's BTI number, section and floor against the declaration."""
    try:
        building, section, floor, number = (int(lot[k]) for k in ('building', 'section', 'floor', 'num'))
    except (KeyError, TypeError, ValueError):
        return False
    code = lot.get('lotcode')
    if code and str(code) != f'{building}.{section}.{floor}.{number}':
        return False
    return number in office_numbers(building, section, floor)
