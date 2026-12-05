#!/usr/bin/env python3
"""Refresh product catalogs from each shop's own public data.

Sources, tried in order:
  1. Shopify  /products.json  (shop currency from /meta.json)
  2. WooCommerce Store API  /wp-json/wc/store/v1/products
  3. BigCommerce public Storefront GraphQL (token from the shop's own HTML)
     and /api/storefront/products, including on light --json-only passes
  4. Vinoshipper public feed (tools/vinoshipper.py) when the shop page calls
     Vinoshipper.init(<producerId>); also on light --json-only passes
  4b. be-BOP SvelteKit payload (tools/bebop.py) for listed be-BOP hosts;
     also on light --json-only passes. Hosts in data/crawl_despite_robots.json
     are fetched even when robots.txt would disallow them (the maintainer).
  5. Fallbacks in crawl_platforms.py: Shopify under language/shop prefixes and
     a discovered myshopify domain; Woo rest_route; public PrestaShop/Magento
     GraphQL, Wix, Squarespace, Ecwid and BigCommerce endpoints; homepage
     schema.org Product JSON-LD / microdata, OpenGraph product tags and HTML
     product cards; sitemap product URLs (including /p/, PrestaShop and
     product-sitemap paths) with JSON-LD/OG/microdata for prices.
     Shopware 6/5 storefronts (detected from sw-* headers / storefront HTML)
     go through shopware.py: the shop's sitemap + product-page microdata.

Respects robots.txt (User-agent: *) and Crawl-delay (default 0.35s).
Cap: 0 (default) means no per-shop catalog cap — follow the shop's API or
sitemap until it ends. A runaway guard of 500,000 items only stops a
broken paginator. Light passes stay --json-only and
--max-requests-per-host 12; a truncated fetch is merged into the last
catalog and never shrinks it. Never invents products or prices. Currency
is stored as the shop gave it.  Stock is only what the shop states. Optional item field 9 is a list of stated size option values (Shopify options/variants, Woo attributes); omitted when none. Older readers that use indexes 0–8 are unchanged.

Usage:
  refresh_products.py [--confirmed-first] [--only-missing] [--concurrency 5] [--cap 0] [ids...]
"""
from __future__ import annotations
import _paths  # noqa: E402
import argparse, json, os, re, sys, time, threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal, InvalidOperation
from stock import from_shopify as stock_from_shopify, from_woo as stock_from_woo
from urllib.parse import urljoin, urlparse
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crawl import get, clean, sitemap as crawl_sitemap
from catalog import img_compact, ok_title, drop_catalog_row, recover_generic_title
from size_options import shopify_sizes, woo_sizes, attach_sizes
from caputil import hit_cap, take, pages_for, RUNAWAY_MAX

B = Path(_paths.ROOT_S)
# BLS_PRODUCTS_OUT / BLS_REFRESH_LOG / BLS_REFRESH_REPORT: scratch test runs (default = live paths).
OUT = Path(os.environ.get('BLS_PRODUCTS_OUT') or (B / 'crawl' / 'products'))
OUT.mkdir(parents=True, exist_ok=True)
LOG = Path(os.environ.get('BLS_REFRESH_LOG') or '/tmp/bls/product_refresh.jsonl')
REPORT = Path(os.environ.get('BLS_REFRESH_REPORT') or (B / 'crawl' / 'product_refresh_report.json'))
# Per-shop wall-clock budget (seconds, 0 = off). One slow shop (crawl-delay sitemap/HTML crawls,
# slow Store APIs) must not eat a full pass: after the budget polite() returns 'host-budget' for that
# shop, and the fetch is treated as truncated, so it is MERGED into the stored catalog (nothing is
# dropped, no price or stock is invented). Set by --shop-budget.
SHOP_BUDGET = 0
_tl = threading.local()
CAP_DEFAULT = 0  # 0 = no per-shop cap
DEFAULT_DELAY = 0.35
# Honour Crawl-delay, but never sleep a day for one shop (b4it.org publishes 86400).
# Shops over this cap are skipped so the daily refresh cannot stall.
MAX_CRAWL_DELAY = 30
# Light passes set these so a shop whose Shopify/Woo JSON fails cannot fall
# through to sitemap/HTML (hundreds of product-page fetches). 0 = no cap.
JSON_ONLY = False
# Public /products.json stops after this many items (page*limit).
SHOPIFY_PRODUCTS_JSON_MAX = 25_000
MAX_REQUESTS_PER_HOST = 0
_host_requests = defaultdict(int)

# -------------------- robots --------------------
_robots_lock = threading.Lock()
_robots = {}  # host -> {delay, disallows: [prefix]}
# the maintainer: crawl public product pages of listed hosts even when robots.txt
# would block them (0-product shops). Honest UA + delay >= 2s. Never a WAF bypass.
_DESPITE_PATH = B / 'data' / 'crawl_despite_robots.json'
_DESPITE_HOSTS = None
DESPITE_MIN_DELAY = 2.0

def despite_robots_hosts():
    global _DESPITE_HOSTS
    if _DESPITE_HOSTS is None:
        hosts = set()
        try:
            data = json.loads(_DESPITE_PATH.read_text())
            for h in data.get('hosts') or []:
                h = (h or '').strip().lower()
                if h:
                    hosts.add(h)
                    hosts.add(h[4:] if h.startswith('www.') else 'www.' + h)
        except Exception:
            pass
        _DESPITE_HOSTS = hosts
    return _DESPITE_HOSTS

def despite_robots(base_or_host: str) -> bool:
    h = (base_or_host or '').strip().lower()
    if '://' in h:
        h = urlparse(h).netloc.lower()
    return h in despite_robots_hosts()

def origin(u: str) -> str:
    p = urlparse(u if '://' in (u or '') else 'https://' + (u or ''))
    if not p.netloc:
        return ''
    return f'{p.scheme}://{p.netloc}'

def path_of(u: str) -> str:
    return urlparse(u).path or '/'

def load_robots(s, base: str):
    host = urlparse(base).netloc.lower()
    with _robots_lock:
        if host in _robots:
            return _robots[host]
    rules = {'delay': DEFAULT_DELAY, 'disallows': []}
    r = get(s, urljoin(base, '/robots.txt'), timeout=10)
    if not isinstance(r, Exception) and getattr(r, 'status_code', 0) == 200:
        text = r.text or ''
        ua = None
        applies = False
        # honour the * group (and an explicit group if we later add a bot name)
        for raw in text.splitlines():
            line = raw.split('#', 1)[0].strip()
            if not line:
                continue
            if line.lower().startswith('user-agent:'):
                ua = line.split(':', 1)[1].strip()
                applies = ua == '*'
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
    if despite_robots(host):
        rules['disallows'] = []
        rules['delay'] = max(float(rules.get('delay') or DEFAULT_DELAY), DESPITE_MIN_DELAY)
        rules['despiteRobots'] = True
    with _robots_lock:
        _robots[host] = rules
    return rules

def allowed(rules, url: str) -> bool:
    path = path_of(url)
    for d in rules['disallows']:
        if not d:
            continue
        if path.startswith(d):
            return False
    return True

# -------------------- polite fetch --------------------
_last_hit = defaultdict(float)
_hit_lock = threading.Lock()

def polite(s, url, rules, accept_json=False, timeout=20, method='GET', data=None, headers=None):
    if not allowed(rules, url):
        return 'robots'
    _dl = getattr(_tl, 'deadline', 0)
    if _dl and time.time() > _dl:
        _tl.budget_hit = True
        return 'host-budget'
    host = urlparse(url).netloc.lower()
    if MAX_REQUESTS_PER_HOST:
        with _hit_lock:
            if _host_requests[host] >= MAX_REQUESTS_PER_HOST:
                return 'host-budget'
            _host_requests[host] += 1
    with _hit_lock:
        wait = rules['delay'] - (time.time() - _last_hit[host])
        if wait <= 0:
            _last_hit[host] = time.time()
            wait = 0
    if wait > 0:
        if rules['delay'] > MAX_CRAWL_DELAY:
            return 'robots-delay'
        time.sleep(wait)
        with _hit_lock:
            _last_hit[host] = time.time()
    if (method or 'GET').upper() == 'POST':
        from crawl import post as crawl_post
        return crawl_post(s, url, data=data, timeout=timeout, accept_json=accept_json, headers=headers)
    return get(s, url, timeout=timeout, accept_json=accept_json, headers=headers)

def rel(u, base):
    pu, pb = urlparse(u), urlparse(base)
    if pu.netloc.replace('www.', '') == pb.netloc.replace('www.', ''):
        return pu.path + (('?' + pu.query) if pu.query else '')
    return u

def pin_shopify_market(s, base, currency: str, country: str = '') -> None:
    """Set storefront cookies so product APIs return the shop's own currency.

    cart_currency alone is not enough; Shopify Markets also keys off the
    localization country cookie. Both must be set before any request to the shop.
    """
    if not hasattr(s, 'cookies'):
        return
    host = (urlparse(base).hostname or '').lower()
    if not host:
        return
    bare = host[4:] if host.startswith('www.') else host
    domains = [host, bare, '.' + bare]
    def _set(name, value):
        if not value:
            return
        for d in dict.fromkeys(domains):
            try:
                s.cookies.set(name, value, domain=d)
            except Exception:
                pass
        try:
            s.cookies.set(name, value)
        except Exception:
            pass
    _set('cart_currency', currency)
    _set('localization', country)

def shopify_shop_market(s, base, rules) -> tuple[str, str]:
    """Shop-native currency and country from public /meta.json (not visitor-localized)."""
    u = urljoin(base, '/meta.json')
    if not allowed(rules, u):
        return '', ''
    r = polite(s, u, rules, accept_json=True)
    if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
        return '', ''
    try:
        j = r.json() or {}
    except Exception:
        return '', ''
    cur = (j.get('currency') or '').upper()
    country = (j.get('country') or '').upper()
    if cur and len(cur) != 3:
        cur = ''
    if country and len(country) != 2:
        country = ''
    return cur, country

def txt(h):
    from bs4 import BeautifulSoup
    return clean(BeautifulSoup(h or '', 'html.parser').get_text())[:110]

# -------------------- prices --------------------
def dec(s):
    try:
        return Decimal(str(s).strip().replace(',', ''))
    except (InvalidOperation, AttributeError):
        return None

def min_variant_price(variants):
    """Return (price_string, differed) from Shopify variants. Uses the shop's own string for the lowest price."""
    best = None
    best_s = ''
    seen = set()
    for v in variants or []:
        s = v.get('price')
        if s is None or s == '':
            continue
        s = str(s).strip()
        n = dec(s)
        if n is None:
            continue
        seen.add(n)
        if best is None or n < best:
            best, best_s = n, s
    if best is None:
        return '', False
    return best_s, len(seen) > 1

def woo_price(p):
    """Woo Store API prices are minor units + currency_code. Convert using the shop's own minor-unit field."""
    prices = p.get('prices') or {}
    raw = prices.get('price')
    if raw in (None, ''):
        # some stores expose a decimal price on the product
        raw = p.get('price')
        if raw in (None, ''):
            return '', ''
        return str(raw).strip(), (prices.get('currency_code') or p.get('currency') or '').upper()
    try:
        minor = int(prices.get('currency_minor_unit', 2))
    except (TypeError, ValueError):
        minor = 2
    try:
        n = Decimal(str(raw).strip())
    except (InvalidOperation, AttributeError):
        return '', (prices.get('currency_code') or '').upper()
    if minor:
        n = n / (Decimal(10) ** minor)
    # keep a stable decimal string, no invented rounding beyond the shop's minor unit
    q = f'{n:.{minor}f}' if minor >= 0 else str(n)
    return q, (prices.get('currency_code') or '').upper()

def ld_offers(obj):
    """Pull (price, currency) from a JSON-LD Product / Offer object. Empty if absent."""
    if not isinstance(obj, dict):
        return '', ''
    offers = obj.get('offers')
    if isinstance(offers, list) and offers:
        # lowest real offer
        best = None
        best_s, cur = '', ''
        for o in offers:
            if not isinstance(o, dict):
                continue
            s, c = str(o.get('price') or o.get('lowPrice') or '').strip(), (o.get('priceCurrency') or '').upper()
            n = dec(s)
            if n is None:
                continue
            if best is None or n < best:
                best, best_s, cur = n, s, c
        return best_s, cur
    if isinstance(offers, dict):
        s = str(offers.get('price') or offers.get('lowPrice') or '').strip()
        c = (offers.get('priceCurrency') or obj.get('priceCurrency') or '').upper()
        return (s, c) if dec(s) is not None else ('', c)
    return '', ''

# -------------------- extractors --------------------
def shopify(s, base, rules, cap):
    items = []
    # Read market info on the caller's session, then fetch products on a
    # fresh session with localization cookies set FIRST. A prior robots/meta
    # hit lets Shopify Markets lock the session to the crawler's country
    # (this box is in Sweden and was rewriting many shops' prices into SEK).
    currency, country = shopify_shop_market(s, base, rules)
    from curl_cffi import requests as cr
    s2 = cr.Session()
    try:
        if currency or country:
            pin_shopify_market(s2, base, currency, country)
        max_pages = pages_for(cap, 250)
        truncated = False
        for page in range(1, max_pages + 1):
            url = urljoin(base, f'/products.json?limit=250&page={page}')
            if not allowed(rules, url):
                return items, currency, 'robots', False
            r = polite(s2, url, rules, accept_json=True)
            if r == 'host-budget':
                truncated = True
                break
            if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
                break
            try:
                ps = r.json().get('products') or []
            except Exception:
                break
            if not ps:
                break
            for p in ps:
                if not (p.get('handle') and p.get('title')):
                    continue
                extra = ' '.join(x for x in [clean(p.get('vendor') or ''), clean(p.get('product_type') or '')] if x)
                im = (p.get('images') or [{}])[0].get('src') or (p.get('image') or {}).get('src') or ''
                tg = p.get('tags') or []
                if isinstance(tg, str):
                    tg = [t.strip() for t in tg.split(',')]
                cats = clean(p.get('product_type') or '')[:60] + '|' + ','.join(clean(t)[:30] for t in tg[:12] if t)[:160]
                price, _diff = min_variant_price(p.get('variants') or [])
                items.append(attach_sizes([clean(p['title'])[:110], '/products/' + p['handle'], 'p', extra[:80], img_compact(im), cats, price, currency, stock_from_shopify(p)], shopify_sizes(p)))
                if hit_cap(len(items), cap):
                    break
            if hit_cap(len(items), cap):
                truncated = True
                return take(items, cap), currency, 'shopify' if items else '', True
            if len(ps) < 250:
                # A short page is the real end, unless we already sat on the
                # public /products.json ceiling (empty next page after 25,000).
                return take(items, cap), currency, 'shopify' if items else '', len(items) >= SHOPIFY_PRODUCTS_JSON_MAX
            if page == max_pages:
                truncated = True
        if len(items) >= SHOPIFY_PRODUCTS_JSON_MAX:
            truncated = True
        return take(items, cap), currency, 'shopify' if items else '', truncated
    finally:
        try:
            s2.close()
        except Exception:
            pass


# Very large Woo catalogs (TECH24: 161,000 products) cannot be crawled in one pass without holding
# logs/.pipeline.lock for hours. Above WOO_BIG_TOTAL (X-WP-Total) a full pass reads the newest WOO_HEAD_PAGES
# pages plus WOO_DEEP_PAGES older pages from a rotating cursor (data/woo_cursor.json) and merges them into the
# stored catalog (truncated fetch: nothing is dropped). Every Woo shop also has a per-pass time budget.
WOO_BIG_TOTAL = int(os.environ.get('BLS_WOO_BIG_TOTAL', '50000'))
WOO_HEAD_PAGES = int(os.environ.get('BLS_WOO_HEAD_PAGES', '5'))
WOO_DEEP_PAGES = int(os.environ.get('BLS_WOO_DEEP_PAGES', '20'))
WOO_SHOP_BUDGET = int(os.environ.get('BLS_WOO_SHOP_BUDGET', '1800'))
WOO_CURSOR = B / 'data' / 'woo_cursor.json'
_cursor_lock = threading.Lock()

def _woo_cursor(host, value=None):
    with _cursor_lock:
        try: d = json.loads(WOO_CURSOR.read_text())
        except Exception: d = {}
        if value is None:
            return int(d.get(host) or 0)
        d[host] = int(value)
        tmp = WOO_CURSOR.with_suffix('.tmp'); tmp.write_text(json.dumps(d, indent=1, sort_keys=True)); tmp.replace(WOO_CURSOR)
        return d[host]

def _woo_pages(base, total_pages, max_pages):
    """Page order for one pass: all pages normally; head + rotating deep window for huge catalogs."""
    if total_pages <= 0 or total_pages * 100 <= WOO_BIG_TOTAL or JSON_ONLY:
        return list(range(1, max_pages + 1)), None
    host = urlparse(base).netloc.lower()
    head = list(range(1, min(WOO_HEAD_PAGES, total_pages) + 1))
    start = _woo_cursor(host)
    if start <= WOO_HEAD_PAGES or start > total_pages: start = WOO_HEAD_PAGES + 1
    deep = list(range(start, min(total_pages, start + WOO_DEEP_PAGES - 1) + 1))
    nxt = deep[-1] + 1 if deep else WOO_HEAD_PAGES + 1
    if nxt > total_pages: nxt = WOO_HEAD_PAGES + 1
    return head + deep, (host, nxt)

def woo(s, base, rules, cap):
    items = []
    currency = ''
    t_start = time.time()
    # per_page=25 is a last resort for slow Store APIs: laptopwithlinux.com needs ~22 s for a
    # 100-row page, which timed out every pass (catalog went stale). Woo API calls get 45 s.
    for path in ['/wp-json/wc/store/v1/products?per_page=100', '/wp-json/wc/store/products?per_page=100',
                 '/wp-json/wc/store/v1/products?per_page=25']:
        got = False
        per = int(path.rsplit('=', 1)[1])
        max_pages = pages_for(cap, per)
        order, cur_next = list(range(1, max_pages + 1)), None
        idx = 0
        while idx < len(order):
            page = order[idx]; idx += 1
            if page > 1 and not JSON_ONLY and WOO_SHOP_BUDGET and time.time() - t_start > WOO_SHOP_BUDGET:
                print(f'  woo time budget {WOO_SHOP_BUDGET}s hit at page {page} {base}', flush=True)
                return take(items, cap), currency, 'woo' if items else '', True
            url = urljoin(base, path + f'&page={page}')
            if not allowed(rules, url):
                if page == 1:
                    break
                return items, currency, 'robots', False
            r = polite(s, url, rules, accept_json=True, timeout=45)
            if r == 'host-budget':
                return take(items, cap), currency, 'woo' if items else '', True
            def _woo_json(resp):
                if isinstance(resp, (str, Exception)) or getattr(resp, 'status_code', 0) != 200:
                    return None
                try:
                    data = resp.json()
                except Exception:
                    return None
                return data if isinstance(data, list) and data else None
            j = _woo_json(r)
            if j is None and page == 1:
                time.sleep(max(rules.get('delay', 0.35), 0.8))
                r = polite(s, url, rules, accept_json=True, timeout=45)
                j = _woo_json(r)
            if not j:
                # A failed later page (timeout, 5xx, HTML error page) is NOT the end of the catalog:
                # mark the fetch truncated so it is merged and flagged 'partial' (esimway.com: 1,608 of
                # 5,449 rows stored after page 17 timed out). An empty JSON list [] is the real end.
                _real_end = (not isinstance(r, (str, Exception)) and getattr(r, 'status_code', 0) in (200, 400)
                             and (getattr(r, 'text', '') or '').strip().startswith('['))
                if page > 1 and items and not _real_end:
                    print(f'  woo page {page} failed ({r if isinstance(r, str) else getattr(r, "status_code", type(r).__name__)}) {base}: truncated', flush=True)
                    return take(items, cap), currency, 'woo', True
                break
            got = True
            if page == 1:
                try: _tl.site_total = int((getattr(r, 'headers', {}) or {}).get('x-wp-total') or 0)
                except Exception: pass
            if page == 1 and cap <= 0 and not JSON_ONLY and per == 100:
                try: tp = int((getattr(r, 'headers', {}) or {}).get('x-wp-total') or 0)
                except Exception: tp = 0
                tp = (tp + 99) // 100
                order, cur_next = _woo_pages(base, tp, max_pages)
                if cur_next: print(f'  woo big catalog {tp} pages {base}: this pass pages {order[0]}-{WOO_HEAD_PAGES} + {order[WOO_HEAD_PAGES] if len(order) > WOO_HEAD_PAGES else "-"}-{order[-1]}', flush=True)
            for p in j:
                if not (isinstance(p, dict) and p.get('permalink') and p.get('name')):
                    continue
                im = (p.get('images') or [{}])[0]
                im = (im.get('thumbnail') or im.get('src') or '') if isinstance(im, dict) else ''
                cl = [txt(c.get('name')) for c in p.get('categories', [])[:6] if isinstance(c, dict)]
                tl = [txt(t.get('name')) for t in (p.get('tags') or [])[:8] if isinstance(t, dict)]
                price, cur = woo_price(p)
                if cur and not currency:
                    currency = cur
                desc = p.get('description') or p.get('short_description') or ''
                if not isinstance(desc, str):
                    desc = ''
                name = recover_generic_title(txt(p['name']), p.get('permalink') or '', desc)
                items.append(attach_sizes([name, rel(p['permalink'], base), 'p', ' '.join(cl)[:80], img_compact(im),
                              (cl[0] if cl else '')[:60] + '|' + ','.join(cl[1:] + tl)[:160], price, cur or currency, stock_from_woo(p)], woo_sizes(p)))
                if hit_cap(len(items), cap):
                    return take(items, cap), currency, 'woo', True
            if len(j) < per and not cur_next:
                break
            if page == max_pages:
                return take(items, cap), currency, 'woo' if items else '', True
        if cur_next:
            _woo_cursor(*cur_next)
            return take(items, cap), currency, 'woo' if items else '', True
        if got:
            break
    return take(items, cap), currency, 'woo' if items else '', False

PROD_PATH = re.compile(
    r'/(products?|produkt|produkte|produit|produits|producto|productos|prodotto|prodotti|item|shop|store|product-category)/[^/]+',
    re.I,
)

def parse_jsonld_products(html):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html or '', 'html.parser')
    found = []
    for sc in soup.find_all('script', type='application/ld+json'):
        try:
            j = json.loads(sc.string or '')
        except Exception:
            continue
        items = j if isinstance(j, list) else (j.get('@graph', [j]) if isinstance(j, dict) else [])
        if not isinstance(items, list):
            items = [items]
        stack = list(items)
        while stack:
            it = stack.pop()
            if isinstance(it, list):
                stack.extend(it); continue
            if not isinstance(it, dict):
                continue
            t = it.get('@type')
            types = t if isinstance(t, list) else [t]
            types = [str(x).lower() for x in types if x]
            if 'product' in types:
                found.append(it)
            for k in ('itemListElement', 'hasVariant', 'offers'):
                v = it.get(k)
                if isinstance(v, list):
                    stack.extend(v)
                elif isinstance(v, dict):
                    stack.append(v)
    return found

def jsonld_item(it, base):
    name = it.get('name')
    if isinstance(name, dict):
        name = name.get('value') or name.get('@value')
    name = clean(str(name or ''))[:110]
    url = it.get('url') or it.get('@id') or ''
    if isinstance(url, list):
        url = url[0] if url else ''
    img = it.get('image')
    if isinstance(img, list) and img:
        img = img[0]
    if isinstance(img, dict):
        img = img.get('url') or img.get('contentUrl') or ''
    price, cur = ld_offers(it)
    path = rel(url, base) if url else ''
    if not name or not path:
        return None
    return [name, path, 'p', '', img_compact(str(img or ''), base), '', price, cur]

def sitemap_fallback(s, base, rules, cap, existing=None, price_pages=None):
    """Use sitemap (and existing crawl) for product URLs; keep only confirmed products.

    Delegates to crawl_platforms.sitemap_products, which drops legal/info pages and
    untitled sitemap stubs unless the page itself has Product schema / og:type product
    with a name and a price.
    """
    from crawl_platforms import sitemap_products
    items, src = sitemap_products(s, base, rules, cap, polite, allowed, existing=existing, price_pages=price_pages)
    return items, src



# -------------------- shop list --------------------
def shop_list():
    """All test-site listings: the 414 snapshot (minus exclusions) plus extra confirmed shops."""
    snap = json.loads((B / 'data' / 'listings_snapshot.json').read_text())
    excl = set(json.loads((B / 'data' / 'excluded_ids.json').read_text()))
    unconf = json.loads((B / 'data' / 'excluded_unconfirmed_ids.json').read_text())
    excl |= set(unconf['ids'] if isinstance(unconf, dict) else unconf)
    shops = [b for b in snap['businesses'] if b['id'] not in excl]
    extra_p = B / 'data' / 'extra_confirmed_listings.json'
    if extra_p.exists():
        have = {b['id'] for b in shops}
        for b in json.loads(extra_p.read_text()).get('businesses') or []:
            if b['id'] not in have:
                shops.append(b); have.add(b['id'])
    vet = {}
    vp = B / 'app' / 'data' / 'vet-status.json'
    if vp.exists():
        vet = json.loads(vp.read_text())
    return shops, vet

# -------------------- merge (light / truncated fetches) --------------------
def _item_key(it):
    """Stable identity for merge_catalog.

    Pretty paths key on the path (query string ignored, so tracking params
    don't split a row). Query-only Woo permalinks like
    /?post_type=product&p=21003 must keep the query, otherwise every one
    collapses to '' and a later truncated merge drops them (eSimWay: 5,449
    unique products became 1,608 on the 2026-12-01 23:11 light pass).
    """
    if not isinstance(it, list) or len(it) < 2:
        return ''
    raw = (it[1] or '').strip()
    path, _, query = raw.partition('?')
    path = path.rstrip('/').lower()
    if path:
        return path
    return ('/?' + query.lower()) if query else ''


def merge_catalog(old_items, new_items, cap):
    """Update overlapping items from a truncated fetch; keep the rest of the old catalog.

    Used when a light pass or a request/product cap stopped the crawl early, so a
    short new list must not replace a longer catalog from the full pass.
    """
    fresh, order = {}, []
    for it in new_items or []:
        k = _item_key(it)
        if not k or k in fresh:
            continue
        fresh[k] = it
        order.append(k)
    out = [fresh[k] for k in order]
    seen = set(order)
    for it in old_items or []:
        k = _item_key(it)
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(it)
    return take(out, cap)


# -------------------- shop subdomain --------------------
SHOP_SUBDOMAIN = re.compile(r'^(shop|store|order|orders|buy|tienda|boutique|winkel|webshop|eshop|loja|negozio|sklep)\.', re.I)


def shop_subdomain(s, base, rules):
    """https://shop.<same domain> linked from the homepage, or ''. One homepage request."""
    host = urlparse(base).netloc.lower()
    root = host[4:] if host.startswith('www.') else host
    r = polite(s, base + '/', rules, timeout=20)
    if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
        return ''
    found = {}
    for m in re.finditer(r'href=["\'](https?://([a-z0-9.-]+))[/"\'?#]', r.text or '', re.I):
        h = m.group(2).lower()
        if h != host and h.endswith('.' + root) and SHOP_SUBDOMAIN.match(h):
            found[h] = found.get(h, 0) + 1
    if not found:
        return ''
    h = max(found, key=found.get)
    return f'https://{h}'


SHORTENERS = {'tinyurl.com', 'bit.ly', 'goo.gl', 't.co', 'rebrand.ly', 'cutt.ly', 'is.gd', 'ow.ly', 'shorturl.at', 'tiny.cc'}


# -------------------- one shop --------------------
def process(shop, cap, only_missing=False):
    t0 = time.time()
    _tl.deadline = (t0 + SHOP_BUDGET) if SHOP_BUDGET > 0 else 0
    _tl.budget_hit = False
    _tl.site_total = 0
    try:
        rec = _process(shop, cap, only_missing)
    finally:
        _tl.deadline = 0
    rec['secs'] = round(time.time() - t0, 1)
    if _tl.budget_hit:
        rec['shopBudgetHit'] = True
    if getattr(_tl, 'site_total', 0):
        rec['siteTotal'] = _tl.site_total      # the shop's own product count (Woo X-WP-Total)
    return rec


def _process(shop, cap, only_missing=False):
    from curl_cffi import requests as cr
    lid = shop['id']
    outp = OUT / f'{lid}.json'
    if only_missing and outp.exists():
        try:
            prev = json.loads(outp.read_text())
            if any(isinstance(it, list) and len(it) > 6 and it[6] for it in prev.get('items') or []):
                return {'id': lid, 'name': shop.get('name'), 'src': prev.get('src'), 'n': len(prev.get('items') or []),
                        'priced': sum(1 for it in prev.get('items') or [] if len(it) > 6 and it[6]),
                        'status': 'skipped-already-priced'}
        except Exception:
            pass
    website = (shop.get('website') or '').strip()
    base = origin(website)
    if not base:
        return {'id': lid, 'name': shop.get('name'), 'status': 'fail', 'error': 'no-website'}
    existing = None
    if outp.exists():
        try:
            existing = json.loads(outp.read_text())
            if existing.get('base'):
                # prefer previously discovered origin (homepage vs deep link)
                base = existing['base'].rstrip('/') or base
        except Exception:
            existing = None

    s = cr.Session()
    try:
        # Listing URL is a link shortener (tinyurl.com/FAFO-Rocks): follow it once and crawl the real
        # shop origin, otherwise product paths are stored against tinyurl.com and every link breaks.
        if urlparse(base).netloc.lower().removeprefix('www.') in SHORTENERS:
            try:
                _r = s.get(website, timeout=20, allow_redirects=True, impersonate='chrome')
                _fin = origin(str(_r.url))
            except Exception:
                _fin = ''
            if not _fin or urlparse(_fin).netloc.lower().removeprefix('www.') in SHORTENERS:
                return {'id': lid, 'name': shop.get('name'), 'base': base, 'status': 'fail', 'error': 'link shortener did not resolve'}
            base = _fin
        rules = load_robots(s, base + '/')
        if rules.get('delay', 0) > MAX_CRAWL_DELAY:
            return {'id': lid, 'name': shop.get('name'), 'base': base, 'status': 'skipped-robots-delay',
                    'src': 'robots', 'n': 0, 'priced': 0, 'error': f'crawl-delay {rules["delay"]}s'}
        def _unpack(result):
            if isinstance(result, (list, tuple)) and len(result) == 4:
                return result[0], result[1], result[2], bool(result[3])
            items_, currency_, src_ = result
            return items_, currency_, src_, hit_cap(len(items_ or []), cap)

        items, currency, src, truncated = [], '', '', False
        # Shop-specific adapters (custom platforms, e.g. Scan UK) run on full
        # passes only, except Firsthand's public products.json, which is cheap
        # enough for the hourly --json-only light pass.
        try:
            from shop_adapters import adapter_for, light_json_adapter_for
            _ad = light_json_adapter_for(base + '/') if JSON_ONLY else adapter_for(base + '/')
            if _ad is not None:
                items, currency, src, truncated = _ad(s, base + '/', rules, polite, allowed)
        except Exception as _e:
            print(f'  adapter failed {shop.get("name")}: {type(_e).__name__}: {_e}', flush=True)
            items, currency, src, truncated = [], '', '', False
        if not items:
            items, currency, src, truncated = _unpack(shopify(s, base + '/', rules, cap))
        if not items:
            items, currency, src, truncated = _unpack(woo(s, base + '/', rules, cap))
        # BigCommerce Storefront GraphQL is a public JSON API (token is on the
        # shop's own homepage). Run it on light --json-only passes too, so an
        # hourly pass can refresh prices without falling back to HTML/sitemap.
        # A host-budget / truncated fetch is merged into the last catalog below
        # and cannot shrink a full-pass crawl.
        if not items:
            from crawl_platforms import bigcommerce
            items, currency, src, truncated = _unpack(bigcommerce(s, base + '/', rules, cap, polite, allowed))
        # Vinoshipper is a public JSON feed (producer id is on the shop's
        # homepage / catalog page). Cheap enough for the hourly --json-only
        # pass, same as BigCommerce. Winery sites on Webflow otherwise store
        # an empty catalog: the widget is empty in static HTML and there is
        # no sitemap or Shopify/Woo API.
        if not items:
            from vinoshipper import vinoshipper as _vinoshipper
            items, currency, src, truncated = _unpack(_vinoshipper(
                s, base + '/', rules, cap, polite, allowed,
            ))
        # The public Shopify /products.json list stops at 25,000 items (page=100).
        # With cap=0 that looks like a natural end (empty page 101), so also
        # treat a full 25,000-row API payload as truncated.
        if items and src in ('shopify', 'shopify-alt') and len(items) >= SHOPIFY_PRODUCTS_JSON_MAX:
            truncated = True
        # When that happens, pull the rest of the handles from the product sitemaps
        # and keep the API rows (prices, photos, stock) for the ones we already have.
        if items and src in ('shopify', 'shopify-alt') and truncated and not JSON_ONLY:
            from crawl_platforms import shopify_sitemap_extend
            more, src2, trunc2 = shopify_sitemap_extend(s, base + '/', rules, cap, polite, allowed)
            if more:
                items = merge_catalog(more, items, cap)  # API rows (prices/stock) win on overlap
                truncated = truncated or trunc2
                if src2:
                    src = f'{src}+{src2}'
        if not items and not JSON_ONLY:
            from crawl_platforms import collect_fallbacks
            items, currency, src, truncated = _unpack(collect_fallbacks(
                s, base + '/', rules, cap, polite, allowed, rel,
                existing=existing, woo_price=woo_price, pin_shopify=pin_shopify_market,
                shop_id=lid,
            ))
        # The listed site is a brochure page and the shop lives on its own subdomain
        # (trailscoffee.com -> shop.trailscoffee.com, Square Online). Follow one such link
        # from the homepage and crawl the shop there with the same chain. The catalog then
        # stores the subdomain as its base, so later passes go straight to it.
        if not items and not JSON_ONLY:
            sub = shop_subdomain(s, base, rules)
            if sub:
                print(f'  {shop.get("name")}: no products on {base}; trying shop subdomain {sub}', flush=True)
                rules2 = load_robots(s, sub + '/')
                if rules2.get('delay', 0) <= MAX_CRAWL_DELAY:
                    it2, cur2, src2, tr2 = _unpack(shopify(s, sub + '/', rules2, cap))
                    if not it2:
                        it2, cur2, src2, tr2 = _unpack(woo(s, sub + '/', rules2, cap))
                    if not it2:
                        from crawl_platforms import collect_fallbacks
                        it2, cur2, src2, tr2 = _unpack(collect_fallbacks(
                            s, sub + '/', rules2, cap, polite, allowed, rel,
                            existing=None, woo_price=woo_price, pin_shopify=pin_shopify_market,
                            shop_id=lid,
                        ))
                    if it2:
                        items, currency, src, truncated, base, rules = it2, cur2, src2, tr2, sub, rules2
        host = urlparse(base).netloc.lower()
        if MAX_REQUESTS_PER_HOST and _host_requests[host] >= MAX_REQUESTS_PER_HOST:
            truncated = True
        if getattr(_tl, 'budget_hit', False):
            truncated = True
            print(f'  shop time budget {SHOP_BUDGET}s hit: {shop.get("name")} ({len(items)} rows this pass, merged into the stored catalog)', flush=True)
        # drop empty titles that we couldn't resolve
        items = [it for it in items if it[0] or it[1]]
        priced = sum(1 for it in items if it[6])
        if not items:
            rec = {'id': lid, 'name': shop.get('name'), 'base': base, 'status': 'empty', 'src': src or 'none', 'n': 0, 'priced': 0}
            if getattr(_tl, 'budget_hit', False):
                rec.update(status='fail', error=f'shop time budget {SHOP_BUDGET}s hit before any product was read')
            # do not wipe a previous catalog on an empty fetch
            return rec
        # Keep the previous catalog when this fetch is partial *or* shorter
        # than what we already store (a 25k API ceiling must not wipe a
        # sitemap-extended catalog). Never invent prices: empty new prices
        # lose to existing priced rows inside merge_catalog.
        old_items = (existing or {}).get('items') or []
        if src == 'sitemap-ld':
            # BL-80: the sitemap_ld adapter keeps its own per-URL state (data/sitemap_ld_state/) and returns the
            # whole refreshed catalog; older unpriced sitemap stubs / html rows must not linger next to it.
            old_items = []
            existing = None
        if src == 'scan-uk':
            # older generic HTML crawls stored Scan's menu/category links as rows; keep only real product pages
            old_items = [it for it in old_items if isinstance(it, list) and len(it) > 1 and (it[1] or '').startswith('/products/')]
        if existing and (truncated or (old_items and len(items) < len(old_items))):
            items = merge_catalog(old_items, items, cap)
            priced = sum(1 for it in items if len(it) > 6 and it[6])
            if not currency:
                currency = existing.get('currency') or ''
        # A sitemap/HTML fallback must not replace a Shopify/Woo/JSON catalog:
        # guessed card prices and shared photos can wipe live API rows (PPay).
        # Keep the API rows on overlap; only append HTML-only paths.
        _old_src = ((existing or {}).get('src') or '').split('+')[0]
        _new_src = (src or '').split('+')[0]
        _api_src = _old_src in {'woo', 'woo-alt', 'shopify', 'shopify-alt', 'bigcommerce', 'magento', 'squarespace', 'wix', 'ecwid', 'scan-uk', 'firsthand', 'shopware', 'vinoshipper', 'satsdns', 'shoptet', 'bebop', 'hidemy', 'encryptsim'}
        if existing and old_items and _api_src and _new_src in {'html', 'sitemap'}:
            items = merge_catalog(items, old_items, cap)  # API list wins on overlap
            src = existing.get('src') or src
            priced = sum(1 for it in items if isinstance(it, list) and len(it) > 6 and it[6])
            if not currency:
                currency = existing.get('currency') or ''
        # Never persist a bare number as a price. A later merge of an older
        # catalog must not resurrect amounts that have no currency.
        try:
            from crawl_platforms import drop_prices_without_currency
            drop_prices_without_currency(items)
        except Exception:
            for it in items:
                if isinstance(it, list) and len(it) > 6 and it[6] and (len(it) < 8 or not it[7]):
                    it[6] = ''
                    if len(it) > 7:
                        it[7] = ''
        priced = sum(1 for it in items if len(it) > 6 and it[6])
        if not currency:
            currency = next((it[7] for it in items if isinstance(it, list) and len(it) > 7 and it[7]), '') or currency
        # Drop blog/article/legal/collection junk so a truncated merge cannot
        # resurrect rows the crawler no longer emits.
        items = [it for it in items if not (isinstance(it, list) and len(it) >= 2 and drop_catalog_row(
            it[1], it[6] if len(it) > 6 else '', it[2] if len(it) > 2 else ''))]
        # Blog posts / nav links outside the shop's product URL pattern (HTML/sitemap crawls),
        # free sessions and newsletter sign-ups, unpriced donation pages (catalog.nonproduct_row_reasons).
        try:
            from catalog import drop_nonproduct_rows
            items, _np = drop_nonproduct_rows([it for it in items if isinstance(it, list) and len(it) >= 2], src or '')
            if _np:
                print(f'  {shop.get("name")}: dropped non-product rows {dict(_np)}', flush=True)
        except Exception as _e:
            print(f'  nonproduct filter failed {shop.get("name")}: {type(_e).__name__}: {_e}', flush=True)
        priced = sum(1 for it in items if isinstance(it, list) and len(it) > 6 and it[6])
        payload = {
            'base': base + '/',
            'src': src or 'unknown',
            'currency': currency,
            'fetchedAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'items': take(items, cap),
        }
        tmp = outp.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
        tmp.replace(outp)
        imaged = sum(1 for it in items if isinstance(it, list) and len(it) > 4 and it[4])
        return {'id': lid, 'name': shop.get('name'), 'base': base, 'status': 'ok', 'src': src, 'n': len(take(items, cap)), 'priced': priced,
                'imaged': imaged, 'truncated': bool(truncated), 'jsonOnly': JSON_ONLY, 'currency': currency}
    except Exception as e:
        return {'id': lid, 'name': shop.get('name'), 'base': base, 'status': 'fail', 'error': f'{type(e).__name__}: {e}'}
    finally:
        try:
            s.close()
        except Exception:
            pass

def main():
    # run_counted launches this file via runpy as __main__. Adapters do
    # `import refresh_products` and must see this process's flags (JSON_ONLY,
    # SHOP_BUDGET, MAX_REQUESTS_PER_HOST) and the same thread-local deadline.
    sys.modules['refresh_products'] = sys.modules[__name__]
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='*')
    ap.add_argument('--confirmed-first', action='store_true')
    ap.add_argument('--only-missing', action='store_true', help='Skip shops that already have priced items')
    ap.add_argument('--concurrency', type=int, default=5)
    ap.add_argument('--cap', type=int, default=CAP_DEFAULT, help='Max products per shop; 0 = no cap (follow the shop to the end)')
    ap.add_argument('--oldest-first', action='store_true',
                    help='Least recently refreshed catalogs (and shops without one) first; stable within --confirmed-first groups')
    ap.add_argument('--json-only', action='store_true',
                    help='Shopify + WooCommerce JSON only; do not run sitemap/HTML fallbacks')
    ap.add_argument('--shop-budget', type=int, default=0,
                    help='Per-shop wall-clock seconds (0 = off); past it the fetch is truncated and merged')
    ap.add_argument('--deadline', type=int, default=0,
                    help='Whole-run seconds (0 = off): stop starting new shops after this, finish running ones, still write the report')
    ap.add_argument('--max-requests-per-host', type=int, default=0,
                    help='Cap polite() requests per host (0 = no cap). Safety net for light passes.')
    args = ap.parse_args()
    global JSON_ONLY, MAX_REQUESTS_PER_HOST, SHOP_BUDGET
    JSON_ONLY = bool(args.json_only)
    SHOP_BUDGET = max(0, int(args.shop_budget or 0))
    run_t0 = time.time()
    MAX_REQUESTS_PER_HOST = max(0, int(args.max_requests_per_host or 0))
    shops, vet = shop_list()
    if args.ids:
        want = set(args.ids)
        shops = [s for s in shops if s['id'] in want]
    def is_conf(s):
        return s['id'] in vet and vet[s['id']].get('status') in ('PASS_LN', 'PASS_ONCHAIN')
    if args.oldest_first:
        def _age_key(s):
            for d in (OUT, OUT.parent / 'products-stale'):
                try:
                    return json.loads((d / f"{s['id']}.json").read_text()).get('fetchedAt') or ''
                except Exception:
                    continue
            return ''
        shops = sorted(shops, key=_age_key)
    if args.confirmed_first:
        shops = [s for s in shops if is_conf(s)] + [s for s in shops if not is_conf(s)]
    print(f'refresh {len(shops)} shops (confirmed {sum(1 for s in shops if is_conf(s))}), cap={args.cap}, concurrency={args.concurrency}', flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    results = []
    # append-only log
    with LOG.open('a') as logf:
        with ThreadPoolExecutor(max_workers=max(1, args.concurrency)) as ex:
            def _run(s_):
                if args.deadline and time.time() - run_t0 > args.deadline:
                    return {'id': s_['id'], 'name': s_.get('name'), 'status': 'skipped-deadline', 'n': 0, 'priced': 0}
                return process(s_, args.cap, args.only_missing)
            futs = {ex.submit(_run, s): s for s in shops}
            done = 0
            for fut in as_completed(futs):
                rec = fut.result()
                results.append(rec)
                done += 1
                if rec.get('status') == 'skipped-deadline':
                    continue          # not attempted: no outcome for shop_freshness
                logf.write(json.dumps(rec, ensure_ascii=False) + '\n')
                logf.flush()
                if done % 10 == 0 or rec.get('status') not in ('ok', 'skipped-already-priced') or (rec.get('secs') or 0) > 600:
                    print(f"  {done}/{len(shops)} {rec.get('status')} {rec.get('src','')} n={rec.get('n',0)} priced={rec.get('priced',0)} {rec.get('name','')[:40]}", flush=True)
    ok = [r for r in results if r.get('status') in ('ok', 'skipped-already-priced') and r.get('n', 0) > 0]
    empty = [r for r in results if r.get('status') == 'empty']
    fail = [r for r in results if r.get('status') == 'fail']
    report = {
        'finishedAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'shopsAttempted': len(results),
        'shopsWithProducts': len(ok),
        'totalProducts': sum(r.get('n') or 0 for r in ok),
        'totalPriced': sum(r.get('priced') or 0 for r in ok),
        'empty': [{'id': r['id'], 'name': r.get('name'), 'src': r.get('src')} for r in empty],
        'failures': [{'id': r['id'], 'name': r.get('name'), 'error': r.get('error')} for r in fail],
        'bySource': {},
        'skippedDeadline': [r['id'] for r in results if r.get('status') == 'skipped-deadline'],
        'slowest': [{'id': r['id'], 'name': r.get('name'), 'secs': r.get('secs'), 'src': r.get('src'), 'n': r.get('n'),
                     'budgetHit': bool(r.get('shopBudgetHit'))}
                    for r in sorted(results, key=lambda r: -(r.get('secs') or 0))[:15]],
    }
    from collections import Counter
    report['bySource'] = dict(Counter(r.get('src') or 'none' for r in ok))
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print('DONE shopsWithProducts', report['shopsWithProducts'], 'products', report['totalProducts'],
          'priced', report['totalPriced'], 'empty', len(empty), 'fail', len(fail), 'report', REPORT, flush=True)

if __name__ == '__main__':
    main()
