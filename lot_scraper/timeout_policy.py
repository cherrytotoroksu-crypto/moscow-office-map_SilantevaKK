"""Профили ожидания для медленных каталогов при сборе снимков."""
import os

SLOW_SOURCES = frozenset({
    'a101', 'ahead', 'avium', 'chalet', 'donstroy', 'enthusiast', 'eon', 'geolog',
    'hydra', 'krost', 'noon', 'peredelkino_park', 'pioneer', 'profitbase', 'qoob',
    'raila', 'riverpark', 'rodina_peredelkino', 'stone', 'tsetlin', 'twist', 'valtri',
    'coldy', 'euler', 'forma', 'lightcity', 'sminex_cards', 'sminex_luzhnetskiy',
    'sminex_tishinskiy', 'ssk', 'upside_yamskaya',
})


def process_timeout(source, requested):
    if source not in SLOW_SOURCES:
        return requested
    minimum = {'stone': 480, 'profitbase': 360, 'a101': 360, 'pioneer': 420,
               'geolog': 420, 'enthusiast': 420, 'euler': 420,
               'sminex_luzhnetskiy': 480, 'peredelkino_park': 900}.get(source, 300)
    return max(requested, minimum)


def request_timeout(requested):
    if os.environ.get('OFFICE_SNAPSHOT_SLOW') != '1':
        return requested
    connect, read = requested if isinstance(requested, tuple) else (12, requested)
    return (max(12, connect or 0), max(60, read or 0))


def browser_timeout_ms(requested):
    return max(requested, 120000) if os.environ.get('OFFICE_SNAPSHOT_SLOW') == '1' else requested
