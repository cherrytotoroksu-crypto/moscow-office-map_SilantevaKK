"""Проверка публичного виджета ВАРСТ."""
from sites.profitbase import _token
import requests
import json

domain = 'pb15020.profitbase.ru'
token = _token(domain, 'https://wwgroup.ru')
for endpoint, params in [
    ('house', {'projectId': 54905}),
    ('house', {'projectId[0]': 54905}),
    ('property', {'houseId': 145922, 'limit': 2}),
    ('project', {'id': 54905}),
]:
    try:
        r = requests.get(f'https://{domain}/api/v4/json/{endpoint}',
                         params={**params, 'access_token': token}, timeout=25)
        d = r.json()
        data = d.get('data', {})
        print(endpoint, r.status_code, list(data) if isinstance(data, dict) else type(data).__name__, flush=True)
        if isinstance(data, dict):
            for k, v in data.items():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    print(k, [{a: x.get(a) for a in ('id', 'name', 'number', 'houseId', 'projectId', 'status')}
                              for x in v[:20]], flush=True)
    except requests.RequestException as exc:
        print(endpoint, type(exc).__name__, flush=True)
