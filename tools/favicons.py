#!/usr/bin/env python3
"""Each shop's favicon URL (only the URL is stored, never the image) -> data/favicons.json {id: {url, src}}.
Order: <link rel=icon sizes 32-128> , apple-touch-icon, other <link rel=icon>, /favicon.ico - each verified to return an image -
else Google's s2 favicon service URL (the browser falls back to the bolt if that fails too).
Usage: favicons.py [--refresh] [ids...]   Polite: 6 shops at a time, short timeouts. Reads crawl/digests (read-only)."""
import _paths  # noqa: E402
import json, os, re, sys
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
from curl_cffi import requests as cr
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crawl import get
B = _paths.ROOT_S
OUT = f'{B}/data/favicons.json'
MAGIC = (b'\x89PNG', b'\x00\x00\x01\x00', b'GIF8', b'\xff\xd8', b'RIFF', b'<svg', b'<?xml')

def is_image(s, url):
    r = get(s, url, timeout=12)
    if isinstance(r, Exception) or r.status_code != 200: return False
    ct = (r.headers.get('content-type') or '').lower(); b = r.content[:400]
    if len(r.content) < 60: return False
    if ct.startswith('image/'): return True
    return b.startswith(MAGIC) or (b'<svg' in b[:300] and 'html' not in ct)

def candidates(html, base):
    soup = BeautifulSoup(html, 'html.parser'); out = []
    for l in soup.find_all('link', href=True):
        rel = ' '.join(l.get('rel') or []).lower()
        if 'icon' not in rel or 'mask-icon' in rel: continue
        sizes = l.get('sizes') or ''
        m = re.match(r'(\d+)x(\d+)', sizes); px = int(m.group(1)) if m else 0
        href = urljoin(base, l['href'].strip())
        if href.startswith('data:'): continue
        if 32 <= px <= 128: rank = 0
        elif 'apple-touch-icon' in rel: rank = 1
        elif px > 128: rank = 2
        else: rank = 3
        out.append((rank, -px, href))
    return [h for _, _, h in sorted(out)]

def one(lid):
    p = f'{B}/crawl/digests/{lid}.json'
    if not os.path.exists(p): return lid, None
    c = json.load(open(p))
    fu = c.get('final_url') or c.get('url') or ''
    if not fu: return lid, None
    pu = urlparse(fu); base = f'{pu.scheme}://{pu.netloc}/'
    s = cr.Session()
    if c.get('status') == 'ok':
        r = get(s, base, timeout=15)
        if not isinstance(r, Exception) and r.status_code == 200:
            base2 = str(r.url)
            for h in candidates(r.text[:400000], base2)[:4]:
                if is_image(s, h): return lid, {'url': h, 'src': 'link'}
        if is_image(s, urljoin(base, '/favicon.ico')): return lid, {'url': urljoin(base, '/favicon.ico'), 'src': 'ico'}
    dom = pu.netloc.replace('www.', '')
    return lid, {'url': f'https://www.google.com/s2/favicons?domain={dom}&sz=64', 'src': 's2'}

if __name__ == '__main__':
    args = sys.argv[1:]; refresh = '--refresh' in args; ids = [a for a in args if not a.startswith('--')]
    cur = json.load(open(OUT)) if os.path.exists(OUT) else {}
    if not ids: ids = json.load(open(f'{B}/data/index_order.json'))
    todo = [i for i in ids if refresh or i not in cur]
    print('todo', len(todo), flush=True)
    with ThreadPoolExecutor(6) as ex:
        for n, f in enumerate(as_completed([ex.submit(one, i) for i in todo]), 1):
            lid, r = f.result()
            if r: cur[lid] = r
            if n % 50 == 0:
                tmp = OUT + '.tmp'; json.dump(cur, open(tmp, 'w'), indent=0); os.replace(tmp, OUT); print(n, flush=True)
    tmp = OUT + '.tmp'; json.dump(cur, open(tmp, 'w'), indent=0); os.replace(tmp, OUT)
    from collections import Counter
    print('done', len(cur), Counter(v['src'] for v in cur.values()))
