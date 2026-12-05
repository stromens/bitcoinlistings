#!/usr/bin/env python3
"""Shopware (6, and 5 where it uses the same markup) product crawler. No AI.

Shopware storefronts expose no public product JSON without a sales-channel
access key, and the generic sitemap fallback cannot tell their product URLs
(e.g. /de/abf01070/australische-buschblueten/calophyllum) from category pages.
This crawler:

  1. detects Shopware from the homepage (sw-* response headers such as
     sw-language-id / sw-currency-id, or storefront markers in the HTML),
  2. reads the shop's own sitemap (/sitemap.xml redirects to the default
     sales-channel domain; it is a sitemapindex of .xml.gz parts), falling
     back to the first robots.txt Sitemap: line,
  3. fetches every same-host sitemap URL through refresh_products.polite()
     (robots.txt + Crawl-delay honoured, per-host request budget honoured),
     product-looking URLs (no trailing slash) first,
  4. keeps only pages with schema.org Product markup and reads the shop's own
     values: h1 product name, itemprop price / priceCurrency / availability /
     image, breadcrumb categories. JSON-LD Product is used when a theme has
     no microdata.

Never invents prices or stock: a page without a numeric price + currency gets
an empty price; availability is only what the page states (stock.norm_avail).
AggregateOffer (graduated prices): highPrice is the quantity-1 price in the
Shopware template, so that one is stored, never the bulk lowPrice.

Row format matches refresh_products: [name, path, 'p', extra, img, cats, price, currency, stock].
Returns (items, currency, 'shopware', truncated). truncated=True when the time
budget / request budget stopped the crawl or many fetches failed, so the caller
merges into the previous catalog instead of shrinking it.
"""
from __future__ import annotations
import gzip, html as H, os, re, threading, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse

from stock import norm_avail

BUDGET_SECS = int(os.environ.get('BLS_SHOPWARE_SECS', str(50 * 60)))
WORKERS = int(os.environ.get('BLS_SHOPWARE_WORKERS', '3'))  # polite() still spaces requests by Crawl-delay
MAX_URLS = 200_000
SRC = 'shopware'

_SW_HTML = (
    'frontend.home.page', "window.router = {", '/bundles/storefront/', 'data-plugin="offcanvas',
    '/themes/frontend/', 'shopware-storefront', 'sw-csrf', 'cms-element-product-listing',
)


def is_shopware(html: str, headers=None) -> bool:
    try:
        keys = {str(k).lower() for k in (headers or {}).keys()}
    except Exception:
        keys = set()
    if keys & {'sw-language-id', 'sw-currency-id', 'sw-version-id', 'sw-context-token', 'sw-invalidation-states'}:
        return True
    try:
        cookies = ' '.join(str(v) for k, v in (headers or {}).items() if str(k).lower() == 'set-cookie').lower()
    except Exception:
        cookies = ''
    low = (html or '').lower()
    # Shopware 5: /web/cache/ theme bundles, data-shopid, __csrf_token-<shopId> cookie
    if '__csrf_token-' in cookies or ('/web/cache/' in low and ('data-shopid=' in low or 'cookie-permission--' in low)):
        return True
    if 'shopware' not in low:
        return False
    return any(m in low for m in _SW_HTML)


def _body(r):
    if r is None or isinstance(r, (str, Exception)):
        return None
    if getattr(r, 'status_code', 0) != 200:
        return None
    return r


def _xml(r) -> bytes:
    c = r.content or b''
    if c[:2] == b'\x1f\x8b':
        try:
            c = gzip.decompress(c)
        except Exception:
            return b''
    return c


def _same_host(u: str, base: str) -> bool:
    a = urlparse(u).netloc.lower().removeprefix('www.')
    b = urlparse(base).netloc.lower().removeprefix('www.')
    return bool(a) and a == b


_ASSET = re.compile(r'\.(?:jpe?g|png|gif|webp|svg|pdf|zip|mp4|css|js|xml|gz)(?:$|\?)', re.I)


def sitemap_urls(s, base, rules, polite, log=None):
    """All page URLs from the shop's own Shopware sitemap. Returns (urls, sitemap_ok)."""
    cands = [urljoin(base, '/sitemap.xml')]
    r = polite(s, urljoin(base, '/robots.txt'), rules, timeout=15)
    if _body(r) is not None:
        for line in (r.text or '').splitlines()[:300]:
            if line.lower().startswith('sitemap:'):
                cands.append(line.split(':', 1)[1].strip())
                break  # first one = default language; others are translations of the same products
    cands.append(urljoin(base, '/sitemap_index.xml'))  # Shopware 5
    urls, seen_sm = [], set()
    for root in dict.fromkeys(cands):
        queue, got = [root], False
        while queue and len(seen_sm) < 60:
            sm = queue.pop(0)
            if sm in seen_sm:
                continue
            seen_sm.add(sm)
            r = _body(polite(s, sm, rules, timeout=40))
            if r is None:
                continue
            content = _xml(r)
            locs = [H.unescape(x.decode('utf-8', 'replace').strip()) for x in re.findall(rb'<loc>\s*([^<\s]+)\s*</loc>', content)]
            if b'<sitemapindex' in content[:2000]:
                queue.extend(locs)
                continue
            if b'<urlset' in content[:2000]:
                got = True
                urls.extend(locs)
        if got and urls:
            return urls, True
    return urls, bool(urls)


def _attr(tag: str, name: str) -> str:
    m = re.search(name + r'\s*=\s*"([^"]*)"', tag) or re.search(name + r"\s*=\s*'([^']*)'", tag)
    return H.unescape(m.group(1)).strip() if m else ''


def _itemprop(text: str, prop: str, attr: str = 'content') -> str:
    for m in re.finditer(r'<[^>]*\bitemprop\s*=\s*["\']' + prop + r'["\'][^>]*>', text):
        v = _attr(m.group(0), attr)
        if v:
            return v
    return ''


def _num(v: str) -> str:
    v = (v or '').strip().replace(',', '.') if (v or '').count(',') == 1 and '.' not in (v or '') else (v or '').strip()
    try:
        f = float(v)
    except Exception:
        return ''
    if not (f > 0) or f != f or f > 1e9:
        return ''
    return v


def _clean(t: str) -> str:
    return re.sub(r'\s+', ' ', H.unescape(re.sub(r'<[^>]+>', ' ', t or ''))).strip()


_PRODUCT_SCOPE = re.compile(r'itemtype\s*=\s*["\']https?://schema\.org/Product["\']', re.I)


def parse_product_page(page: str, url: str, base: str):
    """One product row from a Shopware product page, or None if it is not a product page."""
    if not page:
        return None
    path = urlparse(url).path or '/'
    mprod = _PRODUCT_SCOPE.search(page)
    if mprod:
        body = page[mprod.start():]
        name = ''
        for pat in (r'<h1[^>]*product-detail-name[^>]*>(.*?)</h1>', r'<h1[^>]*product--title[^>]*>(.*?)</h1>',
                    r'<h1[^>]*itemprop\s*=\s*["\']name["\'][^>]*>(.*?)</h1>'):
            m = re.search(pat, body, re.S | re.I)
            if m:
                name = _clean(m.group(1))
                if name:
                    break
        if not name:
            name = _itemprop(body, 'name')
        if not name:
            return None
        mo = re.search(r'<[^>]*\bitemprop\s*=\s*["\']offers["\'][^>]*>', body)
        # Offer block: up to the next Product scope (a related-product box) or 150k chars;
        # Shopware 6 puts availability ~40k chars after the price (delivery info, inline SVGs).
        nxt = _PRODUCT_SCOPE.search(body, 1)
        end = min(nxt.start() if nxt else len(body), (mo.start() if mo else 0) + 150000)
        offers = body[mo.start():end] if mo and mo.start() < end else ''
        price = ''
        if offers and re.search(r'schema\.org/AggregateOffer', offers[:400], re.I):
            price = _num(_itemprop(offers, 'highPrice')) or _num(_itemprop(offers, 'price'))
        elif offers:
            price = _num(_itemprop(offers, 'price'))
        cur = (_itemprop(offers, 'priceCurrency') or _itemprop(body, 'priceCurrency')).upper() if price else ''
        if not re.fullmatch(r'[A-Z]{3}', cur or ''):
            price, cur = '', ''
        av = _itemprop(offers, 'availability', 'href') or _itemprop(offers, 'availability', 'content') if offers else ''
        stock = norm_avail(av) if av else ''
        img = _itemprop(body, 'image', 'content') or _itemprop(body, 'image', 'src')
        if not img:
            m = re.search(r'<meta[^>]+property\s*=\s*["\']og:image["\'][^>]*>', page)
            img = _attr(m.group(0), 'content') if m else ''
    else:
        # Themes with JSON-LD only
        if 'application/ld+json' not in page:
            return None
        from refresh_products import parse_jsonld_products, ld_offers
        from stock import from_offers
        prods = parse_jsonld_products(page)
        if not prods:
            return None
        p = prods[0]
        name = p.get('name')
        if isinstance(name, dict):
            name = name.get('value') or name.get('@value')
        name = _clean(str(name or ''))
        if not name:
            return None
        price, cur = ld_offers(p)
        price = _num(price)
        cur = (cur or '').upper() if price else ''
        if not re.fullmatch(r'[A-Z]{3}', cur or ''):
            price, cur = '', ''
        stock = from_offers(p)
        img = p.get('image')
        if isinstance(img, list) and img:
            img = img[0]
        if isinstance(img, dict):
            img = img.get('url') or img.get('contentUrl') or ''
        img = str(img or '')
    cats = [_clean(x) for x in re.findall(r'class\s*=\s*["\'][^"\']*breadcrumb-{1,2}title[^"\']*["\'][^>]*>(.*?)</', page, re.S)]
    cats = [re.sub(r'[\s\u2014\u2013>/|»›-]+$', '', c).strip() for c in cats]
    cats = [c for c in cats if c][:4]
    if img:
        from catalog import img_compact
        img = img_compact(img, base)
    return [name[:110], path, 'p', ' '.join(cats)[:80], img or '',
            ((cats[0] if cats else '')[:60] + '|' + ','.join(cats[1:])[:160]) if cats else '',
            price, cur, stock]


def shopware(s, base, rules, cap, polite, allowed, log=None, budget_secs=None, workers=None):
    log = log or (lambda m: None)
    t0 = time.monotonic()
    deadline = t0 + (budget_secs if budget_secs is not None else BUDGET_SECS)
    urls, ok = sitemap_urls(s, base, rules, polite, log)
    if not urls:
        log(f'shopware {base}: no sitemap urls')
        return [], '', SRC, False
    clean_urls = []
    for u in urls:
        if '?' in u or '#' in u or _ASSET.search(u) or not _same_host(u, base) or not allowed(rules, u):
            continue
        clean_urls.append(u)
    clean_urls = list(dict.fromkeys(clean_urls))[:MAX_URLS]
    # Shopware 6 SEO URLs: categories end with '/', products do not. Products first
    # so a time budget stop hits category pages last (categories are still checked).
    clean_urls.sort(key=lambda u: (urlparse(u).path.endswith('/'),))
    local = threading.local()
    from curl_cffi import requests as cr
    sessions, slock = [], threading.Lock()

    def sess():
        if not hasattr(local, 's'):
            local.s = cr.Session()
            with slock:
                sessions.append(local.s)
        return local.s

    stats = Counter()
    stop = threading.Event()

    def fetch(u):
        if stop.is_set() or time.monotonic() > deadline:
            stats['skipped'] += 1
            return None
        for attempt in range(2):
            r = polite(sess(), u, rules, timeout=30)
            if r in ('host-budget', 'robots-delay'):
                stop.set(); stats['budget'] += 1
                return None
            if r == 'robots':
                stats['robots'] += 1
                return None
            if isinstance(r, Exception):
                time.sleep(2)
                continue
            code = getattr(r, 'status_code', 0)
            if code == 200:
                if not _same_host(str(getattr(r, 'url', u) or u), base):
                    stats['offsite'] += 1
                    return None
                stats['ok'] += 1
                return parse_product_page(r.text or '', str(getattr(r, 'url', u) or u), base)
            if code in (404, 410):
                stats['gone'] += 1
                return None
            if code in (429, 503) and attempt == 0:
                time.sleep(10)
                continue
            stats[f'http{code}'] += 1
            return None
        stats['error'] += 1
        return None

    items, seen = [], set()
    try:
        with ThreadPoolExecutor(max(1, workers or WORKERS)) as ex:
            for it in ex.map(fetch, clean_urls):
                if not it:
                    continue
                k = it[1].rstrip('/').lower()
                if k in seen:
                    continue
                seen.add(k)
                items.append(it)
                if cap and len(items) >= cap:
                    stop.set()
    finally:
        for x in sessions:
            try:
                x.close()
            except Exception:
                pass
    failed = stats['error'] + sum(v for k, v in stats.items() if k.startswith('http'))
    truncated = bool(stats['skipped'] or stats['budget'] or (cap and len(items) >= cap)
                     or failed > max(20, 0.05 * len(clean_urls)))
    curs = Counter(it[7] for it in items if it[7])
    currency = curs.most_common(1)[0][0] if curs else ''
    log(f'shopware {base}: urls={len(clean_urls)} products={len(items)} priced={sum(1 for i in items if i[6])} '
        f'secs={int(time.monotonic() - t0)} truncated={truncated} stats={dict(stats)}')
    return items, currency, SRC, truncated
