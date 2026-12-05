#!/usr/bin/env python3
"""Generic and platform-specific product catalog fallbacks.

Tried after Shopify /products.json and the Woo Store API. Never invents
products or prices. Currency is taken only from the shop's own page or API.
"""
from __future__ import annotations
import os
import time

import json
import html as html_lib
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse

from bs4 import BeautifulSoup

from stock import from_shopify as stock_from_shopify, from_woo as stock_from_woo, from_offers as stock_from_offers, from_payload as stock_from_payload, norm_avail
from catalog import img_compact, ok_title, junk_product_path, first_srcset_url, drop_catalog_row, collection_index_path, editorial_product_url, nonshop_offsite_url
from size_options import shopify_sizes, woo_sizes, attach_sizes, bigcommerce_sizes
from crawl import clean, sitemap as crawl_sitemap, is_asset_url, parse_sitemap_xml, ASSET_URL
from caputil import hit_cap, take, under_cap, pages_for, RUNAWAY_MAX

# -------------------- constants --------------------
# Unambiguous currency markers only. Bare "$" is not enough.
CUR_CODE = re.compile(r'\b(USD|EUR|GBP|MYR|AUD|CAD|NZD|CHF|SEK|NOK|DKK|JPY|CNY|HKD|SGD|ZAR|INR|BRL|MXN|PLN|CZK|HUF|RON|BGN|THB|VND|PHP|IDR|KRW|ILS|AED|SAR|TRY|NOK|ARS|CLP|COP|TWD|NOK)\b', re.I)
CUR_FROM_SYM = {
    'RM': 'MYR', '€': 'EUR', 'EUR': 'EUR', '£': 'GBP', 'GBP': 'GBP',
    'CHF': 'CHF', 'Fr.': 'CHF', 'FR.': 'CHF', 'SFr.': 'CHF', 'SFR.': 'CHF',
    'Kč': 'CZK', 'CZK': 'CZK', 'zł': 'PLN', 'PLN': 'PLN',
    'Ft': 'HUF', 'HUF': 'HUF', 'R$': 'BRL', 'A$': 'AUD', 'C$': 'CAD',
    'NZ$': 'NZD', 'HK$': 'HKD', 'S$': 'SGD', '₹': 'INR', '₩': 'KRW',
    '฿': 'THB', '₫': 'VND', '₱': 'PHP', '¥': 'JPY', 'Rp': 'IDR',
    'MYR': 'MYR', 'USD': 'USD', 'SEK': 'SEK', 'NOK': 'NOK', 'DKK': 'DKK',
    'ZAR': 'ZAR', 'AUD': 'AUD', 'CAD': 'CAD', 'NZD': 'NZD', 'SGD': 'SGD',
    'HKD': 'HKD', 'JPY': 'JPY', 'CNY': 'CNY', 'INR': 'INR', 'BRL': 'BRL',
    'MXN': 'MXN', 'RON': 'RON', 'THB': 'THB', 'VND': 'VND', 'PHP': 'PHP',
    'IDR': 'IDR', 'KRW': 'KRW', 'ILS': 'ILS', 'AED': 'AED', 'TRY': 'TRY',
    'PYG': 'PYG', 'MGA': 'MGA', 'GEL': 'GEL', '₾': 'GEL', 'ლარი': 'GEL', 'LARI': 'GEL', 'MAD': 'MAD', 'KES': 'KES',
    'UAH': 'UAH', 'NGN': 'NGN', 'PKR': 'PKR', 'BDT': 'BDT', 'LKR': 'LKR',
    'SAR': 'SAR', 'QAR': 'QAR', 'KWD': 'KWD', 'BHD': 'BHD', 'OMR': 'OMR',
    'PEN': 'PEN', 'UYU': 'UYU', 'BOB': 'BOB', 'CRC': 'CRC', 'GTQ': 'GTQ',
    'ISK': 'ISK', 'HRK': 'HRK', 'RSD': 'RSD', 'BGN': 'BGN', 'ARS': 'ARS',
}
# "R 199.00" (South Africa) is handled separately; bare "$" is not mapped.
KNOWN_CUR = set(CUR_FROM_SYM.values())
PRICE_RE = re.compile(
    r'(?P<cur>R\$|A\$|C\$|NZ\$|HK\$|(?<![A-Za-z])S\$|RM|MYR|USD|EUR|GBP|CHF|CZK|PLN|HUF|SEK|NOK|DKK|ZAR|GEL|₾|AUD|CAD|NZD|SGD|HKD|JPY|CNY|INR|BRL|MXN|RON|THB|VND|PHP|IDR|KRW|ILS|AED|TRY|Kč|zł|Ft|Rp|€|£|₹|₩|฿|₫|₱|¥|'
    r'(?<![A-Za-z0-9])R(?=\s*\d))'
    r'\s*(?P<amt>\d{1,3}(?:[.,\s]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)',
    re.I,
)
AMT_ONLY = re.compile(r'^\d{1,3}(?:[.,\s]\d{3})*(?:[.,]\d{1,2})?$|^\d+(?:[.,]\d{1,2})?$')

PROD_PATH = re.compile(
    r'/(products?|produkt|produkte|produit|produits|producto|productos|prodotto|prodotti|'
    r'item|items|goods|ware|waren|artikel|catalogo|catalogue|tienda|winkel|boutique|'
    r'shop|store|product-category|p|i|sku|dp|gp)/[^/]+',
    re.I,
)
PRESTA_PROD = re.compile(r'/\d{1,6}[-_][a-z0-9][-a-z0-9]{2,}(?:\.html?)?$', re.I)
MAGENTO_PROD = re.compile(r'/[a-z0-9][-a-z0-9]{2,}\.html?$', re.I)
WIX_PROD = re.compile(r'/product-page/[^/]+', re.I)
ORDERLA_PROD = re.compile(r'/p/[^/]+', re.I)
SKIP_PATH = re.compile(
    r'/(?:cart|checkout|account|login|signin|sign-up|register|wishlist|compare|search|'
    r'blogs?|news|articles?|posts?|tags?|author|privacy|terms|refund|shipping-policy|'
    r'contact|about|faqs?|help|support|pages?|policy|policies|legal|wp-admin|wp-json|'
    r'cart\.js|customer|feeds?|rss|sitemap|cdn-cgi|careers?|jobs?|hiring|newsroom|'
    r'press(?:-releases?)?|newsletter|guides?)'
    r'(?:/|$|\?|\.html?$)',
    re.I,
)
SKIP_TITLE = re.compile(
    r'^(home|shop|store|cart|checkout|login|sign in|contact|about|blog|news|menu|'
    r'search|next|previous|more|view all|see all|sale|new|new arrivals|'
    r'view all products|see all products|all products|shop all|shop now)$',
    re.I,
)
PLACEHOLDER_IMG = re.compile(r'placeholder|no[-_]?img|no[-_]?image|woocommerce-placeholder|\blogo\b|1x1\.|spacer|blank\.(gif|png|svg)', re.I)

SHOPIFY_PREFIXES = (
    '', '/shop', '/store', '/en', '/en-us', '/en-gb', '/en-au', '/en-ca',
    '/fr', '/de', '/es', '/it', '/nl', '/pt', '/cs', '/pl', '/sv',
    '/collections/all',
)
WOO_PATHS = (
    '/wp-json/wc/store/v1/products?per_page=100',
    '/wp-json/wc/store/products?per_page=100',
    '/?rest_route=/wc/store/v1/products&per_page=100',
    '/index.php?rest_route=/wc/store/v1/products&per_page=100',
    '/wp-json/wc/store/v1/products?per_page=100&page=1',
)


def dec(s):
    if s is None:
        return None
    t = str(s).strip().replace('\xa0', ' ').replace(' ', '')
    # European 1.234,56 vs US/UK 1,234.56. Thousand-comma forms such as
    # 2,299 / 11,490 must be handled before the "single comma is a decimal"
    # rule, otherwise €2,299 becomes 2.30 (Prusa and any shop that prints
    # USD/UK-style thousands without a decimal part).
    if t.count(',') == 1 and t.count('.') >= 1 and t.rfind(',') > t.rfind('.'):
        t = t.replace('.', '').replace(',', '.')
    elif t.count(',') == 0 and re.fullmatch(r'\d{1,3}(?:\.\d{3})+', t):
        # 39.900 / 1.234.567 — thousand dots, no decimal part
        t = t.replace('.', '')
    elif t.count('.') == 0 and re.fullmatch(r'\d{1,3}(?:,\d{3})+', t):
        # 2,299 / 11,490 / 1,234,567 — thousand commas, no decimal part
        t = t.replace(',', '')
    elif t.count(',') == 1 and t.count('.') == 0:
        # 12,99 / 1,5 — decimal comma (1 or 2 digits after the comma)
        t = t.replace(',', '.')
    else:
        t = t.replace(',', '')
    try:
        return Decimal(t)
    except (InvalidOperation, AttributeError):
        return None


def currency_of(token: str) -> str:
    if not token:
        return ''
    tok = token.strip()
    cur = CUR_FROM_SYM.get(tok) or CUR_FROM_SYM.get(tok.upper()) or ''
    if not cur and len(tok) == 3 and tok.isalpha() and tok.upper() in KNOWN_CUR:
        cur = tok.upper()
    return cur


def format_price(n: Decimal) -> str:
    if n is None:
        return ''
    if n == n.to_integral_value() and abs(n) >= 1:
        # keep two decimals for money when the shop used them; integer is fine for whole units
        return str(int(n)) if n < 1000 else f'{n:.2f}' if False else str(int(n))
    return f'{n:.2f}'


PRICE_RE_SUFFIX = re.compile(
    r'(?P<amt>\d{1,3}(?:[.,\s]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*'
    r'(?P<cur>S?Fr\.|Ft|HUF|Kč|CZK|zł|PLN|€|EUR|£|GBP|kr|SEK|NOK|DKK|USD|CHF|GEL|lari|ლარი|₾)(?:\b|(?=\s|$))',
    re.I,
)

def price_from_text(text: str, prefer_currency: str = ''):
    if not text:
        return '', ''
    found = []
    blob = text.replace('\xa0', ' ')
    for rx in (PRICE_RE, PRICE_RE_SUFFIX):
        for m in rx.finditer(blob):
            n = dec(m.group('amt'))
            if n is None or n <= 0:
                continue
            cur = currency_of(m.group('cur'))
            found.append((n, cur))
    if not found:
        return '', ''
    if prefer_currency:
        pref = [f for f in found if f[1] == prefer_currency]
        if pref:
            found = pref
    n, cur = min(found, key=lambda x: x[0])
    # Prefer an explicit ISO code for the same amount over a symbol
    # (avoids "sats$38" being read as SGD when the shop also wrote USD).
    iso = [f for f in found if f[0] == n and len(f[1]) == 3]
    if iso:
        n, cur = iso[0]
    return format_price(n), cur


def same_host(u, base) -> bool:
    pu, pb = urlparse(u), urlparse(base)
    a = (pu.netloc or pb.netloc).lower().replace('www.', '')
    b = pb.netloc.lower().replace('www.', '')
    return bool(a and a == b)


def absolutize(u, base):
    if not u:
        return ''
    if isinstance(u, list):
        u = u[0] if u else ''
    if isinstance(u, dict):
        u = u.get('url') or u.get('contentUrl') or u.get('@id') or ''
    u = str(u).strip()
    if u.startswith('//'):
        u = 'https:' + u
    if not u:
        return ''
    return urljoin(base, u)


def rel(u, base):
    u = absolutize(u, base)
    pu, pb = urlparse(u), urlparse(base)
    if pu.netloc.replace('www.', '') == pb.netloc.replace('www.', ''):
        return pu.path + (('?' + pu.query) if pu.query else '')
    return u


def img_ok(u):
    if not u:
        return ''
    if PLACEHOLDER_IMG.search(u):
        return ''
    if re.search(r'/banners?/|/badges?/', str(u), re.I):
        return ''
    return img_compact(u)


SHOP_SECTION_SKIP = re.compile(
    r'/shop/(all|all-products|cart|checkout|login|account)(?:/|$|\?)',
    re.I)
CART_END = re.compile(r'/(cart|checkout)/?$', re.I)

def path_skipped(path: str) -> bool:
    p = path or '/'
    if editorial_product_url(p) or nonshop_offsite_url(p):
        return True
    return bool(SKIP_PATH.search(p) or SHOP_SECTION_SKIP.search(p) or CART_END.search(p) or p in ('/', '') or junk_product_path(p))


def is_product_url(u: str, from_product_sitemap: bool = False) -> bool:
    if editorial_product_url(u) or nonshop_offsite_url(u):
        return False
    path = urlparse(u).path or '/'
    if is_asset_url(u) or is_asset_url(path):
        return False
    if path_skipped(u) or path_skipped(path):
        return False
    if ORDERLA_PROD.search(path) or WIX_PROD.search(path) or PROD_PATH.search(path) or PRESTA_PROD.search(path):
        return True
    if from_product_sitemap:
        if MAGENTO_PROD.search(path):
            return True
        segs = [s for s in path.strip('/').split('/') if s]
        # product sitemap URLs that aren't just a language or category root
        if segs and not re.fullmatch(r'[a-z]{2}(-[a-z]{2})?', segs[-1], re.I) and len(segs[-1]) > 2:
            return True
    return False


def is_product_sitemap(u: str) -> bool:
    """True for a sitemap of product URLs.

    BigCommerce uses xmlsitemap.php?type=products&page=2. The query string
    'page=' must not be treated as a blog/page sitemap.
    """
    pu = urlparse(u)
    typ = (parse_qs(pu.query or '').get('type') or [''])[0].lower()
    if typ:
        return typ in (
            'products', 'product', 'katalog', 'catalog', 'collection',
            'goods', 'artikel', 'item', 'store-products',
        )
    path = pu.path or u
    # Word boundaries so "item" does not match "sitemap".
    return bool(re.search(r'(?i)(?:^|/)[^/]*\b(?:products?|katalog|catalog|collection|goods|artikel|items?|store-products)\b', path)) and not re.search(r'(?i)(?:^|/)(?:pages?|blog|posts?|categor(?:y|ies)|author|tags?|image|video)(?:/|\.|$)', path)


# -------------------- JSON-LD / microdata / OG --------------------
def _ld_offers(obj):
    if not isinstance(obj, dict):
        return '', ''
    offers = obj.get('offers')
    if isinstance(offers, list) and offers:
        best, best_s, cur = None, '', ''
        for o in offers:
            if not isinstance(o, dict):
                continue
            s, c = str(o.get('price') or o.get('lowPrice') or '').strip(), (o.get('priceCurrency') or '').upper()
            n = dec(s)
            if n is None or n <= 0:
                continue
            if best is None or n < best:
                best, best_s, cur = n, s, c
        return best_s, cur
    if isinstance(offers, dict):
        s = str(offers.get('price') or offers.get('lowPrice') or '').strip()
        c = (offers.get('priceCurrency') or obj.get('priceCurrency') or '').upper()
        n = dec(s)
        return (s, c) if n is not None and n > 0 else ('', c if c else '')
    # Some shops put price/priceCurrency on the Product itself (no Offer). Only
    # used when both are present, so a bare number never becomes a price.
    s = str(obj.get('price') or '').strip()
    c = str(obj.get('priceCurrency') or '').upper()
    n = dec(s) if s else None
    if n is not None and n > 0 and c:
        return s, c
    return '', ''


def parse_jsonld_products(html):
    soup = BeautifulSoup(html or '', 'html.parser')
    found = []
    for sc in soup.find_all('script', type=lambda t: t and 'ld+json' in t.lower()):
        raw = sc.string or sc.get_text() or ''
        raw = raw.strip()
        if not raw:
            continue
        try:
            j = json.loads(raw)
        except Exception:
            # some shops concatenate two objects; some put raw newlines inside
            # strings (MissPrint) -> strict=False accepts control characters
            j = None
            for cand in (raw, '[' + raw.replace('}{', '},{') + ']'):
                try:
                    j = json.loads(cand, strict=False)
                    break
                except Exception:
                    continue
            if j is None:
                continue
        items = j if isinstance(j, list) else (j.get('@graph', [j]) if isinstance(j, dict) else [])
        if not isinstance(items, list):
            items = [items]
        stack = list(items)
        while stack:
            it = stack.pop()
            if isinstance(it, list):
                stack.extend(it)
                continue
            if not isinstance(it, dict):
                continue
            t = it.get('@type')
            types = [str(x).lower() for x in (t if isinstance(t, list) else [t]) if x]
            if 'product' in types or 'individualproduct' in types or 'productmodel' in types or 'offercatalog' in types:
                found.append(it)
            for k in ('itemListElement', 'hasVariant', 'offers', 'item', 'mainEntity', 'about'):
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
    if isinstance(url, dict):
        url = url.get('url') or url.get('@id') or ''
    img = it.get('image')
    if isinstance(img, list) and img:
        img = img[0]
    if isinstance(img, dict):
        img = img.get('url') or img.get('contentUrl') or ''
    price, cur = _ld_offers(it)
    path = rel(url, base) if url else ''
    if not name or not ok_title(name) or not path or path_skipped(path):
        return None
    if not same_host(absolutize(url, base) if url else base, base) and url and urlparse(str(url)).netloc:
        # off-site
        if not same_host(str(url), base):
            return None
    return [name, path, 'p', '', img_ok(absolutize(str(img or ''), base)), '', price, (cur or '').upper(), stock_from_offers(it)]


def parse_microdata_products(html, base):
    soup = BeautifulSoup(html or '', 'html.parser')
    items = []
    for el in soup.find_all(attrs={'itemtype': True}):
        it = ' '.join(el.get('itemtype') if isinstance(el.get('itemtype'), list) else [el.get('itemtype') or ''])
        if 'schema.org/Product' not in it and '/Product' not in it:
            continue
        def prop(name):
            node = el.find(attrs={'itemprop': name})
            if not node:
                return ''
            return node.get('content') or node.get('href') or node.get('src') or clean(node.get_text()) or ''
        name = clean(prop('name'))[:110]
        url = prop('url') or (el.get('href') if el.name == 'a' else '') or ''
        # nested offer
        price = prop('price')
        cur = (prop('priceCurrency') or '').upper()
        img = prop('image')
        if not url:
            a = el.find('a', href=True)
            url = a['href'] if a else ''
        if not name:
            # itemprop name on the element itself
            name = clean(el.get('content') or '')[:110]
        path = rel(url, base) if url else ''
        if not name or not ok_title(name) or not path or path_skipped(path):
            continue
        n = dec(price)
        if n is None or n <= 0:
            price = ''
        stock = norm_avail(prop('availability'))
        items.append([name, path, 'p', '', img_ok(absolutize(img, base)), '', str(price or ''), cur, stock])
    return items


def parse_opengraph(html, base):
    soup = BeautifulSoup(html or '', 'html.parser')
    def og(*keys):
        for k in keys:
            m = soup.find('meta', attrs={'property': k}) or soup.find('meta', attrs={'name': k})
            if m and m.get('content'):
                return m['content'].strip()
        return ''
    typ = (og('og:type') or '').lower()
    if typ not in ('product', 'og:product', 'product.item', 'product.group'):
        # still accept if product:price:amount is present
        if not og('product:price:amount', 'og:price:amount'):
            return None
    name = clean(og('og:title', 'og:product:title'))[:110]
    url = og('og:url') or ''
    img = og('og:image:secure_url', 'og:image')
    price = og('product:price:amount', 'og:price:amount', 'product:price')
    cur = (og('product:price:currency', 'og:price:currency', 'product:price:currency') or '').upper()
    path = rel(url, base) if url else ''
    if not name or not ok_title(name) or not path or path_skipped(path):
        return None
    n = dec(price)
    if n is None or n <= 0:
        price = ''
    stock = norm_avail(og('product:availability', 'og:availability', 'product:condition'))
    return [name, path, 'p', '', img_ok(absolutize(img, base)), '', str(price or ''), cur, stock]


def products_from_html_markup(html, base):
    """JSON-LD + microdata + OpenGraph products on a page (listing or PDP)."""
    items = []
    seen = set()
    def add(row):
        if not row:
            return
        k = (row[1] or '').split('?')[0].rstrip('/').lower()
        if not k or k in seen:
            return
        seen.add(k)
        items.append(row)
    for it in parse_jsonld_products(html):
        add(jsonld_item(it, base))
    for row in parse_microdata_products(html, base):
        add(row)
    add(parse_opengraph(html, base))
    return items


# -------------------- HTML product cards --------------------
def _visible_price_text(el):
    """Text of el with strikethrough / <del> / .text-line-through removed."""
    node = BeautifulSoup(str(el), 'html.parser')
    for bad in node.select('del, s, strike, [class*="line-through"], [class*="linethrough"], [class*="text-line-through"], .was-price, .regular-price, .old-price, .price-old, .price-of, .price--was, .compare-at'):
        bad.decompose()
    return clean(node.get_text(' '))


# Finance / credit-threshold copy is not a selling price. Applied before
# price_from_text so "Minimum spend applies from £99" cannot become £99.
FINANCE_AMT = re.compile(
    r'(?i)(?:minimum spend|credit limit|assumed credit(?: limit)?|'
    r'pay from|starting from|finance from)[^\d]{0,30}'
    r'(?:£|\$|€|USD|EUR|GBP)?\s*\d[\d.,]*'
)

def _strip_finance_amounts(text: str) -> str:
    if not text:
        return ''
    return clean(FINANCE_AMT.sub(' ', text))


# Promo badges / sale stickers are not product names or photos.
BADGE_NAME = re.compile(
    r'^(badge\s*\d+|sale|on\s*sale|hot|new!?|new arrival|discount|save\s*\d+\s*%?|'
    r'-\d+\s*%|\d+\s*%(\s*off)?|promo|label|sticker)$',
    re.I,
)
BADGE_IMG_CLASS = re.compile(r'\b(badge|sale-badge|on-sale|discount-badge|promo-badge|sticker)\b', re.I)
BG_IMG_URL = re.compile(r'background(?:-image)?\s*:\s*url\([\'"]?([^\'")]+)', re.I)


def is_badge_name(name: str) -> bool:
    t = clean(name or '')
    return bool(t) and bool(BADGE_NAME.match(t))


# Button/CTA labels reused on every card ("See the full page →", "Shop on Conduit →").
CTA_TITLE = re.compile(
    r'^(see( the)? full page|shop on \w+|shop now|learn more|read more|'
    r'view (all|more|details|product)|buy now|click here|find out more|'
    r'shore excursions|best things to do)\s*(→|->|»)?$',
    re.I,
)


def is_junk_title(name: str) -> bool:
    t = clean(name or '')
    return bool(t) and (is_badge_name(t) or bool(CTA_TITLE.match(t)))


def is_badge_image(url: str = '', img=None) -> bool:
    if url and re.search(r'/banners?/|/badges?/', urlparse(str(url)).path or str(url), re.I):
        return True
    if img is not None:
        cls = ' '.join(img.get('class') or [])
        if BADGE_IMG_CLASS.search(cls):
            return True
        if is_badge_name(img.get('alt') or ''):
            return True
    return False


def _link_title(a):
    imgs = a.find_all('img') if a else []
    alts = [clean(img.get('alt') or '') for img in imgs if not is_badge_image(img.get('src') or '', img) and not is_badge_name(img.get('alt') or '')]
    for cand in (
        clean(a.get('title') or ''),
        clean(a.get('aria-label') or ''),
        *alts,
    ):
        if ok_title(cand) and not SKIP_TITLE.match(cand) and not is_junk_title(cand):
            return cand[:110]
    # prefer a dedicated title node
    for sel in ['.product-title', '.product-name', '.card-title', '.woocommerce-loop-product__title',
                'h1', 'h2', 'h3', 'h4', 'p.text-black', '[class*="product-title"]', '[class*="product-name"]']:
        n = a.select_one(sel) if hasattr(a, 'select_one') else None
        if n:
            t = clean(n.get_text())
            if ok_title(t) and not SKIP_TITLE.match(t):
                return t[:110]
    t = clean(a.get_text(' '))
    # strip NEW badges and prices from the title
    t = re.sub(r'\bNEW\b', ' ', t)
    t = PRICE_RE.sub(' ', t)
    t = re.sub(r'\bFrom\b', ' ', t, flags=re.I)
    t = clean(t)
    return t[:110] if ok_title(t) and not SKIP_TITLE.match(t) and not is_junk_title(t) else ''


def _background_image(el, base):
    if not el:
        return ''
    style = el.get('style') or ''
    m = BG_IMG_URL.search(style)
    if not m:
        return ''
    src = m.group(1).strip()
    if not src or src.startswith('data:'):
        return ''
    u = img_ok(absolutize(src, base))
    if u and not is_badge_image(u):
        return u
    return ''


def _card_image(a, base):
    nodes = []
    if a:
        nodes.extend(a.find_all('img'))
        if a.parent:
            for img in a.parent.find_all('img', recursive=True):
                if img not in nodes:
                    nodes.append(img)
    for img in nodes:
        if is_badge_image(img.get('src') or '', img):
            continue
        # Prefer lazy-load URLs over src: src is often a 1x1 data-URI placeholder.
        cands = [
            img.get('data-original'), img.get('data-src'), img.get('data-lazy-src'),
            img.get('data-bg'), img.get('srcset'), img.get('data-srcset'), img.get('src'),
        ]
        for src in cands:
            if not src or str(src).startswith('data:'):
                continue
            src = first_srcset_url(str(src).strip())
            if not src or src.startswith('data:'):
                continue
            if is_badge_image(src, img):
                continue
            u = img_ok(absolutize(src, base))
            if u:
                return u
    # Some shops (MegaTechnica) put the product photo in the link's CSS background
    # and only use <img> for a sale/badge sticker.
    el = a
    for _ in range(4):
        if not el:
            break
        u = _background_image(el, base)
        if u:
            return u
        el = getattr(el, 'parent', None)
    return ''


def parse_html_cards(html, base, cap=200):
    soup = BeautifulSoup(html or '', 'html.parser')
    # drop nav/footer/header so category menus (Orderla /c/...) are not products
    for chunk in soup.select('nav, header, footer, [id*="menu"], [class*="mobile-menu"], [class*="main-nav"], [class*="navbar"]'):
        chunk.decompose()
    items = []
    seen = set()

    def add(name, href, img, price, cur, extra='', stock=''):
        if not name or not ok_title(name) or SKIP_TITLE.match(name) or is_junk_title(name):
            return
        path = rel(href, base) if href else ''
        if not path or path_skipped(path) or path_skipped(href or '') or is_asset_url(path) or is_asset_url(href or ''):
            return
        if drop_catalog_row(path or href or '', price, 'p'):
            return
        k = path.split('?')[0].rstrip('/').lower()
        if k in seen:
            return
        # require a product-shaped URL, or a price plus a path deeper than the homepage
        if not is_product_url(urljoin(base, path)) and not price:
            return
        if not is_product_url(urljoin(base, path)) and price:
            # price + a reasonably specific slug
            slug = urlparse(path).path.strip('/').split('/')[-1]
            if not slug or len(slug) < 3 or slug.lower() in ('shop', 'store', 'products', 'index'):
                return
        seen.add(k)
        st = stock if stock in ('in', 'out', 'preorder') else ''
        items.append([name[:110], path, 'p', extra[:80], img, '', price, cur, st])

    def structured_price(root):
        """Prefer the shop's own itemprop / data-price over free text.

        Scan UK puts the real amount in itemprop=price and data-price
        (e.g. 2199.98) while the same page also says "Minimum spend applies
        from £99". Free-text min() would otherwise pick the finance threshold.
        """
        if not root:
            return '', ''
        raw = ''
        cur = ''
        price_node = root.find(attrs={'itemprop': re.compile(r'^(price|lowPrice)$', re.I)})
        cur_node = root.find(attrs={'itemprop': re.compile(r'^priceCurrency$', re.I)})
        if price_node:
            raw = (price_node.get('content') or price_node.get('value') or
                   price_node.get('data-price') or clean(price_node.get_text()) or '')
        if not raw:
            for el in root.find_all(True):
                cand = el.get('data-price') if hasattr(el, 'get') else None
                if cand is None:
                    continue
                n = dec(str(cand))
                if n is not None and n > 0:
                    raw = str(cand)
                    break
        n = dec(raw) if raw else None
        if n is None or n <= 0:
            return '', ''
        if cur_node:
            cur = (cur_node.get('content') or clean(cur_node.get_text()) or '').strip()
            cur = currency_of(cur) or (cur.upper() if len(cur) == 3 and cur.isalpha() else '')
        if not cur:
            for el in root.find_all(True):
                cand = el.get('data-currency') or el.get('data-product-currency')
                if not cand and el.get('itemprop') == 'priceCurrency':
                    cand = el.get('content') or clean(el.get_text())
                if not cand:
                    continue
                token = str(cand).strip()
                cur = currency_of(token) or (token.upper() if len(token) == 3 and token.isalpha() else '')
                if cur:
                    break
        # A bare number is not a price we can show. Currency must come from the shop.
        if not cur:
            return '', ''
        return format_price(n), cur

    def card_price(root):
        """Prefer the shop's current price node; never use a struck-through compare-at alone."""
        price, cur = structured_price(root)
        if price:
            return price, cur
        node = root.select_one('.price-new, .special, .price--current, .sales, [class*="price-new"], .woocommerce-Price-amount, span.price, .price .amount, .price, .shop-price, [class*="shop-price"]') if root else None
        if node:
            txt = clean(node.get_text(' '))
            prefix = root.select_one('.price .prefix, .prefix')
            if prefix and not re.search(r'R\$|BRL|EUR|USD|GBP|€|£|\$', txt):
                txt = clean(prefix.get_text()) + ' ' + txt
            price, cur = price_from_text(_strip_finance_amounts(txt))
            if price:
                return price, cur
        txt = _strip_finance_amounts(_visible_price_text(root) if root else '')
        return price_from_text(txt)

    def card_stock(root):
        """Stock only from the shop's own signals on this card. Unknown stays empty."""
        if not root:
            return ''
        blob = ' '.join(' '.join(el.get('class') or []) for el in [root] + root.find_all(True, limit=40))
        btn = root.select_one('.cart a, a.buy, button.buy, .add-to-cart, .button-cart, [onclick*="addToCart"]')
        btn_class = ' '.join(btn.get('class') or []) if btn else ''
        btn_text = clean(btn.get_text()) if btn else ''
        # explicit out-of-stock first
        if re.search(r'\b(out-of-stock|out-stock|outofstock|sold-out|issoldout|is-sold-out|esgotado|indisponivel|unavailable)\b', blob + ' ' + btn_class + ' ' + btn_text, re.I):
            return 'out'
        if re.search(r'esgotado|indispon[ií]vel|sold out|out of stock', btn_text, re.I):
            return 'out'
        card_text = clean(root.get_text(' '))
        if re.search(r'\bsold\s*out\b|\bout of stock\b|esgotado|indispon[ií]vel', card_text, re.I):
            return 'out'
        if re.search(r'\b(in-stock|instock)\b', btn_class) or re.search(r'\b(in-stock|instock)\b', blob):
            return 'in'
        return ''

    selectors = [
        'a.card-link[href]',
        'a.product-thumbnail[href]',
        'a.woocommerce-loop-product__link[href]',
        'a.product-card[href]',
        'a.product-item-link[href]',  # Magento
        'a.product-title[href]',
        'a.product-name[href]',
        'a.product-link[href]',
        '.item-product a[href]',
        '.product-list .product a[href]',
        '.product-miniature a[href]',
        '.product-card a[href]',
        '.product-item a[href]',
        'li.product a[href]',
        'article.product a[href]',
        'article.product-card a[href]',
        '.shop-item a[href]',
        '[data-product-id] a[href]',
        '[data-productid] a[href]',
        '[class*="product-card"] a[href]',
        '[class*="productCard"] a[href]',
        '[class*="product-item"] a[href]',
        'a[href*="/p/"]',
        'a[href*="/product"]',
        'a[href*="/produkt"]',
        'a[href*="/produit"]',
        'a[href*="/producto"]',
        'a[href*="/product-page/"]',
        'a[href*="/products/"]',
        'a.shop-card[href]',
        'a[class*="shop-card"][href]',
        'a[href*="/shop/"]',
    ]
    seen_a = set()
    for sel in selectors:
        for a in soup.select(sel):
            href = a.get('href') or ''
            if not href or href.startswith(('#', 'javascript:', 'mailto:')):
                continue
            # skip category-only Orderla links
            path = urlparse(urljoin(base, href)).path
            if re.search(r'^/c/[^/]+/?$', path):
                continue
            ident = (id(a), href)
            if ident in seen_a:
                continue
            seen_a.add(ident)
            # walk up to a product card container (not card-link / card-body)
            root = a
            found_root = a
            for _ in range(6):
                if not root.parent or root.parent.name in ('body', 'html'):
                    break
                root = root.parent
                tokens = {c.lower() for c in (root.get('class') or [])}
                if tokens & {'card-link', 'card-body', 'card-text', 'card-title'}:
                    continue
                if tokens & {'card', 'product', 'product-card', 'product-item', 'product-miniature',
                             'product-grid-item', 'shop-item'} or any(
                    t.startswith('product') or t.endswith('-product') for t in tokens
                ):
                    found_root = root
                    break
            # Title and price often live on siblings of the thumbnail <a> inside
            # a bare <li> (MegaTechnica special offers have no product-* class).
            if found_root is a:
                host = a.find_parent(['li', 'article'])
                if host is not None:
                    found_root = host
            root = found_root
            name = _link_title(a)
            if not name or is_junk_title(name):
                # A text link with the same href often carries the real product name.
                href_path = (urlparse(urljoin(base, href)).path or '').rstrip('/')
                if root is not a:
                    for b in root.find_all('a', href=True):
                        if b is a:
                            continue
                        bp = (urlparse(urljoin(base, b.get('href') or '')).path or '').rstrip('/')
                        if bp == href_path:
                            tname = clean(b.get_text())
                            if ok_title(tname) and not SKIP_TITLE.match(tname) and not is_junk_title(tname):
                                name = tname[:110]
                                break
                if not name or is_junk_title(name):
                    name = _link_title(root) if root is not a else ''
                if not name:
                    p = root.find(class_=re.compile(r'title|name|text-black', re.I)) if root else None
                    if p:
                        t = clean(p.get_text())
                        t = PRICE_RE.sub(' ', t)
                        t = re.sub(r'\bNEW\b|\bFrom\b', ' ', t, flags=re.I)
                        t = clean(t)
                        if ok_title(t) and not SKIP_TITLE.match(t):
                            name = t[:110]
            if not name:
                continue
            price, cur = card_price(root)
            img = _card_image(root if root else a, base) or _card_image(a, base)
            extra = ''
            author = root.select_one('p.author, .author a, .product-author') if root else None
            if author:
                extra = clean(author.get_text())[:80]
            add(name, href, img, price, cur, extra=extra, stock=card_stock(root))
            if hit_cap(len(items), cap):
                return items
    return items


def drop_prices_without_currency(items):
    """Keep the product row, but never store a price that has no currency."""
    for it in items or []:
        if not isinstance(it, list) or len(it) < 7:
            continue
        while len(it) < 8:
            it.append('')
        cur = (it[7] or '').strip().upper()
        if cur and cur not in KNOWN_CUR and not (len(cur) == 3 and cur.isalpha()):
            cur = ''
        if it[6] and not cur:
            it[6] = ''
            it[7] = ''
        elif it[6] and cur:
            it[7] = cur
    return items


def currency_from_html(html: str) -> str:
    soup = BeautifulSoup(html or '', 'html.parser')
    for k in ('og:price:currency', 'product:price:currency'):
        m = soup.find('meta', attrs={'property': k}) or soup.find('meta', attrs={'name': k})
        if m and m.get('content') and m['content'].strip().upper() in KNOWN_CUR:
            return m['content'].strip().upper()
    patterns = [
        r'priceCurrency["\s:>]+([A-Z]{3})',
        r'"currencyCode"\s*:\s*"([A-Z]{3})"',
        r'"priceCurrency"\s*:\s*"([A-Z]{3})"',
        r'"currency_code"\s*:\s*"([A-Z]{3})"',
    ]
    for pat in patterns:
        mm = re.search(pat, html or '', re.I)
        if mm and mm.group(1).upper() in KNOWN_CUR:
            return mm.group(1).upper()
    # WooCommerce store currency, e.g. "\u20ac" or "Fr."
    sm = re.search(r'currency_format_symbol"\s*:\s*"((?:\\u[0-9a-fA-F]{4}|[^"])+)"', html or '')
    if sm:
        raw = sm.group(1).encode('utf-8').decode('unicode_escape') if '\\u' in sm.group(1) or sm.group(1).startswith('\\') else sm.group(1)
        cur = currency_of(raw) or currency_of(raw + ('' if raw.endswith('.') else '.'))
        if cur:
            return cur
    return ''


def _ok_json(r):
    if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
        return None
    ct = (r.headers.get('content-type') or '').lower()
    try:
        # some APIs return json with a text/plain or missing type
        j = r.json()
    except Exception:
        return None
    if 'html' in ct and not isinstance(j, (list, dict)):
        return None
    return j


def _ok_html(r):
    if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
        return ''
    text = r.text or ''
    if not text or text.lstrip().startswith('<?xml'):
        return text if '<html' in text.lower() else ''
    return text


# -------------------- platform fetchers --------------------

def _pages_for(cap, per_page, hard_max=2000):
    """How many API pages are needed for cap items. cap<=0 follows the API to the end."""
    return pages_for(cap, per_page, hard_max=hard_max)


def _is_truncated_result(r):
    return r == 'host-budget'


def shopify_alt(s, base, rules, cap, polite, allowed, pin=None, html_home=''):
    """Shopify /products.json under language or shop prefixes, and a discovered myshopify domain."""
    items, currency, src = [], '', ''
    tried = set()

    def pull(origin, prefix=''):
        nonlocal items, currency, src
        page_path = (prefix.rstrip('/') + '/products.json') if prefix else '/products.json'
        # collections/all prefix already includes products.json via prefix
        if prefix.endswith('/collections/all'):
            page_path = prefix + '/products.json'
        max_pages = _pages_for(cap, 250)
        pull.truncated = False
        for page in range(1, max_pages + 1):
            url = urljoin(origin, f'{page_path}?limit=250&page={page}')
            key = url.split('?')[0] + f'?page={page}'
            if key in tried:
                return
            tried.add(key)
            if not allowed(rules, url):
                return
            r = polite(s, url, rules, accept_json=True)
            if _is_truncated_result(r):
                pull.truncated = True
                return
            j = _ok_json(r)
            if not j or not isinstance(j, dict):
                return
            ps = j.get('products') or []
            if not ps:
                return
            for p in ps:
                if not (p.get('handle') and p.get('title')):
                    continue
                extra = ' '.join(x for x in [clean(p.get('vendor') or ''), clean(p.get('product_type') or '')] if x)
                im = (p.get('images') or [{}])[0]
                im = im.get('src') if isinstance(im, dict) else ''
                if not im:
                    im = (p.get('image') or {}).get('src') or ''
                tg = p.get('tags') or []
                if isinstance(tg, str):
                    tg = [t.strip() for t in tg.split(',')]
                cats = clean(p.get('product_type') or '')[:60] + '|' + ','.join(clean(t)[:30] for t in tg[:12] if t)[:160]
                price, _d = '', False
                best = None
                best_s = ''
                for v in p.get('variants') or []:
                    n = dec(v.get('price'))
                    if n is None:
                        continue
                    if best is None or n < best:
                        best, best_s = n, str(v.get('price')).strip()
                price = best_s
                # product URL stays on the public origin, not the myshopify host, when possible
                pub = base if 'myshopify.com' not in urlparse(base).netloc else origin
                items.append(attach_sizes([clean(p['title'])[:110], '/products/' + p['handle'], 'p', extra[:80], img_compact(im), cats, price, currency, stock_from_shopify(p)], shopify_sizes(p)))
                if hit_cap(len(items), cap):
                    src = 'shopify-alt'
                    pull.truncated = True
                    return
            if len(ps) < 250:
                if items:
                    src = 'shopify-alt'
                return
            if page == max_pages:
                pull.truncated = True
        if items:
            src = 'shopify-alt'

    origins = [base]
    # discover a myshopify domain from the homepage, then fetch its products.json
    html = html_home or ''
    if not html:
        home = urljoin(base, '/')
        if allowed(rules, home):
            r = polite(s, home, rules, timeout=20)
            html = _ok_html(r)
    if html:
            m = re.search(r'https?://([a-z0-9][a-z0-9-]*\.myshopify\.com)', html, re.I)
            if m:
                origins.append('https://' + m.group(1).lower() + '/')
            # Shopify Markets currency from published snippets
            if not currency:
                cm = re.search(r'"currency"\s*:\s*"([A-Z]{3})"', html) or re.search(r'cart_currency=([A-Z]{3})', html)
                if cm:
                    currency = cm.group(1).upper()
    for origin in origins:
        if pin and currency:
            try:
                pin(s, origin, currency, '')
            except Exception:
                pass
        for prefix in [p for p in SHOPIFY_PREFIXES if p]:  # skip bare /products.json (already tried)
            if items:
                return take(items, cap), currency, src, bool(getattr(pull, 'truncated', False) or hit_cap(len(items), cap))
            pull(origin, prefix)
    return take(items, cap), currency, src, bool(getattr(pull, 'truncated', False) or hit_cap(len(items), cap))


def woo_alt(s, base, rules, cap, polite, allowed, rel_fn, woo_price):
    """Woo Store API under rest_route and a few extra prefixes."""
    items, currency = [], ''
    prefixes = ['']
    # if the listing URL already has a subpath (shop lives under /shop etc.), try that origin only
    for prefix in prefixes + ['/shop', '/store', '/en', '/en/shop']:
        for path in (
            '/wp-json/wc/store/v1/products?per_page=100',
            '/wp-json/wc/store/products?per_page=100',
            '/?rest_route=/wc/store/v1/products&per_page=100',
            '/index.php?rest_route=/wc/store/v1/products&per_page=100',
        ):
            got = False
            max_pages = _pages_for(cap, 100)
            truncated = False
            for page in range(1, max_pages + 1):
                if '?' in path:
                    url = urljoin(base, prefix + path + f'&page={page}')
                else:
                    url = urljoin(base, prefix + path + f'?page={page}')
                if not allowed(rules, url):
                    break
                r = polite(s, url, rules, accept_json=True)
                if _is_truncated_result(r):
                    truncated = True
                    break
                j = _ok_json(r)
                if not isinstance(j, list) or not j:
                    break
                got = True
                for p in j:
                    if not (isinstance(p, dict) and p.get('permalink') and p.get('name')):
                        continue
                    im = (p.get('images') or [{}])[0]
                    im = (im.get('thumbnail') or im.get('src') or '') if isinstance(im, dict) else ''
                    cl = [clean(BeautifulSoup(c.get('name') or '', 'html.parser').get_text()) for c in p.get('categories', [])[:6] if isinstance(c, dict)]
                    tl = [clean(BeautifulSoup(t.get('name') or '', 'html.parser').get_text()) for t in (p.get('tags') or [])[:8] if isinstance(t, dict)]
                    price, cur = woo_price(p)
                    if cur and not currency:
                        currency = cur
                    items.append(attach_sizes([
                        clean(BeautifulSoup(p['name'], 'html.parser').get_text())[:110],
                        rel_fn(p['permalink'], base), 'p', ' '.join(cl)[:80],
                        img_compact(im),
                        (cl[0] if cl else '')[:60] + '|' + ','.join(cl[1:] + tl)[:160],
                        price, cur or currency, stock_from_woo(p),
                    ], woo_sizes(p)))
                    if hit_cap(len(items), cap):
                        return take(items, cap), currency, 'woo-alt', True
                if len(j) < 100:
                    break
                if page == max_pages:
                    truncated = True
            if got:
                return take(items, cap), currency, 'woo-alt' if items else '', truncated or hit_cap(len(items), cap)
    return take(items, cap), currency, 'woo-alt' if items else '', False


def magento(s, base, rules, cap, polite, allowed):
    url = urljoin(base, '/graphql')
    if not allowed(rules, url):
        return [], '', 'robots'
    query = (
        'query($n:Int!,$p:Int!){products(search:"",pageSize:$n,currentPage:$p){total_count items{'
        'name sku url_key url_suffix image{url} price_range{minimum_price{regular_price{value currency}'
        'final_price{value currency}}}}}}'
    )
    items, currency = [], ''
    max_pages = _pages_for(cap, 50)
    for page in range(1, max_pages + 1):
        body = json.dumps({'query': query, 'variables': {'n': 50, 'p': page}})
        # polite() may not send POST; do a guarded post via the session after robots/delay
        if not allowed(rules, url):
            break
        try:
            r = s.post(url, data=body, timeout=20, headers={
                'Content-Type': 'application/json', 'Accept': 'application/json',
                'Accept-Language': 'en-US,en;q=0.9',
            })
        except Exception:
            return items, currency, 'magento' if items else ''
        if getattr(r, 'status_code', 0) != 200:
            break
        try:
            j = r.json()
        except Exception:
            break
        ps = (((j or {}).get('data') or {}).get('products') or {}).get('items') or []
        if not ps:
            break
        for p in ps:
            name = clean(p.get('name') or '')[:110]
            key = p.get('url_key') or ''
            suf = p.get('url_suffix') or '.html'
            if suf and not str(suf).startswith('.') and suf != '/':
                # some stores set suffix to .html already
                pass
            path = '/' + key + (suf if key and suf else '')
            if not name or not key:
                continue
            img = ((p.get('image') or {}) or {}).get('url') or ''
            pr = ((p.get('price_range') or {}).get('minimum_price') or {})
            final = pr.get('final_price') or pr.get('regular_price') or {}
            price, cur = '', ''
            if isinstance(final, dict) and final.get('value') not in (None, ''):
                n = dec(final.get('value'))
                if n is not None and n > 0:
                    price = format_price(n)
                    cur = (final.get('currency') or '').upper()
                    if cur and not currency:
                        currency = cur
            items.append([name, path, 'p', '', img_ok(absolutize(img, base)), '', price, cur or currency, stock_from_payload(p)])
            if hit_cap(len(items), cap):
                return take(items, cap), currency, 'magento', True
        if len(ps) < 50:
            break
        if page == max_pages:
            return take(items, cap), currency, 'magento' if items else '', True
    return take(items, cap), currency, 'magento' if items else '', False


def _bigcommerce_storefront_token(html: str) -> str:
    """Public Storefront GraphQL token from the shop's own storefront HTML.

    Never log or persist the token. Returns '' when it isn't on the page.
    """
    if not html:
        return ''
    m = re.search(r'window\.stencilBootstrap\(\s*"default"\s*,\s*"((?:\\.|[^"\\])*)"', html)
    if m:
        try:
            raw = m.group(1).encode('utf-8').decode('unicode_escape')
            theme = json.loads(raw)
            if isinstance(theme, dict):
                for key in ('graphQLToken', 'storefrontToken', 'storefront_token'):
                    tok = theme.get(key) or ''
                    if isinstance(tok, str) and tok.startswith('eyJ') and len(tok) > 40:
                        return tok
        except Exception:
            pass
    for pat in (
        r'graphQLToken["\']?\s*:\s*["\'](eyJ[^"\']+)["\']',
        r'storefront_token["\']?\s*[:=]\s*["\'](eyJ[^"\']+)["\']',
        r'storefrontToken["\']?\s*[:=]\s*["\'](eyJ[^"\']+)["\']',
    ):
        m = re.search(pat, html)
        if m:
            return m.group(1)
    return ''


def _bigcommerce_stock(node: dict) -> str:
    """Stock from Storefront GraphQL only. Empty when the payload has no signal."""
    if not isinstance(node, dict):
        return ''
    status = ''
    av = node.get('availabilityV2')
    if isinstance(av, dict):
        status = av.get('status') or ''
    elif isinstance(node.get('availability'), str):
        status = node.get('availability') or ''
    inv = node.get('inventory') if isinstance(node.get('inventory'), dict) else {}
    in_stock = inv.get('isInStock') if 'isInStock' in inv else inv.get('isAvailable')
    st = stock_from_payload({'availability': status, 'inventory': inv, 'availabilityV2': av})
    if isinstance(in_stock, bool):
        if st == 'preorder':
            return 'preorder'
        return 'in' if in_stock else 'out'
    return st or ''


def _bigcommerce_row(p, base, currency):
    name = clean(p.get('name') or '')[:110]
    path_u = p.get('path') or ''
    if not path_u and isinstance(p.get('custom_url'), dict):
        path_u = p.get('custom_url', {}).get('url') or ''
    if not path_u:
        path_u = p.get('url') or ''
    if not name or not path_u:
        return None, currency
    img = ''
    di = p.get('defaultImage') or p.get('primary_image') or {}
    if isinstance(di, dict):
        img = di.get('url') or di.get('url_standard') or ''
    elif p.get('images'):
        im0 = p['images'][0]
        img = im0.get('url') if isinstance(im0, dict) else ''
    price, cur = '', ''
    prices = p.get('prices') or p.get('price') or {}
    if isinstance(prices, dict):
        sale = prices.get('salePrice')
        pr = None
        if isinstance(sale, dict) and dec(sale.get('value') or sale.get('amount')) is not None:
            n = dec(sale.get('value') or sale.get('amount'))
            if n is not None and n > 0:
                pr = sale
        if pr is None:
            pr = prices.get('price') or prices.get('calculated_price') or prices
        if isinstance(pr, dict):
            n = dec(pr.get('value') or pr.get('amount'))
            cur = (pr.get('currencyCode') or pr.get('currency') or '').upper()
            if n is not None and n > 0:
                price = format_price(n)
        else:
            n = dec(prices.get('price') or prices)
            if n is not None and n > 0:
                price = format_price(n)
    if cur and not currency:
        currency = cur
    return [name, rel(path_u, base), 'p', '', img_ok(absolutize(img, base)), '', price, cur or currency, _bigcommerce_stock(p)], currency


def _bigcommerce_graphql(s, base, rules, cap, polite, allowed):
    """Paginate the public Storefront GraphQL catalog (site.products)."""
    home = urljoin(base, '/')
    gql = urljoin(base, '/graphql')
    if not allowed(rules, gql) or not allowed(rules, home):
        return [], '', '', False
    r_home = polite(s, home, rules, timeout=25)
    if r_home == 'host-budget':
        return [], '', '', True
    html = _ok_html(r_home)
    token = _bigcommerce_storefront_token(html)
    if not token:
        return [], '', '', False
    query_core = (
        'query Products($first:Int!,$after:String){site{products(first:$first,after:$after){'
        'pageInfo{hasNextPage endCursor}'
        'edges{node{entityId name path defaultImage{url(width:320)}'
        'prices{price{value currencyCode} salePrice{value currencyCode}}'
        'availabilityV2{status} inventory{isInStock}'
    )
    query_opts = (
        'productOptions(first:15){edges{node{displayName isVariantOption '
        '... on MultipleChoiceOption {values(first:80){edges{node{label}}}}}}}'
        '}}}}}'
    )
    query_basic = query_core + '}}}}}'
    query = query_core + query_opts
    use_opts = True
    items, currency = [], ''
    after = None
    truncated = False
    max_pages = _pages_for(cap, 50)
    headers = {'Authorization': 'Bearer ' + token}
    for _page in range(max_pages):
        body = json.dumps({'query': query, 'variables': {'first': 50, 'after': after}})
        r = polite(s, gql, rules, accept_json=True, timeout=30, method='POST', data=body, headers=headers)
        if r == 'host-budget':
            truncated = True
            break
        j = _ok_json(r)
        if not j or not isinstance(j, dict):
            break
        if j.get('errors') and not ((j.get('data') or {}).get('site') or {}).get('products'):
            if use_opts:
                # productOptions not accepted on this storefront; finish without sizes.
                use_opts = False
                query = query_basic
                body = json.dumps({'query': query, 'variables': {'first': 50, 'after': after}})
                r = polite(s, gql, rules, accept_json=True, timeout=30, method='POST', data=body, headers=headers)
                if r == 'host-budget':
                    truncated = True
                    break
                j = _ok_json(r)
                if not j or not isinstance(j, dict):
                    break
                if j.get('errors') and not ((j.get('data') or {}).get('site') or {}).get('products'):
                    break
            else:
                break
        conn = ((j.get('data') or {}).get('site') or {}).get('products') or {}
        edges = conn.get('edges') or []
        if not edges:
            break
        for e in edges:
            node = (e or {}).get('node') if isinstance(e, dict) else None
            if not isinstance(node, dict):
                continue
            row, currency = _bigcommerce_row(node, base, currency)
            if not row:
                continue
            items.append(attach_sizes(row, bigcommerce_sizes(node)))
            if hit_cap(len(items), cap):
                return take(items, cap), currency, 'bigcommerce', True
        info = conn.get('pageInfo') or {}
        if not info.get('hasNextPage') or not info.get('endCursor'):
            return take(items, cap), currency, 'bigcommerce' if items else '', False
        after = info.get('endCursor')
    else:
        truncated = True
    return take(items, cap), currency, 'bigcommerce' if items else '', truncated


def bigcommerce(s, base, rules, cap, polite, allowed):
    items, currency = [], ''
    truncated = False
    for path in (
        '/api/storefront/products?limit=100&page=1',
        '/api/storefront/catalog/products?limit=100',
    ):
        url = urljoin(base, path)
        if not allowed(rules, url):
            continue
        r = polite(s, url, rules, accept_json=True)
        if r == 'host-budget':
            truncated = True
            break
        j = _ok_json(r)
        # sometimes wrapped
        ps = j if isinstance(j, list) else (j.get('data') or j.get('products') or []) if isinstance(j, dict) else []
        if not ps or not isinstance(ps, list) or not isinstance(ps[0], dict):
            continue
        max_pages = _pages_for(cap, 100)
        for page in range(1, max_pages + 1):
            if page > 1:
                url = urljoin(base, re.sub(r'page=\d+', f'page={page}', path) if 'page=' in path else path + f'&page={page}')
                if not allowed(rules, url):
                    break
                r = polite(s, url, rules, accept_json=True)
                if r == 'host-budget':
                    truncated = True
                    break
                j = _ok_json(r)
                ps = j if isinstance(j, list) else (j.get('data') or j.get('products') or []) if isinstance(j, dict) else []
                if not ps:
                    break
            for p in ps:
                row, currency = _bigcommerce_row(p, base, currency)
                if not row:
                    continue
                items.append(attach_sizes(row, bigcommerce_sizes(p)))
                if hit_cap(len(items), cap):
                    return take(items, cap), currency, 'bigcommerce', True
            if truncated:
                break
            if len(ps) < 100:
                break
            if page == max_pages:
                truncated = True
        if items:
            return take(items, cap), currency, 'bigcommerce', truncated
    gql_items, gql_cur, gql_src, gql_trunc = _bigcommerce_graphql(s, base, rules, cap, polite, allowed)
    if gql_items:
        return gql_items, gql_cur, gql_src, gql_trunc
    return items, currency, 'bigcommerce' if items else '', truncated or gql_trunc


def squarespace(s, base, rules, cap, polite, allowed):
    items, currency = [], ''
    seen = set()
    paths = ['/?format=json', '/shop/?format=json', '/store/?format=json', '/products/?format=json', '/store?format=json', '/shop?format=json']
    # also look at collection URLs later if homepage json lists them
    queue = list(paths)
    fetched = 0
    while queue and fetched < 8 and under_cap(len(items), cap):
        path = queue.pop(0)
        url = urljoin(base, path)
        if not allowed(rules, url):
            continue
        r = polite(s, url, rules, accept_json=True)
        j = _ok_json(r)
        if not isinstance(j, dict):
            continue
        fetched += 1
        # follow collection list
        for c in (j.get('collection') and [j.get('collection')] or []) + (j.get('collections') or []) + (((j.get('website') or {}).get('collections')) or [] if isinstance(j.get('website'), dict) else []):
            if not isinstance(c, dict):
                continue
            slug = c.get('urlId') or c.get('fullUrl') or c.get('url') or ''
            typ = (c.get('typeName') or c.get('type') or '')
            if slug and typ in ('products', 'Products', 10, 'Store'):
                cand = slug if str(slug).startswith('/') else '/' + str(slug)
                if not cand.endswith('?format=json'):
                    cand = cand.rstrip('/') + '/?format=json'
                if cand not in paths and cand not in queue:
                    queue.append(cand)
        listing = []
        col = j.get('collection') if isinstance(j.get('collection'), dict) else {}
        for key in ('items', 'products', 'listings'):
            v = j.get(key) or col.get(key)
            if isinstance(v, list):
                listing.extend(v)
        # sometimes featuredProducts
        fp = j.get('featuredProducts') or col.get('featuredProducts')
        if isinstance(fp, list):
            listing.extend(fp)
        for p in listing:
            if not isinstance(p, dict):
                continue
            # squarespace commerce items have structuredContent
            sc = p.get('structuredContent') or p
            if p.get('itemType') not in (None, 2, '2', 'product', 'Product') and not sc.get('priceMoney') and not sc.get('variants') and not p.get('price'):
                # page / blog item
                if not sc.get('productType') and 'price' not in sc:
                    continue
            name = clean(p.get('title') or p.get('name') or sc.get('title') or '')[:110]
            path_u = p.get('fullUrl') or p.get('url') or p.get('canonicalUrl') or ''
            if not name or not path_u:
                continue
            k = rel(path_u, base).split('?')[0].rstrip('/').lower()
            if k in seen:
                continue
            seen.add(k)
            img = ''
            assets = p.get('items') or p.get('assetUrl') or p.get('image')
            if isinstance(p.get('assetUrl'), str):
                img = p['assetUrl']
            elif isinstance(p.get('image'), dict):
                img = p['image'].get('url') or ''
            elif isinstance(p.get('images'), list) and p['images']:
                im0 = p['images'][0]
                img = im0.get('url') if isinstance(im0, dict) else ''
            price, cur = '', ''
            money = sc.get('priceMoney') or sc.get('salePriceMoney') or {}
            if isinstance(money, dict) and money.get('value') not in (None, ''):
                # Squarespace money value is often major units already, sometimes minor
                n = dec(money.get('value'))
                cur = (money.get('currency') or '').upper()
                if n is not None and n > 0:
                    # values like 1900 with currency USD on some payloads are cents; prefer variants
                    price = format_price(n)
            variants = sc.get('variants') or p.get('variants') or []
            if variants and isinstance(variants, list):
                best = None
                for v in variants:
                    if not isinstance(v, dict):
                        continue
                    raw = v.get('salePrice') or v.get('price') or (v.get('priceMoney') or {}).get('value')
                    # Squarespace variant prices are often in cents
                    n = dec(raw)
                    if n is None:
                        continue
                    # if an explicit money object exists with currency, prefer it
                    pm = v.get('priceMoney') or v.get('salePriceMoney') or {}
                    if isinstance(pm, dict) and pm.get('value') not in (None, ''):
                        n = dec(pm.get('value'))
                        cur = (pm.get('currency') or cur or '').upper()
                        if n is not None and n > 0 and (best is None or n < best):
                            best = n
                            price = format_price(n)
                        continue
                    # heuristic: large integers on shops that also show dollars are cents
                    if n >= 100 and n == n.to_integral_value():
                        n = n / Decimal(100)
                    if n > 0 and (best is None or n < best):
                        best = n
                        price = format_price(n)
            if cur and not currency:
                currency = cur
            items.append([name, rel(path_u, base), 'p', '', img_ok(absolutize(img, base)), '', price, cur or currency, stock_from_payload(p)])
            if hit_cap(len(items), cap):
                return items, currency, 'squarespace'
    return items, currency, 'squarespace' if items else ''


def wix(s, base, rules, cap, polite, allowed):
    items, currency = [], ''
    endpoints = (
        '/_api/stores-reader/v1/products?limit=100',
        '/_api/wix-ecommerce-storefront-web/api/v1/products?limit=100',
        '/_api/catalog-reader/v1/products?limit=100',
    )
    for path in endpoints:
        url = urljoin(base, path)
        if not allowed(rules, url):
            continue
        r = polite(s, url, rules, accept_json=True)
        j = _ok_json(r)
        if not j:
            continue
        ps = []
        if isinstance(j, list):
            ps = j
        elif isinstance(j, dict):
            ps = j.get('products') or j.get('items') or (j.get('data') or {}).get('products') or (j.get('data') or {}).get('items') or []
        if not ps or not isinstance(ps, list) or not isinstance(ps[0], dict):
            continue
        for p in ps:
            name = clean(p.get('name') or p.get('title') or '')[:110]
            slug = p.get('urlPart') or p.get('slug') or (p.get('url') or {}).get('path') if isinstance(p.get('url'), dict) else p.get('url') or ''
            if not name:
                continue
            path_u = slug if str(slug).startswith('/') else ('/product-page/' + str(slug) if slug else '')
            if not path_u:
                rid = p.get('id') or p.get('_id') or ''
                if rid:
                    path_u = '/product-page/' + str(rid)
                else:
                    continue
            img = ''
            media = p.get('media') or p.get('image') or {}
            if isinstance(media, dict):
                img = (media.get('mainMedia') or {}).get('image', {}).get('url') if isinstance(media.get('mainMedia'), dict) else media.get('url') or ''
                if not img and isinstance(media.get('image'), dict):
                    img = media['image'].get('url') or ''
            price, cur = '', ''
            pr = p.get('price') or p.get('priceData') or (p.get('priceInfo') or {}).get('price') or {}
            if isinstance(pr, dict):
                n = dec(pr.get('price') or pr.get('amount') or pr.get('value') or pr.get('formatted', {}).get('price') if isinstance(pr.get('formatted'), dict) else pr.get('price'))
                # prefer numeric
                for k in ('price', 'amount', 'value', 'discountedPrice'):
                    if pr.get(k) not in (None, ''):
                        n = dec(pr.get(k))
                        if n is not None:
                            break
                cur = (pr.get('currency') or pr.get('currencyCode') or '').upper()
                if n is not None and n > 0:
                    price = format_price(n)
            if cur and not currency:
                currency = cur
            items.append([name, rel(path_u, base), 'p', '', img_ok(absolutize(str(img or ''), base)), '', price, cur or currency, stock_from_payload(p)])
            if hit_cap(len(items), cap):
                return items, currency, 'wix'
        if items:
            return items, currency, 'wix'
    return items, currency, 'wix' if items else ''


def ecwid(s, base, rules, cap, polite, allowed, html=''):
    items, currency = [], ''
    if not html:
        home = urljoin(base, '/')
        if allowed(rules, home):
            r = polite(s, home, rules, timeout=20)
            html = _ok_html(r)
    if not html:
        return items, currency, ''
    store = None
    m = re.search(r'app\.ecwid\.com/(?:store|jsp|api/v3)/(\d+)', html) or re.search(r'data-store-id=["\']?(\d+)', html, re.I) or re.search(r'"storeId"\s*:\s*"?(\d+)', html)
    if m:
        store = m.group(1)
    tok = None
    tm = re.search(r'(public_[a-zA-Z0-9]+)', html) or re.search(r'storePublicToken["\s:]+["\']([a-zA-Z0-9_]+)', html)
    # only accept public_ tokens, never a private/secret/oauth token
    if tm and str(tm.group(1) if tm.lastindex else tm.group(0)).startswith('public_'):
        tok = tm.group(1) if tm.lastindex else tm.group(0)
    if store and tok:
        url = f'https://app.ecwid.com/api/v3/{store}/products?token={tok}&limit=100'
        # third-party host: only if robots of the shop didn't disallow a local proxy; we hit Ecwid's public API
        try:
            r = s.get(url, timeout=20, headers={'Accept': 'application/json'})
            j = r.json() if getattr(r, 'status_code', 0) == 200 else None
        except Exception:
            j = None
        ps = (j or {}).get('items') or []
        for p in ps:
            name = clean(p.get('name') or '')[:110]
            path_u = p.get('url') or ''
            if not path_u and p.get('id'):
                path_u = f'#!/p/{p.get("id")}'
            if not name:
                continue
            img = (p.get('thumbnailUrl') or (p.get('imageUrl') or ''))
            n = dec(p.get('defaultDisplayedPrice') or p.get('price'))
            cur = (p.get('currency') or p.get('defaultDisplayedPriceFormatted', '') or '')
            cm = CUR_CODE.search(str(p.get('currency') or ''))
            cur = (p.get('currency') or (cm.group(1) if cm else '') or '').upper()
            price = format_price(n) if n is not None and n > 0 else ''
            if cur and not currency:
                currency = cur
            items.append([name, rel(path_u, base) if path_u.startswith('http') else path_u, 'p', '', img_ok(img), '', price, cur or currency, stock_from_payload(p)])
            if hit_cap(len(items), cap):
                break
        if items:
            return take(items, cap), currency, 'ecwid'
    return items, currency, 'ecwid' if items else ''


def prestashop_from_html(html, base, cap=200):
    """PrestaShop listing pages expose article.product-miniature with itemprops or prices."""
    items = parse_html_cards(html, base, cap)
    if items:
        return items
    return take(products_from_html_markup(html, base), cap)


# -------------------- sitemap + HTML listing --------------------
SHOP_LISTING_PATHS = (
    '/', '/shop', '/store', '/products', '/shop/', '/store/', '/products/',
    '/en', '/en/shop', '/en/store', '/collection', '/collections/all',
    '/catalog', '/en/2-home', '/all-products', '/tienda', '/winkel',
    '/shop/all', '/shop/all/',
)



def shopify_sitemap_extend(s, base, rules, cap, polite, allowed):
    """Every product in a Shopify shop's product sitemaps, with the shop's own title and photo.

    The public /products.json endpoint stops at 25,000 items. Product sitemaps
    include <image:title> and <image:loc> written by the shop. Prices are left
    empty (never invented) so a later pass can fill them. cap<=0 means no cap.
    """
    from crawl import parse_sitemap_xml, get as crawl_get
    from xml.etree import ElementTree as ET

    def local(tag):
        return tag.rsplit('}', 1)[-1] if tag else ''

    items = []
    seen = set()

    def add(title, path, img):
        k = (path or '').split('?')[0].rstrip('/').lower()
        if not k or k in seen:
            return
        seen.add(k)
        items.append([title, path, 'p', '', img_compact(img, base) if img else '', '', '', ''])

    # Discover product sitemaps from the index (and robots).
    cand = [urljoin(base, '/sitemap.xml'), urljoin(base, '/sitemap_index.xml')]
    r = polite(s, urljoin(base, '/robots.txt'), rules, timeout=10) if allowed(rules, urljoin(base, '/robots.txt')) else None
    if r is not None and not isinstance(r, (str, Exception)) and getattr(r, 'status_code', 0) == 200:
        for line in (r.text or '').splitlines()[:200]:
            if line.lower().startswith('sitemap:'):
                cand.insert(0, line.split(':', 1)[1].strip())

    maps, seen_sm, queue = [], set(), list(dict.fromkeys(cand))
    while queue and len(maps) < 400:
        sm = queue.pop(0)
        if not sm or sm in seen_sm:
            continue
        seen_sm.add(sm)
        if not allowed(rules, sm):
            continue
        r = polite(s, sm, rules, timeout=20)
        if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
            continue
        content = getattr(r, 'content', None) or (r.text or '').encode()
        try:
            root = ET.fromstring(content)
        except Exception:
            continue
        tag = local(root.tag)
        if tag == 'sitemapindex':
            kids = []
            for el in root.iter():
                if local(el.tag) == 'loc' and el.text:
                    kids.append(html_lib.unescape(el.text.strip()))
            kids.sort(key=lambda x: (0 if re.search(r'sitemap_products|product', x, re.I) else 1))
            for k in kids:
                if re.search(r'sitemap_products|/products', k, re.I) and k not in seen_sm:
                    queue.append(k)
            continue
        # product urlset
        if not re.search(r'sitemap_products|product', sm, re.I) and maps:
            continue
        maps.append(sm)
        for el in root.iter():
            if local(el.tag) != 'url':
                continue
            loc, title, img = '', '', ''
            for child in list(el):
                name = local(child.tag)
                ns = (child.tag[1:].split('}', 1)[0] if child.tag.startswith('{') else '')
                if name == 'loc' and 'image' not in ns.lower() and child.text:
                    loc = html_lib.unescape(child.text.strip())
                if name == 'image' or 'sitemap-image' in ns.lower():
                    for sub in child.iter():
                        sn = local(sub.tag)
                        if sn == 'loc' and sub.text and not img:
                            img = html_lib.unescape(sub.text.strip())
                        if sn == 'title' and sub.text and not title:
                            title = html_lib.unescape(sub.text.strip())
                        if sn == 'caption' and sub.text and not title:
                            title = html_lib.unescape(sub.text.strip())
            if not loc or '/products/' not in loc.lower():
                continue
            path = rel(loc, base)
            if not path or path_skipped(path) or drop_catalog_row(path, '', 'p'):
                continue
            if not title:
                continue  # do not invent a name from the handle
            add(title[:110], path, img)
            if hit_cap(len(items), cap):
                return take(items, cap), 'shopify-sitemap', True
    return take(items, cap), 'shopify-sitemap', False


ADD_TO_CART_RE = re.compile(
    r'add[-_\s]?to[-_\s]?(?:cart|bag|basket)|data-add-to-cart|'
    r'name=["\']add[-_]?to[-_]?cart|form[^>]+action=["\'][^"\']*cart',
    re.I)

def unpriced_article_page(html: str) -> bool:
    """True for og:type article/blog pages with no price and no add-to-cart.

    Used after a page is fetched so a refresh cannot store a blog post as a
    product. A paid item (price or add-to-cart) on an article URL is kept.
    """
    if not html:
        return False
    soup = BeautifulSoup(html or '', 'html.parser')
    typ = ''
    for attr, key in (('property', 'og:type'), ('name', 'og:type')):
        m = soup.find('meta', attrs={attr: key})
        if m and m.get('content'):
            typ = m['content'].strip().lower()
            break
    if typ not in ('article', 'blog') and not typ.startswith('article:'):
        return False
    def og(*keys):
        for k in keys:
            m = soup.find('meta', attrs={'property': k}) or soup.find('meta', attrs={'name': k})
            if m and m.get('content'):
                return m['content'].strip()
        return ''
    price = og('product:price:amount', 'og:price:amount', 'product:price')
    n = dec(price)
    if n is not None and n > 0:
        return False
    if ADD_TO_CART_RE.search(html):
        return False
    return True


SITEMAP_PROBE_PAGES = 400
SITEMAP_PROBE_MAX_URLS = 5000


def _probe_items(s, base, rules, cap, polite, allowed, urls, add):
    cands, seen_p = [], set()
    for u in urls[:SITEMAP_PROBE_MAX_URLS]:
        if isinstance(u, (list, tuple)):
            u = u[0]
        if not isinstance(u, str) or not same_host(u, base):
            continue
        path = urlparse(u).path or '/'
        segs = [x for x in path.strip('/').split('/') if x]
        if len(segs) >= 2 and re.fullmatch(r'[a-z]{2}(-[a-z]{2})?', segs[0], re.I):
            segs = segs[1:]          # /fr/..., /nl/... language copies of the same product
            if segs:
                continue
        if len(segs) < 2 or is_asset_url(u) or path_skipped(path) or junk_product_path(path):
            continue
        k = path.rstrip('/').lower()
        if k in seen_p:
            continue
        seen_p.add(k)
        cands.append(u)
    # product slugs are long and deep; category pages are short, so read those last
    cands.sort(key=lambda x: (-len([y for y in urlparse(x).path.split('/') if y]),
                              -len((urlparse(x).path.rstrip('/').rsplit('/', 1) + [''])[1])))
    fetched = hits = 0
    dup = set()   # the same product under another language slug: same photo and price
    for u in cands:
        if fetched >= SITEMAP_PROBE_PAGES or hit_cap(hits, cap) or (fetched >= 60 and hits == 0):
            break
        if not allowed(rules, u):
            continue
        r = polite(s, u, rules, timeout=15)
        if r in ('host-budget', 'robots-delay'):
            break
        html = _ok_html(r)
        fetched += 1
        if not html or unpriced_article_page(html):
            continue
        row = None
        for it in parse_jsonld_products(html):
            if isinstance(it, dict) and str(it.get('@type') or '').lower() not in ('product', "['product']") and 'Product' not in str(it.get('@type')):
                continue
            if isinstance(it, dict) and not (it.get('url') or it.get('@id')):
                it = {**it, 'url': u}
            row = jsonld_item(it, base)
            if row:
                break
        if not row:
            md = parse_microdata_products(html, base)
            row = md[0] if md else None
        if not row and re.search(r'<meta[^>]+property=["\']og:type["\'][^>]+content=["\']product', html, re.I):
            row = parse_opengraph(html, base)
        if not row:
            continue
        row = list(row) + [''] * (9 - len(row))
        row[1] = rel(u, base)
        row[2] = 'p'
        row[0] = clean(html_lib.unescape(row[0] or ''))[:110]
        dk = (row[4], row[6]) if row[4] else None
        if dk and dk in dup:
            continue
        if dk:
            dup.add(dk)
        hits += 1
        add(row[:9])


# Product pages read per pass to price sitemap rows. Was 40: rows without a price are dropped, so a
# 188-product sitemap shop (MissPrint) showed only 40-80 products and needed 4+ days to fill up.
# 300 at the default 0.35 s politeness delay is ~2-4 min per shop; the per-shop time budget in
# refresh_products.py (--shop-budget) still caps it. BLS_SITEMAP_PRICE_PAGES overrides.
SITEMAP_PRICE_PAGES = int(os.environ.get('BLS_SITEMAP_PRICE_PAGES', '300'))


def sitemap_products(s, base, rules, cap, polite, allowed, existing=None, price_pages=None):
    if price_pages is None:
        price_pages = SITEMAP_PRICE_PAGES
    items = []
    seen = set()

    def add(row):
        path = row[1]
        k = (path or '').split('?')[0].rstrip('/').lower()
        if not k or k in seen:
            return
        if is_asset_url(path) or is_asset_url(k):
            return
        seen.add(k)
        items.append(row)

    existing_keys = set()
    if existing:
        for it in existing.get('items') or []:
            if not isinstance(it, list) or len(it) < 3:
                continue
            if it[2] not in ('p', 's'):
                continue
            row = list(it) + [''] * (8 - len(it))
            path = row[1] or ''
            if path_skipped(path) or drop_catalog_row(path, row[6] if len(row) > 6 else '', row[2]):
                continue
            add(row[:8])
            k = (path or '').split('?')[0].rstrip('/').lower()
            if k:
                existing_keys.add(k)
            if hit_cap(len(items), cap):
                break

    urls = []
    if allowed(rules, urljoin(base, '/sitemap.xml')) or allowed(rules, urljoin(base, '/robots.txt')):
        try:
            urls = crawl_sitemap(s, base) or []
        except Exception:
            urls = []

    # If robots listed product sitemaps, crawl.sitemap already fetched a subset.
    for u in urls:
        if hit_cap(len(items), cap):
            break
        if isinstance(u, (list, tuple)):
            u = u[0]
        if not isinstance(u, str):
            continue
        from_ps = is_product_sitemap(u)
        if not is_product_url(u, from_product_sitemap=from_ps):
            continue
        path = rel(u, base)
        if path_skipped(path) or junk_product_path(path) or path_skipped(urlparse(u).path):
            continue
        add(['', path, 's', '', '', '', '', ''])

    # Shape probe (2026-12-01, UK Fashion Shop / EasyWebshop): a sitemap whose product URLs match no
    # known product path (/<category>/<product>) gave an empty catalog. When the sitemap yields under
    # 20 product-looking URLs out of 30+, read up to SITEMAP_PROBE_PAGES deep same-host pages and keep ONLY pages
    # that describe themselves as a product (schema.org Product JSON-LD, microdata or og:type product).
    # Stops early when the first 20 pages show no product. Never adds an unverified URL.
    if len(items) < 20 and len(urls) >= 30:
        _probe_items(s, base, rules, cap, polite, allowed, urls, add)

    # Enrich a bounded number of pages with JSON-LD / microdata / OpenGraph
    priced = 0
    fetched = set()
    # Unpriced rows first, so each pass prices up to price_pages more of a big
    # sitemap catalog instead of re-reading the same first pages (MissPrint).
    for i in sorted(range(len(items)), key=lambda k: bool(items[k][6] if len(items[k]) > 6 else '')):
        row = items[i]
        if priced >= price_pages:
            break
        path = row[1]
        if not path:
            continue
        url = path if path.startswith('http') else urljoin(base, path)
        if not allowed(rules, url):
            continue
        r = polite(s, url, rules, timeout=15)
        html = _ok_html(r)
        if not html:
            continue
        fetched.add(i)
        if unpriced_article_page(html):
            continue
        got = False
        for it in parse_jsonld_products(html):
            if isinstance(it, dict) and not (it.get('url') or it.get('@id')):
                it = {**it, 'url': url}  # Product block without url: it describes this page
            parsed = jsonld_item(it, base)
            if not parsed:
                continue
            if parsed[6] and not row[6]:
                row[6], row[7] = parsed[6], parsed[7]
            if not row[0] and parsed[0]:
                row[0] = parsed[0]
            if not row[4] and parsed[4]:
                row[4] = parsed[4]
            if row[2] == 's' and row[0]:
                row[2] = 'p'
            got = True
            break
        if not got:
            md = parse_microdata_products(html, base)
            og = parse_opengraph(html, base)
            parsed = (md[0] if md else None) or og
            if parsed:
                if parsed[6] and not row[6]:
                    row[6], row[7] = parsed[6], parsed[7]
                if not row[0] and parsed[0]:
                    row[0] = parsed[0]
                if not row[4] and parsed[4]:
                    row[4] = parsed[4]
                if row[2] == 's' and row[0]:
                    row[2] = 'p'
                got = True
        if got and row[6]:
            priced += 1
        elif got:
            priced += 0  # title-only still useful; don't burn the price budget
    # After enrichment, keep a sitemap/HTML URL only when the page carried real
    # product data (a Product schema or og:type product with a name, plus a price).
    # Legal/info paths never count. New untitled/unpriced sitemap stubs are dropped,
    # including Presta-like slugs such as /911-disclosure. Existing named catalog
    # rows that we did not re-fetch are kept so a bounded enrich pass cannot wipe
    # a real catalog.
    kept = []
    for i, it in enumerate(items):
        path = it[1] or ''
        if not path or path_skipped(path) or drop_catalog_row(path, (it[6] if len(it) > 6 else '') or '', it[2] if len(it) > 2 else ''):
            continue
        name = (it[0] or '').strip()
        price = (it[6] if len(it) > 6 else '') or ''
        has_data = bool(name and str(price).strip())
        if has_data:
            kept.append(it)
            continue
        if i in fetched:
            # We opened the page and it did not yield a product name + price.
            continue
        key = path.split('?')[0].rstrip('/').lower()
        if name and key in existing_keys:
            kept.append(it)
    return take(kept, cap), 'sitemap'


def _listing_link(href, base):
    """Category / collection / OpenCart listing URLs (not product or account pages)."""
    u = urljoin(base, href or '')
    pu = urlparse(u)
    path = pu.path or '/'
    q = (pu.query or '').lower()
    if 'route=product/category' in q or 'route=product/bestseller' in q or 'route=product/special' in q or 'route=product/search' in q:
        return u
    if re.search(r'^/(novidades|ofertas)(?:-[a-z0-9-]+)?/?$', path, re.I):
        return u
    if re.search(r'^/(c|collections?|categor(?:y|ies)|product-category|shop|store|katalog|catalog)/[^/]+/?$', path, re.I):
        return u
    return ''


def _pagination_urls(html, page_url, base, max_page=12):
    """Consecutive ?page=N (or /page/N) links from the shop, capped so a broken last-page number is ignored."""
    soup = BeautifulSoup(html or '', 'html.parser')
    pages = set()
    path_style = False
    for a in soup.find_all('a', href=True):
        u = urljoin(page_url or base, a['href'])
        if not same_host(u, base):
            continue
        pu = urlparse(u)
        qs = parse_qs(pu.query)
        vals = qs.get('page') or []
        n = None
        if vals:
            try:
                n = int(vals[0])
            except (TypeError, ValueError):
                n = None
        if n is None:
            m = re.search(r'/page/(\d+)/?$', pu.path or '')
            if m:
                n = int(m.group(1))
                path_style = True
        if n is None:
            continue
        if 2 <= n <= max_page:
            pages.add(n)
    out = []
    for n in range(2, max_page + 1):
        if n not in pages and n > (max(pages) if pages else 1):
            break
        pu = urlparse(page_url)
        if path_style:
            path = re.sub(r'/page/\d+/?$', '', pu.path or '') or '/'
            path = path.rstrip('/') + f'/page/{n}'
            out.append(urlunparse((pu.scheme, pu.netloc, path, pu.params, pu.query, '')))
            continue
        qs = parse_qs(pu.query)
        qs['page'] = [str(n)]
        # keep a shop-provided limit (OpenCart limit=100) but drop sort
        qs.pop('sort', None)
        query = urlencode(qs, doseq=True)
        out.append(urlunparse((pu.scheme, pu.netloc, pu.path, pu.params, query, '')))
    return out



# Product pages read per pass to fill HTML-crawl prices. Was a fixed 80 in a stable order, so a shop
# whose first 80 unpriced pages carry no structured price never progressed (Konzum 15 of 1,215 priced,
# Newegg 0 of 1,206). Now 250 plain-HTTP pages (80 through the WAF browser), and rows of equal priority
# rotate daily so every pass tries different pages. Never invents a price: a page without a structured
# price leaves the row unpriced.
HTML_PRICE_PAGES = int(os.environ.get('BLS_HTML_PRICE_PAGES', '250'))


def enrich_listing_prices(s, base, rules, items, polite, allowed, get_html=None, limit=None):
    """Replace listing-card prices with the product page's own structured price.

    HTML listing cards can pick a nearby accessory, a finance threshold, or a
    bare number (Prusa Pro HT90 was stored as 90 EUR instead of 11490 from
    JSON-LD). When the product page itself publishes JSON-LD, microdata or
    OpenGraph, that value wins. If no structured price is found, the card
    price is left unchanged.
    """
    def grab(url, timeout=15):
        if get_html:
            return get_html(url) or ''
        r = polite(s, url, rules, timeout=timeout)
        return _ok_html(r)

    def priority(row):
        if not isinstance(row, list) or len(row) < 8:
            return 0
        price, cur, path = row[6], row[7], row[1] or ''
        n = dec(price) if price else None
        score = 0
        if n is None:
            score += 20
        if price and not cur:
            score += 30
        # listing-card leftovers like Prusa HT90 at 90 instead of 11490
        if n is not None and 0 < n < 200 and '/product' in path:
            score += 10
        return score

    if limit is None:
        limit = 80 if get_html else HTML_PRICE_PAGES
    import zlib
    _day = str(int(time.time() // 86400))
    ordered = sorted((row for row in items if isinstance(row, list) and len(row) >= 2),
                     key=lambda r: (priority(r), zlib.crc32((_day + str(r[1] or '')).encode())), reverse=True)
    enriched = 0
    for row in ordered:
        if enriched >= limit:
            break
        if not isinstance(row, list) or len(row) < 8:
            continue
        path = row[1] or ''
        if not path or path_skipped(path):
            continue
        url = path if path.startswith('http') else urljoin(base, path)
        if not is_product_url(url) or not allowed(rules, url):
            continue
        html = grab(url)
        if not html:
            continue
        parsed = None
        for it in parse_jsonld_products(html):
            cand = jsonld_item(it, base)
            if cand and cand[6]:
                parsed = cand
                break
            if cand and not parsed:
                parsed = cand
        if not (parsed and parsed[6]):
            md = parse_microdata_products(html, base)
            og = parse_opengraph(html, base)
            parsed = (next((r for r in (md or []) if r and r[6]), None)
                      or ((md or [None])[0] if md else None) or og)
        if not parsed:
            continue
        # Only use a structured price when it is for THIS product. Category,
        # case-study and marketing pages often include someone else's Product
        # JSON-LD (a landing page for the XL+ briefly picked up a €43.99
        # accessory). If the offer has a URL/path, it must match this row.
        item_path = (path or '').split('?')[0].rstrip('/').lower()
        offer_path = (parsed[1] or '').split('?')[0].rstrip('/').lower()
        def _same(a, b):
            if not a or not b:
                return False
            return a == b or a.endswith(b) or b.endswith(a)
        if offer_path and not _same(item_path, offer_path):
            continue
        # No offer URL: only trust the price on a real product path, not /p/ or case studies.
        if not offer_path and not (
            '/product/' in item_path or '/products/' in item_path or '/produkt/' in item_path
        ):
            continue
        changed = False
        if parsed[6]:
            n = dec(parsed[6])
            if n is not None and n > 0:
                row[6] = format_price(n)
                if parsed[7]:
                    row[7] = parsed[7]
                changed = True
        if parsed[0] and (not row[0] or not ok_title(row[0])):
            row[0] = parsed[0]
            changed = True
        if parsed[4] and not row[4]:
            row[4] = parsed[4]
            changed = True
        if parsed[7] and not row[7]:
            row[7] = parsed[7]
            changed = True
        if changed:
            enriched += 1
    return enriched


def html_listing(s, base, rules, cap, polite, allowed, html_home='', get_html=None, existing_n=0, deadline=None):
    """Homepage (and a few listing URLs) via JSON-LD / microdata / OG / product cards."""
    items, currency = [], ''
    seen = set()

    def grab(url, timeout=20):
        if get_html:
            return get_html(url) or ''
        r = polite(s, url, rules, timeout=timeout)
        return _ok_html(r)

    def merge(rows, page_currency=''):
        nonlocal currency
        if page_currency and not currency:
            currency = page_currency
        added = 0
        for row in rows:
            k = (row[1] or '').split('?')[0].rstrip('/').lower()
            if not k or k in seen:
                continue
            if drop_catalog_row(row[1] or '', row[6] if len(row) > 6 else '', row[2] if len(row) > 2 else ''):
                continue
            seen.add(k)
            if row[7] and not currency:
                currency = row[7]
            if currency and not row[7]:
                row[7] = currency
            items.append(row)
            added += 1
        return added

    def ingest(html, page_url=''):
        if not html:
            return 0
        page_cur = currency_from_html(html)
        n = 0
        n += merge(products_from_html_markup(html, base), page_cur)
        n += merge(parse_html_cards(html, base, cap), page_cur)
        return n

    pages = []  # (url, html)
    fetched = set()

    def add_page(url, html=None, timeout=20):
        url = urljoin(base, url)
        key = url.split('#')[0]
        if key in fetched:
            return ''
        if not allowed(rules, url):
            return ''
        fetched.add(key)
        if html is None:
            html = grab(url, timeout=timeout)
        if html:
            pages.append((url, html))
        return html or ''

    is_opencart = bool(html_home and re.search(
        r'route=product/|item-product|catalog/view/theme', html_home, re.I))
    # Budgets scale with cap so a large shop can be filled on the full pass.
    # cap<=0 (no cap): generous listing follow so OpenCart/HTML catalogs can complete.
    # Small shops still stop early once ingest sees no new items.
    if not cap or int(cap) <= 0:
        extra_limit = 800 if is_opencart else 200
        page_budget = 800 if is_opencart else 300
        pag_max = 400 if is_opencart else 200
    else:
        extra_limit = 100 if is_opencart else max(16, min(40, int(cap) // 20 + 8))
        page_budget = 140 if is_opencart else max(24, min(60, extra_limit + 16))
        pag_max = 80 if is_opencart else max(12, min(40, (int(cap) + 19) // 20))
    # Already-filled HTML catalogs: nightly full pass only looks for new
    # arrivals. A 800-page WAF-browser crawl of one shop would threaten the
    # 4h full-pass timeout.
    if (existing_n or 0) >= 2000:
        extra_limit = 80 if is_opencart else 40
        page_budget = 80 if is_opencart else 50
        pag_max = 40 if is_opencart else 24
    truncated = False

    def time_up():
        return deadline is not None and time.monotonic() >= deadline

    def oc_limit(url):
        """Ask OpenCart for more products per listing page (fewer requests)."""
        if not is_opencart:
            return url
        pu = urlparse(url)
        qs = parse_qs(pu.query)
        route = (qs.get('route') or [''])[0]
        if 'product/' in route and 'limit' not in qs:
            qs['limit'] = ['100']
            return urlunparse((pu.scheme, pu.netloc, pu.path, pu.params, urlencode(qs, doseq=True), ''))
        return url

    if html_home:
        add_page(urljoin(base, '/'), html=html_home)
    for path in SHOP_LISTING_PATHS:
        if path in ('/', '') and html_home:
            continue
        add_page(urljoin(base, path))
        if len(pages) >= 6:
            break

    # OpenCart seeds: search-all and well-known listing paths first (fewer pages than every category).
    if is_opencart:
        for path in (
            '/index.php?route=product/search&search=&limit=100',
            '/novidades',
            '/ofertas-alecosta',
            '/index.php?route=product/bestseller&limit=100',
            '/index.php?route=product/special&limit=100',
        ):
            add_page(oc_limit(urljoin(base, path)), timeout=25)

    def collect_listing_links(html):
        found = []
        soup = BeautifulSoup(html or '', 'html.parser')
        for a in soup.find_all('a', href=True):
            u = _listing_link(a['href'], base)
            if u:
                found.append(oc_limit(u))
        return found

    # Ingest seeds first so a complete search/listing page can fill the cap
    # without fetching every category.
    extra = []
    seen_extra = set()
    def queue_listings_from(html):
        for u in collect_listing_links(html):
            k = u.split('#')[0]
            if k in seen_extra or k in fetched:
                continue
            seen_extra.add(k)
            extra.append(u)
            if len(extra) >= extra_limit:
                break

    scanned = 0
    while scanned < len(pages) and under_cap(len(items), cap):
        if time_up():
            truncated = True
            break
        url, html = pages[scanned]
        scanned += 1
        ingest(html, url)
        queue_listings_from(html)

    if hit_cap(len(items), cap):
        enrich_listing_prices(s, base, rules, items, polite, allowed, get_html=get_html)
        drop_prices_without_currency(items)
        return take(items, cap), currency, 'html' if items else '', True

    # more category pages only while the catalog is still short of the cap
    for u in list(extra):
        if hit_cap(len(items), cap) or time_up():
            if time_up():
                truncated = True
            break
        if len(pages) >= page_budget:
            truncated = True
            break
        html = add_page(u, timeout=20)
        if html:
            ingest(html, u)
            queue_listings_from(html)

    # parse + follow a bounded number of pagination pages while we still need items
    # (re-walk from the start so pagination of seed pages is included)
    scanned = 0
    while scanned < len(pages) and under_cap(len(items), cap):
        if time_up():
            truncated = True
            break
        url, html = pages[scanned]
        scanned += 1
        ingest(html, url)
        if hit_cap(len(items), cap):
            truncated = True
            break
        queue_listings_from(html)
        while extra and len(pages) < page_budget and under_cap(len(items), cap) and not time_up():
            u = extra.pop(0)
            if add_page(u, timeout=20):
                break
        for pu in _pagination_urls(html, url, base, max_page=pag_max):
            if hit_cap(len(items), cap) or time_up():
                truncated = True
                break
            if len(pages) >= page_budget:
                truncated = True
                break
            more = add_page(oc_limit(pu), timeout=20)
            if more:
                added = ingest(more, pu)
                if not added:
                    break

    if hit_cap(len(items), cap) or (len(pages) >= page_budget and extra) or time_up():
        truncated = True
    enrich_listing_prices(s, base, rules, items, polite, allowed, get_html=get_html)
    drop_prices_without_currency(items)
    return take(items, cap), currency, 'html' if items else '', truncated


def detect_platform(html: str, headers=None, url: str = '') -> str:
    """Best-effort platform label for the audit (not used to invent products)."""
    low = (html or '').lower()
    hdr = ''
    if headers:
        try:
            hdr = ' '.join(f'{k}:{v}' for k, v in headers.items()).lower()
        except Exception:
            hdr = str(headers).lower()
    blob = low + ' ' + hdr + ' ' + (url or '').lower()
    if 'orderla.co' in blob or 'orderla' in blob:
        return 'orderla'
    try:
        from shopware import is_shopware
        if is_shopware(html, headers):
            return 'shopware'
    except Exception:
        pass
    if 'cdn.shopify.com' in blob or 'myshopify.com' in blob or 'x-shopify' in blob or 'shopify.theme' in (html or '').lower():
        return 'shopify'
    if 'cdn.myshoptet.com' in blob or 'shoptet.' in blob:
        return 'shoptet'
    if 'woocommerce' in blob or '/wp-json/wc/' in blob:
        return 'woocommerce'
    if 'wp-content' in blob or 'wordpress' in blob:
        return 'wordpress'
    if 'prestashop' in blob or 'presta-shop' in blob:
        return 'prestashop'
    if 'mage/cookies' in blob or 'mage-init' in blob or '/static/version' in blob or 'magento' in blob:
        return 'magento'
    if 'wix.com' in blob or 'wixstatic.com' in blob or 'x-wix-' in blob:
        return 'wix'
    if 'squarespace' in blob or 'static.squarespace' in blob:
        return 'squarespace'
    if 'ecwid.com' in blob or 'x-ecwid' in blob:
        return 'ecwid'
    if 'bigcommerce.com' in blob or 'cdn.bc0' in blob or 'bigcommerce' in blob:
        return 'bigcommerce'
    if 'myshopify' in blob:
        return 'shopify'
    if 'index.php?route=product' in blob or 'catalog/view/theme' in blob or 'addtocart(' in low:
        return 'opencart'
    try:
        from vinoshipper import is_vinoshipper_html
        if is_vinoshipper_html(html or ''):
            return 'vinoshipper'
    except Exception:
        if 'vinoshipper.com' in blob or 'vinoshipper.init' in low:
            return 'vinoshipper'
    return ''



def public_products_json(s, base, rules, cap, polite, allowed):
    """Use a shop's own public /api/products list when it is clearly a product catalog.
    Prices are stored only when a fiat amount + currency are present. Sats-only prices
    are left blank rather than inventing a fiat figure. Stock only from shop fields.
    """
    url = urljoin(base, '/api/products')
    if not allowed(rules, url):
        return [], '', ''
    r = polite(s, url, rules, accept_json=True, timeout=20)
    if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
        return [], '', ''
    try:
        data = r.json()
    except Exception:
        return [], '', ''
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        return [], '', ''
    # must look like a product list, not an arbitrary endpoint
    sample = data[0]
    if not (sample.get('title') or sample.get('name')):
        return [], '', ''
    if not any(k in sample for k in ('id', 'slug', 'handle', 'url', 'permalink', 'path')):
        return [], '', ''
    items, currency = [], ''
    for p in data:
        if not isinstance(p, dict) or p.get('hidden'):
            continue
        title = clean(p.get('title') or p.get('name') or '')[:110]
        if not title or not ok_title(title):
            continue
        pid = str(p.get('id') or p.get('slug') or p.get('handle') or '').strip()
        path = p.get('url') or p.get('permalink') or p.get('path') or ''
        if path:
            path = rel(path, base)
        elif pid:
            path = '/product/' + pid
        else:
            continue
        img = p.get('mainImageThumbUrl') or p.get('mainImageUrl') or p.get('image') or p.get('thumbnail') or ''
        if isinstance(img, dict):
            img = img.get('src') or img.get('url') or ''
        img = img_ok(absolutize(str(img), base)) if img else ''
        price, cur = '', ''
        if p.get('price') not in (None, '') and (p.get('currency') or p.get('priceCurrency')):
            n = dec(p.get('price'))
            cur = currency_of(str(p.get('currency') or p.get('priceCurrency')))
            if n is not None and n > 0 and cur:
                price, currency = format_price(n), cur or currency
        # sats-only (priceSats) is not a fiat price — leave blank
        status = str(p.get('artworkStatus') or p.get('status') or p.get('availability') or '').lower()
        stock = ''
        if status in ('for_sale', 'available', 'in_stock', 'instock') or p.get('available') is True:
            if status not in ('sold', 'gifted', 'out_of_stock', 'outofstock'):
                stock = 'in'
        if status in ('sold', 'gifted', 'personal_collection', 'out_of_stock', 'outofstock', 'unavailable') or p.get('available') is False:
            stock = 'out'
        extra = clean(p.get('subtitle') or p.get('vendor') or '')[:80]
        items.append([title, path, 'p', extra, img, '', price, cur or currency, stock])
        if hit_cap(len(items), cap):
            break
    if not items:
        return [], '', ''
    if currency:
        for it in items:
            if not it[7]:
                it[7] = currency
    return items, currency, 'html'


def collect_fallbacks(s, base, rules, cap, polite, allowed, rel_fn, existing=None, woo_price=None, pin_shopify=None, shop_id=None):
    """Run platform APIs then sitemap + HTML listing. Returns (items, currency, src)."""
    home = urljoin(base, '/')
    html_home = ''
    r_home = None
    waf = False
    if allowed(rules, home):
        r_home = polite(s, home, rules, timeout=20)
        html_home = _ok_html(r_home)
        if r_home is not None and not isinstance(r_home, (str, Exception)):
            try:
                from waf_browser import is_challenge
                waf = is_challenge(r_home.text or '', r_home.status_code)
            except Exception:
                waf = False
            if not html_home and r_home.status_code in (202, 401, 403):
                waf = True
    if shop_id:
        try:
            from waf_browser import load_waf_shop_ids
            if shop_id in load_waf_shop_ids():
                waf = True
        except Exception:
            pass
    headers = None
    if r_home is not None and not isinstance(r_home, (str, Exception)):
        headers = getattr(r_home, 'headers', None)
    platform = detect_platform(html_home, headers, base)
    if not platform and r_home is not None and not isinstance(r_home, (str, Exception)):
        platform = detect_platform(r_home.text or '', headers, base)

    def run_shopify():
        return shopify_alt(s, base, rules, cap, polite, allowed, pin=pin_shopify, html_home=html_home)

    def run_woo():
        if woo_price is None:
            return [], '', ''
        return woo_alt(s, base, rules, cap, polite, allowed, rel_fn, woo_price)

    def _tri(result):
        if isinstance(result, (list, tuple)) and len(result) == 4:
            return result
        if isinstance(result, (list, tuple)) and len(result) == 3:
            items_, currency_, src_ = result
            return items_, currency_, src_, hit_cap(len(items_ or []), cap)
        if isinstance(result, (list, tuple)) and len(result) == 2:
            items_, src_ = result
            currency_ = next((it[7] for it in items_ or [] if len(it) > 7 and it[7]), '')
            return items_, currency_, src_, hit_cap(len(items_ or []), cap)
        return [], '', '', False

    existing_n = len((existing or {}).get('items') or [])
    # First fill of a large OpenCart/WAF shop may need tens of minutes;
    # later nightly passes stay short so the 4h full pass cannot stall.
    html_secs = 10 * 60 if existing_n >= 2000 else 45 * 60
    html_deadline = time.monotonic() + html_secs

    def run_html():
        return _tri(html_listing(s, base, rules, cap, polite, allowed, html_home=html_home,
                                 existing_n=existing_n, deadline=html_deadline))

    def run_json_api():
        return _tri(public_products_json(s, base, rules, cap, polite, allowed))

    def run_browser():
        try:
            from waf_browser import BrowserSession
        except Exception:
            return [], '', '', False
        sess = BrowserSession()
        if not sess.start():
            return [], '', '', False
        try:
            home_html = sess.get(home) or html_home
            if not home_html:
                return [], '', '', False
            return _tri(html_listing(
                s, base, rules, cap, polite, allowed,
                html_home=home_html, get_html=sess.get,
                existing_n=existing_n, deadline=html_deadline,
            ))
        finally:
            sess.close()

    def run_sitemap():
        items, src = sitemap_products(s, base, rules, cap, polite, allowed, existing=existing)
        currency = next((it[7] for it in items if len(it) > 7 and it[7]), '')
        return items, currency, src or 'sitemap', hit_cap(len(items), cap)

    def run_shopware():
        from shopware import shopware
        return _tri(shopware(s, base, rules, cap, polite, allowed,
                             log=lambda m: print('  ' + m, flush=True)))

    def run_shoptet():
        # Shoptet (CZ/SK): sitemap + og product:price microdata (shop_adapters.shoptet). Only when the
        # homepage is Shoptet: it reads every sitemap URL, so it is not a generic last resort.
        from shop_adapters import shoptet as _shoptet
        return _tri(_shoptet(s, base, rules, polite, allowed, log=lambda m: print('  ' + m, flush=True)))

    def run_vinoshipper():
        from vinoshipper import vinoshipper as _vinoshipper
        return _tri(_vinoshipper(s, base, rules, cap, polite, allowed, html_home=html_home))

    api_map = {
        'bigcommerce': lambda: bigcommerce(s, base, rules, cap, polite, allowed),
        'magento': lambda: magento(s, base, rules, cap, polite, allowed),
        'wix': lambda: wix(s, base, rules, cap, polite, allowed),
        'squarespace': lambda: squarespace(s, base, rules, cap, polite, allowed),
        'ecwid': lambda: ecwid(s, base, rules, cap, polite, allowed, html=html_home),
        'vinoshipper': run_vinoshipper,
    }

    # Order: detected platform API, then HTML (custom shops like Orderla), then sitemap,
    # then the remaining public APIs if still empty.
    steps = []
    if platform == 'shopify':
        steps.append(run_shopify)
    elif platform == 'shopware':
        # Shopware 6/5: shop's own sitemap + product-page microdata (shopware.py)
        steps.append(run_shopware)
    elif platform == 'shoptet':
        steps.append(run_shoptet)
    elif platform in ('woocommerce', 'wordpress'):
        steps.append(run_woo)
    elif platform in api_map:
        steps.append(api_map[platform])
    if waf:
        steps.extend([run_json_api, run_browser, run_html, run_sitemap])
    else:
        steps.extend([run_html, run_sitemap])
    if platform != 'shopify':
        # myshopify domain sometimes only appears in HTML of a custom storefront
        if html_home and '.myshopify.com' in html_home:
            steps.insert(0, run_shopify)
    for name, fn in api_map.items():
        if name != platform:
            steps.append(fn)

    last_src = ''
    for fn in steps:
        try:
            result = fn()
        except Exception:
            result = [], '', '', False
        if isinstance(result, (list, tuple)) and len(result) == 4:
            items, currency, src, truncated = result
        elif isinstance(result, (list, tuple)) and len(result) == 3:
            items, currency, src = result
            truncated = hit_cap(len(items or []), cap)
        else:
            items, currency, src, truncated = [], '', '', False
        last_src = src or last_src
        if items:
            drop_prices_without_currency(items)
            if not currency:
                currency = next((it[7] for it in items if len(it) > 7 and it[7]), '')
            return items, currency, src or last_src, bool(truncated)
    return [], '', last_src or 'none', False
