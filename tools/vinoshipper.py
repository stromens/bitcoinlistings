#!/usr/bin/env python3
"""Vinoshipper widget catalogs (often on Webflow winery sites). No AI.

Many US wineries keep a marketing site (Webflow, etc.) and load the real
catalog with the public Vinoshipper injector:

    Vinoshipper.init(<producerId>, ...)
    <div class="vs-products">  <!-- filled by JS; empty in static HTML -->

There is no Shopify/Woo/sitemap feed on those sites, so the generic crawler
stores zero products. The shop's own prices, photos and inventory are on
Vinoshipper's public JSON feed:

    GET https://vinoshipper.com/api/v3/feeds/vs/<producerId>/products

LIVE rows from that feed are the wines shown in the shop widget. Some items
the shop still sells on its own pages (e.g. merch) are status=HIDDEN in the
list feed but remain priced on
    GET https://vinoshipper.com/api/v3/feeds/vs/<producerId>/products/<id>
when the shop page carries data-vs-product-id. Those are included only when
the shop itself links them.

Product URLs prefer the shop's own product pages (mapped via
data-vs-product-id). Unmapped LIVE products keep the Vinoshipper product URL
(a real buy page). Currency is taken only from the shop page or the API, never
defaulted. Stock is taken only from the feed's numeric inventory field.

Row format matches refresh_products:
[name, path, 'p', extra, img, cats, price, currency, stock].
Returns (items, currency, 'vinoshipper', truncated).
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlparse

from catalog import img_compact, ok_title
from crawl import clean
from caputil import hit_cap, take
from crawl_platforms import format_price, _ok_html, _ok_json

VINOSHIPPER_INIT_RE = re.compile(
    r'Vinoshipper\.init\(\s*[\'"]?(\d{2,8})',
    re.I,
)
VINOSHIPPER_MARK_RE = re.compile(
    r'vinoshipper\.com/injector|vinoshipper\.init|class="[^"]*vs-products',
    re.I,
)
PRIMARY_ID_RE = re.compile(r'data-vs-product-id=["\'](\d+)["\']', re.I)
# Collection-style paths worth fetching to discover product pages / the injector id.
LIST_PATHS = (
    '/', '/wines', '/wine', '/shop-wine', '/featured', '/shop', '/store',
    '/products', '/buy', '/wine-shop', '/our-wines', '/wine-club',
)
# Paths that look like a single product (or featured product) page.
PRODUCT_PATH_RE = re.compile(
    r'^/(?:featured|wines?|products?|shop|store|buy|collection)/[^/]+/?$',
    re.I,
)
# Permissive robots for the Vinoshipper host — shop robots.txt must not
# be applied to a different origin (a shop Disallow: /api/ would otherwise
# block the feed).
VS_RULES = {'delay': 0.15, 'disallows': []}
VS_FEED = 'https://vinoshipper.com/api/v3/feeds/vs/{pid}/products'
VS_ONE = 'https://vinoshipper.com/api/v3/feeds/vs/{pid}/products/{item}'
MAX_LIST_PAGES = 12
MAX_PRODUCT_PAGES = 80


def detect_vinoshipper_id(html: str) -> str:
    """Producer id from Vinoshipper.init(...), or ''."""
    if not html:
        return ''
    m = VINOSHIPPER_INIT_RE.search(html)
    return m.group(1) if m else ''


WINE_HINT_RE = re.compile(r'href=["\'][^"\']*/(wines?|shop-wine|wine-shop|our-wines|wine-club)(/|["\'?#])', re.I)


def is_vinoshipper_html(html: str) -> bool:
    return bool(html and (detect_vinoshipper_id(html) or VINOSHIPPER_MARK_RE.search(html)))


def _currency_from_shop(html: str, payload=None) -> str:
    """Currency only as stated by the shop or the feed. Never defaulted."""
    if isinstance(payload, dict):
        for obj in (payload, payload.get('producer') if isinstance(payload.get('producer'), dict) else None):
            if not isinstance(obj, dict):
                continue
            for k in ('currency', 'currencyCode', 'currency_code', 'priceCurrency'):
                c = obj.get(k)
                if isinstance(c, str) and re.fullmatch(r'[A-Za-z]{3}', c.strip()):
                    return c.strip().upper()
    text = html or ''
    m = re.search(
        r'__WEBFLOW_CURRENCY_SETTINGS\s*=\s*\{[^}]{0,400}"currencyCode"\s*:\s*"([A-Za-z]{3})"',
        text,
    )
    if m:
        return m.group(1).upper()
    m = re.search(r'window\.__WEBFLOW_CURRENCY_SETTINGS\s*=\s*\{[^}]{0,400}"currencyCode"\s*:\s*"([A-Za-z]{3})"', text)
    if m:
        return m.group(1).upper()
    # Cart / price lines that already name a code, e.g. "$ 0.00 USD"
    m = re.search(r'\$\s*[0-9][0-9,]*(?:\.[0-9]{2})?\s+(USD)\b', text, re.I)
    if m:
        return 'USD'
    m = re.search(r'\b(priceCurrency|currencyCode|currency_code)"?\s*:\s*"([A-Za-z]{3})"', text)
    if m:
        return m.group(2).upper()
    return ''


def _stock(p: dict) -> str:
    inv = p.get('inventory') if isinstance(p, dict) else None
    if inv is None or inv is False or inv is True:
        return ''
    try:
        n = int(float(str(inv).replace(',', '')))
    except (TypeError, ValueError):
        return ''
    return 'in' if n > 0 else 'out'


def _price(p: dict) -> str:
    raw = p.get('price') if isinstance(p, dict) else None
    if raw is None or raw == '':
        return ''
    try:
        n = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError, TypeError):
        return ''
    if n <= 0:
        return ''
    return format_price(n)


def _rel_or_abs(url: str, base: str) -> str:
    if not url:
        return ''
    pu, pb = urlparse(url), urlparse(base)
    if pu.scheme in ('http', 'https') and pu.netloc:
        shop_host = pb.netloc.lower().removeprefix('www.')
        item_host = pu.netloc.lower().removeprefix('www.')
        if item_host == shop_host:
            return pu.path + (('?' + pu.query) if pu.query else '')
        return url
    if url.startswith('/'):
        return url
    return urljoin(base, url)


def _fetch(s, url, rules, polite, allowed, accept_json=False, timeout=20):
    if rules is not VS_RULES and not allowed(rules, url):
        return None
    r = polite(s, url, rules, accept_json=accept_json, timeout=timeout)
    return r


def _collect_shop_pages(s, base, rules, polite, allowed, html_home=''):
    """Fetch a few listing pages; return (producer_id, html_for_currency, id->path, extra_ids)."""
    producer = detect_vinoshipper_id(html_home or '')
    currency_html = html_home or ''
    id_to_path = {}
    seen_html_paths = set()
    product_hrefs = []

    def consider(html, page_path):
        nonlocal producer, currency_html
        if not html:
            return
        if not producer:
            producer = detect_vinoshipper_id(html)
        if html and (not currency_html or len(html) > len(currency_html)):
            # keep a page that may carry currency settings; home usually does
            if '__WEBFLOW_CURRENCY_SETTINGS' in html or 'USD' in html or 'currencyCode' in html:
                currency_html = html
        primary = PRIMARY_ID_RE.search(html)
        if primary and PRODUCT_PATH_RE.search(page_path or ''):
            pid = primary.group(1)
            id_to_path.setdefault(pid, page_path if page_path.startswith('/') else '/' + page_path.lstrip('/'))
        for href in re.findall(r'href=["\']([^"\'#?]+)', html):
            path = urlparse(urljoin(base, href)).path
            if PRODUCT_PATH_RE.search(path) and path not in product_hrefs:
                product_hrefs.append(path)

    if html_home:
        consider(html_home, '/')
        seen_html_paths.add('/')

    for path in LIST_PATHS:
        if path in seen_html_paths:
            if path != '/':
                continue
            # home already considered
            if html_home:
                continue
        url = urljoin(base, path)
        r = _fetch(s, url, rules, polite, allowed, timeout=20)
        html = _ok_html(r)
        seen_html_paths.add(path)
        if not html:
            continue
        consider(html, path)
        if len(seen_html_paths) >= MAX_LIST_PAGES:
            break

    # Product pages: map data-vs-product-id → shop path (and surface hidden SKUs).
    for path in product_hrefs[:MAX_PRODUCT_PAGES]:
        if path in seen_html_paths:
            continue
        url = urljoin(base, path)
        r = _fetch(s, url, rules, polite, allowed, timeout=20)
        html = _ok_html(r)
        seen_html_paths.add(path)
        if html:
            consider(html, path)

    return producer, currency_html, id_to_path


def _row(p, base, id_to_path, currency):
    if not isinstance(p, dict):
        return None
    name = clean(p.get('displayName') or p.get('name') or '')[:110]
    if not name or not ok_title(name):
        return None
    price = _price(p)
    if not price or not currency:
        # Never store a bare amount. A later pass must not treat this as priced.
        return None
    pid = str(p.get('id') or '')
    path = id_to_path.get(pid) or ''
    if not path:
        vs_url = (p.get('url') or '').strip()
        path = _rel_or_abs(vs_url, base)
    if not path:
        return None
    img = img_compact(p.get('img') or '', base)
    cat = (p.get('productCategory') or '').strip()
    # Leave extra empty: appellation/region names would be indexed as
    # unlinked search terms (not product rows), which is noise.
    stock = _stock(p)
    return [name, path, 'p', '', img, cat, price, currency, stock]


def vinoshipper(s, base, rules, cap, polite, allowed, html_home=''):
    """Crawl a Vinoshipper-backed shop. Safe to run on light (JSON) passes."""
    if not html_home:
        home = urljoin(base, '/')
        if allowed(rules, home):
            r = polite(s, home, rules, timeout=20)
            html_home = _ok_html(r)
    if not html_home or not (is_vinoshipper_html(html_home) or WINE_HINT_RE.search(html_home)):
        # 2026-12-01: walking 12 list pages (+ up to 80 product pages) on EVERY shop without a
        # Shopify/Woo/BigCommerce catalog slowed the full pass badly (20 s timeouts, Crawl-delay)
        # and burned the light-pass request budget. Only walk them when the homepage mentions
        # Vinoshipper or links to wine pages (the injector is sometimes only on /wines).
        return [], '', '', False
    producer, currency_html, id_to_path = _collect_shop_pages(
        s, base, rules, polite, allowed, html_home=html_home,
    )
    if not producer:
        return [], '', '', False
    feed_url = VS_FEED.format(pid=producer)
    r = _fetch(s, feed_url, VS_RULES, polite, allowed, accept_json=True, timeout=25)
    if r == 'host-budget':
        return [], '', '', True
    data = _ok_json(r)
    if not isinstance(data, dict):
        return [], '', '', False
    products = data.get('products')
    if not isinstance(products, list):
        products = []
    currency = _currency_from_shop(currency_html or html_home, data)
    # Fetch shop-linked ids missing from the LIVE list (HIDDEN merch, etc.).
    have = {str(p.get('id')) for p in products if isinstance(p, dict)}
    extra_ids = [i for i in id_to_path if i not in have]
    truncated = False
    for item_id in extra_ids:
        one = VS_ONE.format(pid=producer, item=item_id)
        r2 = _fetch(s, one, VS_RULES, polite, allowed, accept_json=True, timeout=20)
        if r2 == 'host-budget':
            truncated = True
            break
        p = _ok_json(r2)
        if isinstance(p, dict) and p.get('id'):
            products.append(p)

    items = []
    for p in products:
        row = _row(p, base, id_to_path, currency)
        if not row:
            continue
        items.append(row)
        if hit_cap(len(items), cap):
            return take(items, cap), currency, 'vinoshipper', True
    return take(items, cap), currency, 'vinoshipper' if items else '', truncated
