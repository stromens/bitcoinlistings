#!/usr/bin/env python3
"""Check product deep links. Per shop: test a sample (default 3) of its linked catalog items.
A 404/410/5xx/network error marks that link bad; if most of the sample fails, ALL of the shop's deep links are
dropped (cards fall back to the homepage). Writes data/link_status.json {id: {bad:[paths], dropAll, checked, ok}}.
Usage: link_check.py [--sample N]"""
import _paths  # noqa: E402
import json, os, sys, random, time
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor, as_completed
from curl_cffi import requests as cr
B = _paths.ROOT_S
OUT = f'{B}/data/link_status.json'
N = int(sys.argv[sys.argv.index('--sample') + 1]) if '--sample' in sys.argv else 3
def status(url):
    try:
        r = cr.get(url, timeout=20, allow_redirects=True, impersonate='chrome', max_redirects=6, headers={'Accept-Language': 'en-US,en;q=0.9'})
        return r.status_code
    except Exception as e:
        return 0
def check(lid):
    p = f'{B}/crawl/products/{lid}.json'
    d = json.load(open(p))
    base = d.get('base'); items = [it for it in d.get('items', []) if it[1]]
    if not base or not items: return lid, None
    rnd = random.Random(lid + time.strftime('%Y%W'))
    sample = rnd.sample(items, min(N, len(items)))
    res = []
    for t, path, *_ in sample:
        url = path if path.startswith('http') else urljoin(base, path)
        res.append((path, url, status(url)))
        time.sleep(0.3)
    bad = [pth for pth, u, s in res if s in (0, 404, 410) or s >= 500]
    blocked = [pth for pth, u, s in res if s in (401, 403, 429)]   # bot walls: not proof the page is gone
    return lid, {'checked': len(res), 'bad': bad, 'blocked': len(blocked), 'dropAll': len(bad) * 2 > len(res),
                 'samples': [[u, s] for _, u, s in res]}
if __name__ == '__main__':
    order = json.load(open(f'{B}/data/index_order.json'))
    ids = [i for i in order if os.path.exists(f'{B}/crawl/products/{i}.json')]
    out = {}
    with ThreadPoolExecutor(8) as ex:
        for f in as_completed([ex.submit(check, i) for i in ids]):
            lid, r = f.result()
            if r: out[lid] = r
    tmp = OUT + '.tmp'; json.dump(out, open(tmp, 'w'), indent=0); os.replace(tmp, OUT)
    nb = sum(len(r['bad']) for r in out.values()); nd = sum(1 for r in out.values() if r['dropAll'])
    nc = sum(r['checked'] for r in out.values())
    print(f'shops {len(out)} links checked {nc} bad {nb} shops with all links dropped {nd}')
