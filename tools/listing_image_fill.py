#!/usr/bin/env python3
"""Bulk product-photo fill from a shop's own category listing pages (zero AI, polite, robots honoured).

Some Woo shops (TECH24: 40k listed products, Store API images[] empty, no og:image) publish each
product's photo only in the product gallery and in the category listing. Each listing page embeds one
<script type="application/json" class="sl-cell-data">{permalink, image:{src}}</script> per product, so one
request yields up to 60 photos instead of one. This reads the shop's product categories (public Store API
/wp-json/wc/store/v1/products/categories), walks their listing pages (and /page/N/), and records
path -> image in data/image-fill-cache.json with tag 'listing'. image_fill.py --apply-only (pipeline step)
then copies cached photos into crawl/products/<id>.json, so later refreshes keep them.

Progress (which listing pages were read) lives in data/listing-fill-state.json, so each run continues
where the last stopped. The shop's own "no photo" placeholder (placeholder*.jpg) is never stored.
Usage: listing_image_fill.py --shop <id> [--budget SECONDS] [--delay SECONDS] [--max-pages N]
"""
from __future__ import annotations
import argparse, json, os, re, sys, time
from pathlib import Path
from urllib.parse import urlparse, urljoin

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
B = Path(__file__).resolve().parent.parent
OUT = B / 'crawl' / 'products'
CACHE = B / 'data' / 'image-fill-cache.json'
STATE = B / 'data' / 'listing-fill-state.json'
UA = 'Mozilla/5.0 (compatible; bitcoinlistings-imagefill/1.0; +https://bitcoinlistings.org)'

CELL = re.compile(r'<script type="application/json" class="sl-cell-data">(.*?)</script>', re.S)
PLACEHOLDER = re.compile(r'placeholder|no[-_]?image', re.I)

def load_json(p, default):
    try: return json.loads(Path(p).read_text())
    except Exception: return default

def save_json(p, obj):
    p = Path(p); tmp = p.with_suffix(p.suffix + f'.tmp{os.getpid()}')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(',', ':')))
    tmp.replace(p)

def parse_cells(html):
    out = []
    for blk in CELL.findall(html):
        try: d = json.loads(blk)
        except Exception: continue
        link = d.get('permalink') or ''
        im = d.get('image') or {}
        src = (im.get('src') if isinstance(im, dict) else im) or ''
        if not link: continue
        if not src or PLACEHOLDER.search(src) or src.startswith('data:'): src = ''
        out.append((urlparse(link).path, src))
    return out

def result_total(html):
    m = re.search(r'woocommerce-result-count[^>]*>(.*?)</p>', html, re.S)
    if not m: return None
    t = re.sub(r'<[^>]+>', '', m.group(1)).replace('&ndash;', '-')
    nums = re.findall(r'\d[\d\.,]*', t)
    if ' od ' in t or ' of ' in t:
        return int(re.sub(r'[^\d]', '', nums[-1])) if nums else None
    return None

class Fetcher:
    def __init__(self, delay):
        import requests
        self.s = requests.Session(); self.s.headers['User-Agent'] = UA
        self.delay = delay; self.last = 0; self.n = 0; self.errors = 0
    def get(self, url):
        wait = self.delay - (time.time() - self.last)
        if wait > 0: time.sleep(wait)
        self.last = time.time(); self.n += 1
        try:
            r = self.s.get(url, timeout=45)
            return r.status_code, r.text
        except Exception:
            return 0, ''

def categories(fx, base):
    cats = []; page = 1
    while page < 30:
        st, body = fx.get(urljoin(base, f'/wp-json/wc/store/v1/products/categories?per_page=100&page={page}'))
        if st != 200: break
        try: arr = json.loads(body)
        except Exception: break
        if not arr: break
        cats += arr
        if len(arr) < 100: break
        page += 1
    return cats

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--shop', required=True)
    ap.add_argument('--budget', type=int, default=1200)
    ap.add_argument('--delay', type=float, default=1.5)
    ap.add_argument('--max-pages', type=int, default=0)
    ap.add_argument('--first', default='', help='comma list of category slug prefixes to walk first (e.g. periferija)')
    a = ap.parse_args()
    deadline = time.time() + a.budget
    sid = a.shop
    data = load_json(OUT / f'{sid}.json', {})
    base = data.get('base') or ''
    items = data.get('items') or []
    want = {}
    for it in items:
        if isinstance(it, list) and len(it) > 4 and it[1] and it[2] != 'c':
            want[urlparse(it[1]).path if it[1].startswith('http') else it[1]] = it[4] or ''
    missing = {p for p, im in want.items() if not im}
    fx = Fetcher(a.delay)
    state = load_json(STATE, {})
    st = state.setdefault(sid, {'cats': None, 'done_pages': [], 'cursor': {}})
    if not st.get('cats'):
        cats = categories(fx, base)
        st['cats'] = [{'id': c['id'], 'link': c.get('permalink'), 'count': c.get('count', 0), 'parent': c.get('parent', 0)} for c in cats if c.get('permalink')]
        save_json(STATE, state)
    cats = st['cats']
    done = set(st.get('done_pages') or [])
    cache = load_json(CACHE, {})
    c = cache.setdefault(sid, {})
    found = {}
    pages_read = 0; cells_seen = 0; listing_empty = 0
    finished = set(st.get('finished_cats') or [])
    # Top-level categories only: a WooCommerce parent archive lists the products of its subcategories too,
    # and every TECH24 catalog row's category text names a top-level category. orderby=date puts the newest
    # products first, which is the part of TECH24's 162k products that our catalog holds (the default
    # popularity order is mostly products we do not list).
    tops = [x for x in cats if not x.get('parent')]
    first = [x for x in a.first.split(',') if x]
    def pri(x):
        slug = x['link'].split('/kategorija-proizvoda/')[-1].strip('/').split('/')[0]
        return (first.index(slug) if slug in first else len(first), -x['count'], x['id'])
    order = sorted(tops or cats, key=pri)
    ORDER = '?orderby=date'
    def merge_cache():
        # merge with disk (other image_fill runs may have written meanwhile)
        disk = load_json(CACHE, {})
        dc = disk.setdefault(sid, {})
        added = 0
        for p, img in found.items():
            old = dc.get(p)
            if old and old[0]: continue
            dc[p] = [img, time.time(), 'product', 'listing']; added += 1
        import fcntl
        lf = open(str(CACHE) + '.lock', 'w')
        try:
            fcntl.flock(lf, fcntl.LOCK_EX)
            save_json(CACHE, disk)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN); lf.close()
        return added
    still = lambda: len([p for p in missing if not ((c.get(p) or [''])[0]) and p not in found])
    print(json.dumps({'missing_before': len(missing), 'cats': len(cats), 'done_pages': len(done)}), flush=True)
    stop = False
    for cat in order:
        if stop: break
        link = cat['link']
        if str(cat['id']) in finished: continue
        pg = int(st['cursor'].get(str(cat['id']), 1))
        maxpg = None
        zero_run = 0
        while True:
            if time.time() > deadline or (a.max_pages and pages_read >= a.max_pages): stop = True; break
            url = (link if pg == 1 else link.rstrip('/') + f'/page/{pg}/') + ORDER
            if url in done:
                pg += 1
                if maxpg is not None and pg > maxpg: break
                if pg > 1500: break
                continue
            code, html = fx.get(url)
            if code == 404: done.add(url); break
            if code != 200:
                fx.errors += 1
                if fx.errors >= 6: stop = True
                break
            fx.errors = 0
            pages_read += 1
            cells = parse_cells(html)
            cells_seen += len(cells)
            if maxpg is None:
                tot = result_total(html)
                if tot is not None: maxpg = max(1, -(-tot // max(1, len(cells) or 60)))
            in_cat = 0
            for p, img in cells:
                if p in want: in_cat += 1
                if img and p in want and not want[p] and not ((c.get(p) or [''])[0]):
                    found[p] = img
                elif not img:
                    listing_empty += 1
            # our catalog is the newest slice of the shop: once two date-ordered pages in a row hold none of
            # our products, the older pages will not either
            # 2026-12-04: never stop early on pages that hold none of our products (TECH24's date order is not
            # strictly newest-first for our catalog: periferija page 16 had 0 of ours, pages 30/60 were full).
            # A category ends only at its last page (maxpg from the result count) or a page with no cells.
            done.add(url)
            pg += 1
            st['cursor'][str(cat['id'])] = pg
            if pages_read % 10 == 0:
                merge_cache(); st['done_pages'] = sorted(done); st['finished_cats'] = sorted(finished); save_json(STATE, state)
                print(json.dumps({'pages_read': pages_read, 'found': len(found), 'still_missing': still(), 't': int(time.time())}), flush=True)
            if not cells:
                finished.add(str(cat['id'])); break
            if maxpg is not None and pg > maxpg:
                finished.add(str(cat['id'])); break
            if pg > 1500: break
    added = merge_cache()
    st['done_pages'] = sorted(done); st['finished_cats'] = sorted(finished); save_json(STATE, state)
    print(json.dumps({'pages_read': pages_read, 'requests': fx.n, 'cells_seen': cells_seen, 'found': len(found),
                      'cache_added': added, 'still_missing': still(), 'listing_cells_without_photo': listing_empty}), flush=True)

if __name__ == '__main__':
    main()
