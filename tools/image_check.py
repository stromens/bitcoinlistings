#!/usr/bin/env python3
"""Sample-check product thumbnail URLs in app/data/search-index.json (one random image per shop, N shops).
Each must answer 200 with an image/* content type. Prints a JSON summary on the last line. Read-only, polite (8 at a time)."""
import json, random, sys, urllib.request, concurrent.futures as cf, os
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 30
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36'
def thumb(u): return u + ('&' if '?' in u else '?') + 'width=200' if ('cdn.shopify.com' in u or '/cdn/shop/' in u) else u
docs = json.load(open(f'{B}/app/data/search-index.json'))['docs']
by = {}
for d in docs:
    for t, s in zip(d.get('cat', []), d.get('cati', [])):
        if s: by.setdefault(d['name'], []).append(d.get('imgp', '') + s)
random.seed()
pick = [(k, random.choice(v)) for k, v in random.sample(sorted(by.items()), min(N, len(by)))]
def chk(p):
    u = thumb(p[1])
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': UA, 'Accept': 'image/*'}), timeout=20)
        r.read(1000); ct = r.headers.get('content-type') or ''
        return r.status == 200 and ct.startswith('image/'), p[0], u, f'{r.status} {ct}'
    except Exception as e:
        return False, p[0], u, str(getattr(e, 'code', e))[:60]
with cf.ThreadPoolExecutor(8) as ex: res = list(ex.map(chk, pick))
for ok, n, u, info in res: print('OK ' if ok else 'BAD', info, n, u[:120])
print(json.dumps({'checked': len(res), 'ok': sum(r[0] for r in res), 'bad': [[r[1], r[2]] for r in res if not r[0]]}))
