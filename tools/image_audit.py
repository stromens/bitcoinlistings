#!/usr/bin/env python3
"""Image coverage audit. Index: linked products without an image, per shop. Raw crawl: relative/protocol-less
image URLs that catalog dropped. Optional --probe K: load up to K image URLs per shop (browser UA, with Referer) to
count URLs that don't load. Writes JSON to argv[1]."""
import json, os, sys, random, urllib.request, concurrent.futures as cf, glob
B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = sys.argv[1]; K = int(sys.argv[sys.argv.index('--probe') + 1]) if '--probe' in sys.argv else 0
UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile Safari/604.1'
docs = json.load(open(f'{B}/app/data/search-index.json'))['docs']
shops = {}; tot = miss = 0
for d in docs:
    catp = d.get('catp', []); cati = d.get('cati', [])
    n = m = 0; urls = []
    for i, p in enumerate(catp):
        if not p: continue
        n += 1; s = cati[i] if i < len(cati) else ''
        if s: urls.append(d.get('imgp', '') + s)
        else: m += 1
    if n: shops[d['id']] = {'name': d['name'], 'linked': n, 'noimg': m, 'urls': urls, 'fav': bool(d.get('fav'))}
    tot += n; miss += m
rel = {}
for f in glob.glob(f'{B}/crawl/products/*.json'):
    try: items = json.load(open(f)).get('items', [])
    except Exception: continue
    c = sum(1 for it in items if len(it) > 4 and it[4] and not str(it[4]).startswith('http'))
    if c: rel[os.path.basename(f)[:-5]] = c
res = {'linked': tot, 'noimg': miss, 'shops_with_noimg': sum(1 for s in shops.values() if s['noimg']),
       'raw_relative_img_items': sum(rel.values()), 'raw_relative_by_shop': {shops.get(k, {}).get('name', k): v for k, v in sorted(rel.items(), key=lambda x: -x[1])}}
def thumb(u): return u + ('&' if '?' in u else '?') + 'width=200' if ('cdn.shopify.com' in u or '/cdn/shop/' in u) else u
if K:
    jobs = []
    for sid, s in shops.items():
        for u in random.Random(1).sample(s['urls'], min(K, len(s['urls']))): jobs.append((sid, u))
    def chk(j):
        try:
            r = urllib.request.urlopen(urllib.request.Request(thumb(j[1]), headers={'User-Agent': UA, 'Accept': 'image/*', 'Referer': 'https://bitcoinlistings-search-test.vercel.app/'}), timeout=20)
            r.read(2000); ok = r.status == 200 and (r.headers.get('content-type') or '').startswith('image/')
            return j, ok, f"{r.status} {r.headers.get('content-type')}"
        except Exception as e: return j, False, str(getattr(e, 'code', e))[:60]
    with cf.ThreadPoolExecutor(16) as ex: pr = list(ex.map(chk, jobs))
    bad = {}
    for (sid, u), ok, info in pr:
        if not ok: bad.setdefault(shops[sid]['name'], []).append([u, info])
    res.update({'probed': len(pr), 'probe_bad': sum(len(v) for v in bad.values()), 'probe_bad_by_shop': bad})
# no photo + shop icon on file = branded tile (BrandTile); no photo + no icon = generic B tile
res['with_photo'] = tot - miss
res['brand_tiles'] = sum(s['noimg'] for s in shops.values() if s['fav'])
res['noimg_no_icon'] = sum(s['noimg'] for s in shops.values() if not s['fav'])
if '--nonprod' in sys.argv:   # non-product pages (collections, listing/info, unpriced+unphotographed) catalog unlinks
    sys.path.insert(0, f'{B}/tools'); import catalog as C
    np = {}
    for d in docs:
        try: C.catalog(d['id'])
        except Exception: continue
        if getattr(C.catalog, 'last_dropped', 0): np[d['name']] = C.catalog.last_dropped
    res['nonproducts_unlinked'] = sum(np.values()); res['nonproducts_by_shop'] = dict(sorted(np.items(), key=lambda x: -x[1])[:30])
res['noimg_by_shop'] = {s['name']: [s['noimg'], s['linked']] for s in sorted(shops.values(), key=lambda s: -s['noimg']) if s['noimg']}
json.dump(res, open(out, 'w'), indent=1)
print({k: v for k, v in res.items() if not isinstance(v, dict)})
