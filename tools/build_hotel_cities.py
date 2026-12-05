#!/usr/bin/env python3
"""Build app/public/hotels/cities.json (destination autocomplete for /hotels) from GeoNames cities15000
(CC-BY 4.0, https://www.geonames.org). Static, no AI, no runtime third party.
File: {"r": [region names], "c": [[name, countryCode, regionIndex, lat, lng, population/1000, 'alt|alt|...'], ...]} sorted by population desc.
Usage: python3 tools/build_hotel_cities.py [dir-with-cities15000.txt-countryInfo.txt-admin1.txt]"""
import _paths  # noqa: E402
import json, sys, unicodedata, re, os
d = sys.argv[1] if len(sys.argv) > 1 else (_paths.RESULTS_S + '/hotels/data')
out = os.path.join(os.path.dirname(__file__), '..', 'app', 'public', 'hotels', 'cities.json')
MAP = {'ø': 'o', 'æ': 'ae', 'œ': 'oe', 'ß': 'ss', 'ł': 'l', 'đ': 'd', 'ı': 'i', 'ð': 'd', 'þ': 'th'}
def norm(s):
    t = unicodedata.normalize('NFKD', s.lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    t = ''.join(MAP.get(c, c) for c in t)
    return re.sub(r'[^a-z0-9 ]+', ' ', t).strip()
def latin(s):
    return all(ord(c) < 0x250 or c in " -'.’" for c in s)
adm = {}
for ln in open(os.path.join(d, 'admin1.txt'), encoding='utf-8'):
    p = ln.rstrip('\n').split('\t')
    if len(p) >= 3: adm[p[0]] = p[2] or p[1]
rows = []
for ln in open(os.path.join(d, 'cities15000.txt'), encoding='utf-8'):
    p = ln.rstrip('\n').split('\t')
    name, ascii_, alts, lat, lng, fcode, cc, a1, pop = p[1], p[2], p[3], float(p[4]), float(p[5]), p[7], p[8], p[10], int(p[14] or 0)
    region = adm.get(f'{cc}.{a1}', '')
    have = {norm(name), norm(ascii_)}
    al = []
    for a in alts.split(','):
        if not a or not latin(a) or len(a) > 24: continue
        n = norm(a)
        if not n or n in have: continue
        have.add(n); al.append(n)
        if len(al) >= 4: break
    if pop < 150000: al = []
    if region and norm(region) == norm(name): region = ''
    rows.append([name, cc, region, round(lat, 2), round(lng, 2), max(1, pop // 1000), '|'.join(al)])
rows.sort(key=lambda r: -r[5])
os.makedirs(os.path.dirname(out), exist_ok=True)
regs = {}
for r in rows:
    r[2] = regs.setdefault(r[2], len(regs))
json.dump({'r': list(regs), 'c': rows}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(len(rows), 'cities', os.path.getsize(out) // 1024, 'KB')
