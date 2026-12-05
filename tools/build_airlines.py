#!/usr/bin/env python3
"""Build app/public/flights/airlines.json (IATA -> name) from the current Travelpayouts
airlines list (public, no token) + data/flights_airline_overrides.json. Codes absent from the
current list are dropped (the UI then shows the bare code, never a stale name)."""
import json, os, urllib.request
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
req = urllib.request.Request('https://api.travelpayouts.com/data/en/airlines.json', headers={'User-Agent': 'bitcoinlistings-build'})
rows = json.load(urllib.request.urlopen(req, timeout=60))
out = {}
for r in rows:
    c = (r.get('code') or '').strip().upper()
    n = (r.get('name') or '').strip()
    if len(c) == 2 and n:
        out[c] = n
ov = json.load(open(os.path.join(root, 'data/flights_airline_overrides.json')))
for c, n in ov.items():
    if not c.startswith('_'):
        out[c.upper()] = n
with open(os.path.join(root, 'app/public/flights/airlines.json'), 'w', encoding='utf-8') as f:
    json.dump(dict(sorted(out.items())), f, ensure_ascii=False, separators=(',', ':'))
print(len(out), 'airlines')
