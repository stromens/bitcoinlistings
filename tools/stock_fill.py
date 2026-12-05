#!/usr/bin/env python3
"""Fill stock for catalog rows whose crawl had no stock signal (BL-83). Zero AI, polite, robots + crawl-delay honoured.

Why: HTML/sitemap/Magento/etc. crawls read product LISTING pages, and most shops publish availability only on the
product page (schema.org Offer.availability). Those rows kept stock '' and the "In stock" filter (= confirmed in)
dropped them (e.g. agm.com.py Micrófono RGB Sigyn KGI-518: product page JSON-LD says InStock, row had '').

What it does, for every crawl/products/<id>.json row that has a price and stock '':
  read the shop's own product page and take the availability the shop publishes (JSON-LD Product/Offer, then
  product:availability meta / itemprop availability when the page has no Product JSON-LD). When the page lists
  several products, only the one matching the row URL counts. No signal stays ''. Nothing is guessed.
Cache data/stock-fill-cache.json {shop: {path: [stock, epoch, how]}}: re-applied on every run, so a re-crawl
that rewrites rows does not lose it. A cached answer is applied for APPLY_TTL (36 h) and re-read oldest first
(after RECHECK 10 h), so stock changes follow the shop; after the TTL it reverts to unknown, never to a guess.
'' answers (no signal) are retried after 7 days. A shop whose first pages give no signal is skipped for the pass.
Pages behind a Cloudflare/WAF challenge or 403/429/503 are not forced.
Usage: stock_fill.py [--budget S] [--per-shop N] [--shops id,id] [--apply-only] [--workers N]"""
from __future__ import annotations
import argparse, fcntl, json, os, re, sys, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stock import from_offers, norm_avail, IN, OUT, PRE
from refresh_products import load_robots, allowed, polite, MAX_CRAWL_DELAY

B = Path(__file__).resolve().parent.parent
OUT_DIR = B / 'crawl' / 'products'
CACHE = B / 'data' / 'stock-fill-cache.json'
APPLY_TTL = 36 * 3600
RECHECK = 10 * 3600
RETRY_NONE = 7 * 86400
NOSIGNAL_STOP = 12      # pages in a row with no signal -> shop skipped this pass
_lock = threading.Lock()


def _path_key(u: str) -> str:
    p = urlparse(u or '')
    return unquote((p.path or u or '').split('?')[0]).rstrip('/').lower()


def page_stock(html: str, url: str) -> tuple[str, str]:
    """-> (stock, how). Stock from the product page the shop published for `url`; '' when unclear."""
    if not html:
        return '', ''
    from crawl_platforms import parse_jsonld_products
    prods = parse_jsonld_products(html[:1500000])
    want = _path_key(url)
    sig = []   # (stock, matches_url)
    for it in prods:
        st = from_offers(it)
        if not st:
            continue
        u = it.get('url') or it.get('@id') or ''
        if isinstance(u, list):
            u = u[0] if u else ''
        if isinstance(u, dict):
            u = u.get('url') or u.get('@id') or ''
        offers = it.get('offers')
        ou = ''
        if isinstance(offers, dict):
            ou = offers.get('url') or ''
        elif isinstance(offers, list) and offers and isinstance(offers[0], dict):
            ou = offers[0].get('url') or ''
        keys = {_path_key(str(x)) for x in (u, ou) if x}
        sig.append((st, bool(want and want in keys)))
    if sig:
        match = [s for s, m in sig if m]
        pool = match or ([s for s, _ in sig] if len(prods) <= 1 or all(s == sig[0][0] for s, _ in sig) else [])
        if pool:
            if IN in pool: return IN, 'ld'
            if PRE in pool: return PRE, 'ld'
            if all(s == OUT for s in pool): return OUT, 'ld'
        return '', ''
    if prods:   # Product JSON-LD without an availability: do not read other markup of an unclear page
        return '', ''
    m = re.search(r'property=["\']product:availability["\'][^>]*content=["\']([^"\']+)', html, re.I) or \
        re.search(r'content=["\']([^"\']+)["\'][^>]*property=["\']product:availability["\']', html, re.I)
    if m:
        st = norm_avail(m.group(1))
        if st:
            return st, 'meta'
    ms = re.findall(r'<(?:link|meta)[^>]+itemprop=["\']availability["\'][^>]*(?:href|content)=["\']([^"\']+)["\']', html, re.I)
    if len(ms) == 1:
        st = norm_avail(ms[0])
        if st:
            return st, 'microdata'
    return '', ''


def is_challenge(html, status):
    try:
        from waf_browser import is_challenge as ic
        return bool(ic(html or '', status))
    except Exception:
        return status in (403, 429, 503)


def load_cache() -> dict:
    try:
        d = json.loads(CACHE.read_text())
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _merge_disk(cache):
    try:
        disk = json.loads(CACHE.read_text())
    except Exception:
        return
    for shop, ent in disk.items():
        if not isinstance(ent, dict):
            continue
        mine = cache.setdefault(shop, {})
        for k, v in ent.items():
            if k not in mine or (isinstance(v, list) and len(v) > 1 and isinstance(mine[k], list) and len(mine[k]) > 1 and float(v[1]) > float(mine[k][1])):
                mine[k] = v


def save(cache):
    with _lock:
        lf = open(str(CACHE) + '.lock', 'w')
        try:
            fcntl.flock(lf, fcntl.LOCK_EX)
            _merge_disk(cache)
            tmp = CACHE.with_suffix(f'.tmp{os.getpid()}')
            tmp.write_text(json.dumps(cache, ensure_ascii=False, separators=(',', ':')))
            tmp.replace(CACHE)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN); lf.close()


def wants(it) -> bool:
    return isinstance(it, list) and len(it) > 6 and it[1] and it[2] == 'p' and it[6] and (len(it) < 9 or not it[8])


def fetch_shop(sid, data, cache, per_shop, deadline, stats):
    from curl_cffi import requests as cr
    base = data.get('base') or ''
    if not base:
        return
    with _lock:
        c = cache.setdefault(sid, {})
    now = time.time()
    todo = []
    for it in data.get('items') or []:
        if not wants(it):
            continue
        v = c.get(it[1])
        if v and v[0] == '' and now - v[1] < RETRY_NONE:
            continue
        if v and v[0] and now - v[1] < RECHECK:
            continue
        todo.append((v[1] if v else 0, it[1]))
    todo.sort()   # never read first, then oldest
    todo = [p for _, p in todo]
    if per_shop:
        todo = todo[:per_shop]
    if not todo:
        return
    s = cr.Session(impersonate='chrome')
    try:
        rules = load_robots(s, base)
        if rules.get('delay', 0) > MAX_CRAWL_DELAY:
            stats['skipped_delay'] += 1
            return
        st8 = {'nosig': 0, 'fails': 0}
        nthreads = 3 if len(todo) > 60 and rules.get('delay', 0) <= 1 else 1
        itr = iter(todo); il = threading.Lock()

        def worker():
            ss = s if nthreads == 1 else cr.Session(impersonate='chrome')
            try:
                while True:
                    if time.time() > deadline or st8['fails'] >= 6 or st8['nosig'] >= NOSIGNAL_STOP:
                        return
                    with il:
                        try: path = next(itr)
                        except StopIteration: return
                    url = path if path.startswith('http') else urljoin(base, path)
                    if not allowed(rules, url):
                        c[path] = ['', time.time(), 'robots']; continue
                    r = polite(ss, url, rules, timeout=20)
                    stats['fetched'] += 1
                    code = getattr(r, 'status_code', 0)
                    html = (getattr(r, 'text', '') or '') if not isinstance(r, (str, Exception)) else ''
                    if code in (404, 410):
                        c[path] = ['', time.time(), 'gone']; continue
                    if code != 200 or is_challenge(html, code):
                        st8['fails'] += 1; stats['blocked'] += 1; continue
                    st8['fails'] = 0
                    st, how = page_stock(html, url)
                    c[path] = [st, time.time(), how or 'none']
                    if st:
                        st8['nosig'] = 0; stats['found'] += 1
                    else:
                        st8['nosig'] += 1; stats['nosignal'] += 1
            finally:
                if ss is not s:
                    try: ss.close()
                    except Exception: pass
        if nthreads == 1:
            worker()
        else:
            ths = [threading.Thread(target=worker, daemon=True) for _ in range(nthreads)]
            for t in ths: t.start()
            for t in ths: t.join()
        if st8['nosig'] >= NOSIGNAL_STOP:
            stats['shops_no_signal'] += 1
    finally:
        try: s.close()
        except Exception: pass


def apply(cache):
    """Set stock on rows that have none from a fresh cached answer. Never overwrites a stock the crawl read."""
    now = time.time()
    files = filled = 0
    per = {}
    for f in sorted(OUT_DIR.glob('*.json')):
        c = cache.get(f.stem)
        if not c:
            continue
        try:
            data = json.loads(f.read_text())
        except Exception:
            continue
        n = 0
        for it in data.get('items') or []:
            if not wants(it):
                continue
            v = c.get(it[1])
            if not v or not v[0] or now - v[1] > APPLY_TTL:
                continue
            while len(it) < 9:
                it.append('')
            it[8] = v[0]; n += 1
        if n:
            tmp = f.with_suffix('.json.stocktmp')
            tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
            tmp.replace(f)
            files += 1; filled += n; per[f.stem] = n
    return files, filled, per


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--budget', type=int, default=300)
    ap.add_argument('--per-shop', type=int, default=0)
    ap.add_argument('--shops', default='')
    ap.add_argument('--apply-only', action='store_true')
    ap.add_argument('--workers', type=int, default=16)
    a = ap.parse_args()
    cache = load_cache()
    stats = {k: 0 for k in ('fetched', 'found', 'nosignal', 'blocked', 'skipped_delay', 'shops_no_signal')}
    if not a.apply_only:
        want = set(x for x in a.shops.split(',') if x)
        jobs = []
        for f in OUT_DIR.glob('*.json'):
            if want and f.stem not in want:
                continue
            try:
                data = json.loads(f.read_text())
            except Exception:
                continue
            n = sum(1 for it in data.get('items') or [] if wants(it))
            if n:
                jobs.append((n, f.stem, data))
        jobs.sort(key=lambda j: j[0])   # small shops first: every shop gets read within a short budget
        deadline = time.time() + a.budget
        stop = threading.Event()
        def saver():
            while not stop.wait(120): save(cache)
        threading.Thread(target=saver, daemon=True).start()
        with ThreadPoolExecutor(a.workers) as ex:
            for fu in [ex.submit(fetch_shop, sid, d, cache, a.per_shop, deadline, stats) for _, sid, d in jobs]:
                try: fu.result()
                except Exception as e: print('shop error', type(e).__name__, e, file=sys.stderr)
        stop.set(); save(cache)
        stats['shops'] = len(jobs)
    files, filled, per = apply(cache)
    stats.update(files_changed=files, rows_filled=filled)
    print(json.dumps(stats))


if __name__ == '__main__':
    main()
