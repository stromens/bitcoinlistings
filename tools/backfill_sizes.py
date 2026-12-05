#!/usr/bin/env python3
"""Size-only recrawl for shops that sell clothing or shoes.

Fetches public Shopify /products.json or Woo Store API with an honest UA,
writes stated size option values into catalog field 9, and leaves every other
field alone. Does not take logs/.pipeline.lock. Zero AI. Respects robots.txt
and Crawl-delay (default 0.5s, skip shops whose delay is over 30s).

Usage: python3 tools/backfill_sizes.py [--shops-json PATH]
"""
from __future__ import annotations
import _paths  # noqa: E402
import json, os, re, sys, time
from pathlib import Path
from urllib.parse import urljoin, urlparse
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from size_options import shopify_sizes, woo_sizes, generic_sizes, attach_sizes
from crawl import HONEST_UA, clean

B = Path(_paths.ROOT_S)
OUT = Path(os.environ.get('BLS_PRODUCTS_OUT') or (B / 'crawl' / 'products'))
LOG_DIR = Path(os.environ.get('BLS_SIZE_LOG_DIR') or (_paths.RESULTS_S + '/facets'))
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG = LOG_DIR / 'size-backfill.log'
STATE = LOG_DIR / 'size-backfill-state.json'
DEFAULT_DELAY = 0.5
MAX_CRAWL_DELAY = 30
TIMEOUT = 40

session = requests.Session()
session.headers.update({
    'User-Agent': HONEST_UA,
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9',
})
_last_hit: dict[str, float] = {}


def log(msg: str):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S %Z')} {msg}"
    print(line, flush=True)
    with open(LOG, 'a') as f:
        f.write(line + '\n')


def load_state():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {'done': {}, 'started': None}


def save_state(st):
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False))
    tmp.replace(STATE)


def robots(base: str) -> dict:
    host = urlparse(base).netloc.lower()
    rules = {'disallows': [], 'delay': DEFAULT_DELAY, 'host': host}
    try:
        r = session.get(urljoin(base, '/robots.txt'), timeout=20,
                        headers={'Accept': 'text/plain, */*'})
        if r.status_code != 200:
            return rules
        text = r.text or ''
    except Exception:
        return rules
    ua = None
    applies = False
    bot = HONEST_UA.split('/')[0].lower()  # bitcoinlistingsbot
    for raw in text.splitlines():
        line = raw.split('#', 1)[0].strip()
        if not line:
            continue
        if line.lower().startswith('user-agent:'):
            ua = line.split(':', 1)[1].strip().lower()
            applies = ua == '*' or ua == bot or bot.startswith(ua.rstrip('*'))
            continue
        if not applies:
            continue
        low = line.lower()
        if low.startswith('disallow:'):
            pre = line.split(':', 1)[1].strip()
            if pre:
                rules['disallows'].append(pre)
        elif low.startswith('crawl-delay:'):
            try:
                rules['delay'] = max(DEFAULT_DELAY, float(line.split(':', 1)[1].strip()))
            except ValueError:
                pass
    return rules


def allowed(rules, url: str) -> bool:
    path = urlparse(url).path or '/'
    for d in rules['disallows']:
        if d and path.startswith(d):
            return False
    return True


def polite_get(url, rules, timeout=TIMEOUT):
    if not allowed(rules, url):
        return 'robots'
    if rules['delay'] > MAX_CRAWL_DELAY:
        return 'robots-delay'
    host = urlparse(url).netloc.lower()
    wait = rules['delay'] - (time.time() - _last_hit.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    _last_hit[host] = time.time()
    try:
        return session.get(url, timeout=timeout, allow_redirects=True)
    except Exception as e:
        return e


def path_key(p: str) -> str:
    if not p:
        return ''
    if p.startswith('http'):
        p = urlparse(p).path
    return p.rstrip('/').lower()


def fetch_shopify(base, rules):
    sizes = {}
    pages = 0
    for page in range(1, 101):  # public products.json caps at 25,000
        url = urljoin(base, f'/products.json?limit=250&page={page}')
        r = polite_get(url, rules)
        if r == 'robots' or r == 'robots-delay':
            return sizes, pages, r
        if isinstance(r, Exception) or getattr(r, 'status_code', 0) != 200:
            if page == 1:
                return sizes, pages, f'http {getattr(r, "status_code", type(r).__name__)}'
            break
        try:
            ps = r.json().get('products') or []
        except Exception:
            if page == 1:
                return sizes, pages, 'not-json'
            break
        pages += 1
        if pages % 10 == 0:
            log(f'  shopify page {page} sized={len(sizes)} {base}')
        if not ps:
            break
        for p in ps:
            handle = p.get('handle') or ''
            if not handle:
                continue
            sz = shopify_sizes(p)
            if sz:
                sizes[path_key('/products/' + handle)] = sz
        if len(ps) < 250:
            break
    return sizes, pages, 'ok'


def fetch_woo(base, rules):
    sizes = {}
    pages = 0
    for path in ['/wp-json/wc/store/v1/products?per_page=100',
                 '/wp-json/wc/store/products?per_page=100']:
        got = False
        for page in range(1, 401):
            url = urljoin(base, path + f'&page={page}')
            r = polite_get(url, rules, timeout=45)
            if r == 'robots' or r == 'robots-delay':
                if page == 1:
                    break
                return sizes, pages, r
            if isinstance(r, Exception) or getattr(r, 'status_code', 0) != 200:
                if page == 1:
                    break
                return sizes, pages, f'partial http {getattr(r, "status_code", type(r).__name__)}'
            try:
                j = r.json()
            except Exception:
                if page == 1:
                    break
                return sizes, pages, 'partial not-json'
            if not isinstance(j, list) or not j:
                break
            got = True
            pages += 1
            if pages % 10 == 0:
                log(f'  woo page {page} sized={len(sizes)} {base}')
            for p in j:
                if not isinstance(p, dict):
                    continue
                sz = woo_sizes(p) or generic_sizes(p)
                if not sz:
                    continue
                permalink = p.get('permalink') or ''
                sizes[path_key(permalink)] = sz
            if len(j) < 100:
                break
        if got:
            return sizes, pages, 'ok'
    return sizes, pages, 'no-woo'


def apply_sizes(catalog_path: Path, size_map: dict) -> tuple[int, int]:
    """Set field 9 on matching product rows. Returns (updated, catalog_products)."""
    try:
        data = json.loads(catalog_path.read_text())
    except Exception:
        return 0, 0
    items = data.get('items') or []
    updated = 0
    n_prod = 0
    for it in items:
        if not (isinstance(it, list) and len(it) > 2 and it[2] == 'p'):
            continue
        n_prod += 1
        key = path_key(it[1] if len(it) > 1 else '')
        sz = size_map.get(key)
        if not sz:
            # handle-only fallback: last path segment
            slug = key.rsplit('/', 1)[-1]
            if slug:
                for k, v in size_map.items():
                    if k.rsplit('/', 1)[-1] == slug:
                        sz = v
                        break
        if not sz:
            continue
        new = attach_sizes(it, sz)
        if new is not it and new != it:
            it[:] = new
            updated += 1
        elif len(it) > 9 and it[9] != sz:
            it[9] = sz
            updated += 1
        elif len(it) == 9:
            it.append(sz)
            updated += 1
    if updated:
        tmp = catalog_path.with_suffix('.json.tmp-sizes')
        tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
        tmp.replace(catalog_path)
    return updated, n_prod


def shop_base(rec) -> str:
    b = rec.get('base') or ''
    if b and not b.endswith('/'):
        b += '/'
    return b


def one_shop(rec, st):
    sid = rec['id']
    base = shop_base(rec)
    src = (rec.get('src') or '').lower()
    cat = OUT / f'{sid}.json'
    if not base:
        st['done'][sid] = {'status': 'no-base'}
        return
    if not cat.exists():
        st['done'][sid] = {'status': 'no-catalog'}
        return
    rules = robots(base)
    if rules['delay'] > MAX_CRAWL_DELAY:
        log(f'{sid} skip robots-delay {rules["delay"]} {base}')
        st['done'][sid] = {'status': 'robots-delay', 'delay': rules['delay']}
        return
    size_map, pages, status = {}, 0, 'skip'
    # Prefer the platform the catalog already used; try the other if the first fails.
    order = []
    if 'shopify' in src:
        order = ['shopify', 'woo']
    elif 'woo' in src:
        order = ['woo', 'shopify']
    else:
        order = ['shopify', 'woo']
    last = ''
    for kind in order:
        if kind == 'shopify':
            size_map, pages, last = fetch_shopify(base, rules)
        else:
            size_map, pages, last = fetch_woo(base, rules)
        if size_map or last == 'ok':
            status = last
            used = kind
            break
        if last in ('robots', 'robots-delay'):
            status = last
            used = kind
            break
        used = kind
    else:
        used = order[-1]
        status = last
    updated, n_prod = apply_sizes(cat, size_map) if size_map else (0, 0)
    if not size_map and not updated:
        # still count products for the report
        try:
            n_prod = sum(1 for it in json.loads(cat.read_text()).get('items') or []
                         if isinstance(it, list) and len(it) > 2 and it[2] == 'p')
        except Exception:
            n_prod = 0
    rec_out = {
        'status': status, 'via': used, 'pages': pages,
        'sized_payload': len(size_map), 'updated': updated, 'products': n_prod,
        'base': base,
    }
    st['done'][sid] = rec_out
    log(f"{sid} {status} via={used} pages={pages} sized={len(size_map)} updated={updated}/{n_prod} {base}")


def main():
    shops_path = Path((_paths.RESULTS_S + '/facets/fashion_shops.json'))
    args = sys.argv[1:]
    if '--shops-json' in args:
        i = args.index('--shops-json')
        shops_path = Path(args[i + 1])
    shops = json.loads(shops_path.read_text())
    # biggest first
    shops.sort(key=lambda r: -int(r.get('fashion_items') or 0))
    st = load_state()
    if not st.get('started'):
        st['started'] = time.strftime('%Y-%m-%d %H:%M:%S %z')
    log(f"start shops={len(shops)} already={len(st.get('done') or {})} ua={HONEST_UA}")
    for rec in shops:
        sid = rec['id']
        if sid in (st.get('done') or {}) and not os.environ.get('BLS_SIZE_REDO'):
            continue
        try:
            one_shop(rec, st)
        except Exception as e:
            st['done'][sid] = {'status': f'error {type(e).__name__}: {e}'[:240]}
            log(f"{sid} error {e}")
        save_state(st)
    done = st['done']
    ok = sum(1 for v in done.values() if v.get('updated'))
    sized = sum(int(v.get('updated') or 0) for v in done.values())
    log(f"finished shops={len(done)} shops_with_sizes={ok} products_updated={sized}")
    save_state(st)


if __name__ == '__main__':
    main()
