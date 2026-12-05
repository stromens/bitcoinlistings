#!/usr/bin/env python3
"""Build app/public/flights/geo.json for the Flights autocomplete (no AI, static):
  c: multi-airport cities [[cityCode, name, country, [airports]]]  (city-level search: LON, STO, PAR, NYC ...)
  k: airport -> city code (for airports in a multi-airport city or whose city code differs)
  a: city code -> normalised alternate/local names, '|' joined (Travelpayouts translations + data/flights_city_aliases.json)
Sources: Travelpayouts public data (airports, cities, cities per language). Normalisation: diacritics stripped, lowercase
(same function as the browser, see normFlights in components/flights-search.tsx)."""
import difflib, json, os, re, unicodedata, urllib.request
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cache = '/tmp/bls_geo_cache'; os.makedirs(cache, exist_ok=True)
def get(url, name):
    p = os.path.join(cache, name)
    if not os.path.exists(p):
        req = urllib.request.Request(url, headers={'User-Agent': 'bitcoinlistings-build'})
        open(p, 'wb').write(urllib.request.urlopen(req, timeout=90).read())
    return json.load(open(p, encoding='utf-8'))
MAP = {'ø': 'o', 'æ': 'ae', 'œ': 'oe', 'ß': 'ss', 'ł': 'l', 'đ': 'd', 'ı': 'i', 'ð': 'd', 'þ': 'th'}
def norm(s):
    s = unicodedata.normalize('NFKD', s.lower())
    s = ''.join(MAP.get(ch, ch) for ch in s if not unicodedata.combining(ch))
    s = re.sub(r'[^\w ]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()
mine = json.load(open(os.path.join(root, 'app/public/flights/airports.json'), encoding='utf-8'))
ours = {m[0]: m for m in mine}
tp_air = get('https://api.travelpayouts.com/data/en/airports.json', 'airports.json')
a2c = {a['code']: a['city_code'] for a in tp_air if a.get('code') in ours and a.get('city_code')}
flightable = {a['code'] for a in tp_air if a.get('flightable')}
by_city = {}
for ap, c in a2c.items(): by_city.setdefault(c, []).append(ap)
cities_en = {c['code']: c for c in get('https://api.travelpayouts.com/data/en/cities.json', 'cities_en.json')}
LANGS = ['es', 'de', 'fr', 'it', 'pl', 'pt', 'tr', 'ru', 'uk', 'el', 'ar', 'zh-CN']
names = {}  # city code -> set of names
for lg in LANGS:
    for c in get(f'https://api.travelpayouts.com/data/{lg}/cities.json', f'cities_{lg}.json'):
        if c.get('name') and c.get('code') in by_city: names.setdefault(c['code'], set()).add(c['name'])
extra = json.load(open(os.path.join(root, 'data/flights_city_aliases.json'), encoding='utf-8'))
for c, lst in extra.items():
    if not c.startswith('_'): names.setdefault(c, set()).update(lst)
# airports that are their own city: use the Travelpayouts English city name (fixes OpenFlights typos such as Gothenborg)
fixed = 0
for row in mine:
    c = cities_en.get(row[0])
    if c and a2c.get(row[0]) == row[0] and c.get('name') and c['name'] != row[1] and (difflib.SequenceMatcher(None, norm(c['name']), norm(row[1])).ratio() >= 0.9 or norm(row[1]).startswith(norm(c['name']))) and not c['name'].endswith('.'):
        row[1] = c['name']; fixed += 1
with open(os.path.join(root, 'app/public/flights/airports.json'), 'w', encoding='utf-8') as f:
    json.dump(mine, f, ensure_ascii=False, separators=(',', ':'))
print(fixed, 'city names refreshed in airports.json')
A, K, C = {}, {}, []
for code, aps in by_city.items():
    en = cities_en.get(code, {}).get('name', '')
    base = {norm(en)} | {norm(ours[x][1]) for x in aps}
    al = sorted({norm(n) for n in names.get(code, ()) if norm(n)} - base - {''})
    keep = len([x for x in aps if x in flightable]) >= 2 or any(ours[x][4] for x in aps) or code in extra  # major airports / multi-airport cities only (size)
    if al and keep: A[code] = '|'.join(al)
    fl = [x for x in aps if x in flightable]  # scheduled-service airports only
    if len(fl) >= 2:
        C.append([code, en or ours[aps[0]][1], cities_en.get(code, {}).get('country_code') or ours[aps[0]][3], sorted(fl)])
        for x in aps: K[x] = code
    elif code != aps[0] and (code in A):
        K[aps[0]] = code
C.sort()
# compact city coordinates (lon, lat, 3 d.p.) for the Explore map, all cities of our airports
XY = {}
for row in mine:
    ccode = a2c.get(row[0]) or row[0]
    if ccode in XY: continue
    co = (cities_en.get(ccode) or {}).get('coordinates') or {}
    if isinstance(co, dict) and 'lon' in co and 'lat' in co:
        XY[ccode] = [round(float(co['lon']), 3), round(float(co['lat']), 3)]
out = {'c': C, 'k': K, 'a': A, 'xy': XY}
with open(os.path.join(root, 'app/public/flights/geo.json'), 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, separators=(',', ':'))
print(len(C), 'multi-airport cities', len(K), 'airport->city', len(A), 'alias sets')
