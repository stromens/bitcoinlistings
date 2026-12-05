#!/usr/bin/env python3
"""Crawl gift-card catalogs from confirmed bitcoinlisting shops.

Zero AI, no paid APIs. Public pages, sitemaps, Shopify/Woo JSON, and public
JSON endpoints the shops themselves use. Respects robots.txt (User-agent: *)
and Crawl-delay (default 0.35s, same cap as refresh_products.py).

Writes data/giftcards.json:
  - shops: each gift-card shop, payment badge, estimated and actual counts
  - cards: one record per shop offering (brand + country + shop)
  - brands: deduplicated by brand+country, with every shop that sells it

Safe to call from tools/daily_product_refresh.sh (after refresh_products.py,
before build_index.py) but is not wired in yet.

Usage:
  python3 tools/crawl_giftcards.py
  python3 tools/crawl_giftcards.py --only coinsbee,cryptorefills
  python3 tools/crawl_giftcards.py --skip coinsbee
"""
from __future__ import annotations

import _paths  # noqa: E402
import argparse
import html
import json
import os
import re
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse, unquote, urlencode, urlunparse

from curl_cffi import requests as cr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stock as stocklib
from crawl import get as crawl_get
from refresh_products import (
    DEFAULT_DELAY,
    MAX_CRAWL_DELAY,
    allowed,
    load_robots,
    origin,
    polite,
)

B = Path(_paths.ROOT_S)
OUT = B / 'data' / 'giftcards.json'
REPORT = B / 'logs' / 'giftcards-crawl-report.json'
LOCK = Path('/tmp/bls/giftcards_crawl.lock')
CACHE = B / 'data' / 'giftcards-cache'
CACHE.mkdir(parents=True, exist_ok=True)

# Category labels the Gift cards tab should filter on.
CATEGORIES = (
    'Shopping',
    'Food & Dining',
    'Gaming',
    'Entertainment & Streaming',
    'Travel',
    'Mobile top-up',
    'Fashion',
    'Electronics',
    'Home',
    'Other',
)

# Lowercased source words / slugs -> our category. First match in CATEGORY_RULES wins
# only when we call categorize(); more specific rules come first.
CATEGORY_RULES = [
    (r'\b(mobile[-_ ]?top[-_ ]?up|top[-_ ]?up|recharge|airtime|prepaid phone|phone credit)\b', 'Mobile top-up'),
    (r'\b(esim|e-sim|mobile data)\b', 'Mobile top-up'),
    (r'\b(game|gaming|games|playstation|xbox|nintendo|steam|roblox|fortnite|valorant|riot|blizzard|razer|pubg|twitch)\b', 'Gaming'),
    (r'\b(stream|streaming|netflix|hulu|disney|spotify|music|audiobook|entertainment|movie|cinema|theater|theatre)\b', 'Entertainment & Streaming'),
    (r'\b(travel|flight|flights|airline|hotel|hotels|stays|airbnb|train|booking)\b', 'Travel'),
    (r'\b(food|dining|restaurant|restaurants|grocery|groceries|groceries|eats|doordash|uber eats|starbucks|pizza)\b', 'Food & Dining'),
    (r'\b(fashion|apparel|clothing|clothes|shoes|sneaker|luxury|jewellery|jewelry)\b', 'Fashion'),
    (r'\b(electronic|electronics|best buy|media markt|iphone|ipad|macbook)\b', 'Electronics'),
    (r'\b(home|garden|furnishing|furniture|ikea|home depot)\b', 'Home'),
    (r'\b(e-?commerce|retail|shopping|marketplace|amazon|ebay|walmart|target)\b', 'Shopping'),
    (r'\b(sephora|ulta|lush|rituals|douglas|notino|loccitane|l.occitane|body shop|bath and body|gymshark|nike|adidas|asics|puma|uniqlo|zara|h and m|shein|foot locker|new balance|under armour)\b', 'Fashion'),
    (r'\b(expedia|airbnb|booking.com|uber(?! eats)|lyft)\b', 'Travel'),
    (r'\b(netease|net ease)\b', 'Gaming'),
    (r'\b(cashtocode|flexepin|bitsa|bitcard|neosurf|paysafe|rewarble|cashlib|ecovoucher|toneo|azteco|icash)\b', 'Shopping'),
    # Games / platforms whose names do not contain the word "game"
    (r'\b(dlc|dlcs|game pass|battle pass|ultimate team|origin pc|ea fc|ea access|ea sports|ubisoft|ncsoft|eneba|garena)\b', 'Gaming'),
    (r'\b(clash of clans|clash royale|free fire|forza horizon|dead cells|monster hunter|rainbow six|crusader kings|age of empires|apex legends|among the sleep|7 days to die|simcity|total war|overcooked|disgaea|hellblade|gauntlet|mini metro|arena breakout|archeage|mutazione|pony island|windforge|rescue team|forbidden clicker|ludo club|black future|vambrace|sniper elite)\b', 'Gaming'),
    (r'\b(car rental|car hire|accommodation|experiences)\b', 'Travel'),
    (r'\b(reddit gold|reddit premium)\b', 'Entertainment & Streaming'),
    (r'\b(webmoney|uquid|higift)\b', 'Shopping'),
]

# Shop-native category slugs.
NATIVE_CAT = {
    # Cryptorefills
    'food': 'Food & Dining', 'groceries': 'Food & Dining',
    'games': 'Gaming',
    'streaming': 'Entertainment & Streaming', 'entertainment': 'Entertainment & Streaming',
    'travel_flights': 'Travel', 'travel': 'Travel',
    'apparel_clothing': 'Fashion', 'fashion': 'Fashion',
    'electronics': 'Electronics',
    'home': 'Home',
    'e-commerce': 'Shopping', 'retail': 'Shopping', 'ecommerce': 'Shopping',
    'e-money': 'Other', 'emoney': 'Other',
    'sports_fitness': 'Other', 'health_beauty': 'Other',
    'charity_donations': 'Other', 'books_learning': 'Other',
    'other_products': 'Other',
    # SpendCrypto
    'gaming': 'Gaming', 'streaming': 'Entertainment & Streaming',
    'entertainment': 'Entertainment & Streaming',
    'food': 'Food & Dining', 'grocery': 'Food & Dining', 'beverages': 'Food & Dining',
    'quick-commerce': 'Food & Dining',
    'travel': 'Travel', 'hotels-and-stays': 'Travel', 'esim': 'Mobile top-up',
    'fashion': 'Fashion', 'electronics': 'Electronics',
    'furnishing': 'Home', 'retail': 'Shopping', 'ecommerce': 'Shopping',
    'gifts': 'Shopping', 'services': 'Other', 'wellness': 'Other',
    'pharmacy': 'Other', 'jewellery': 'Fashion', 'sporting': 'Other',
    'pets': 'Other', 'automotive': 'Other', 'accessories': 'Fashion',
    'charity': 'Other', 'education': 'Other',
    # CoinsBee
    'mobile-top-ups': 'Mobile top-up', 'mobile-recharge': 'Mobile top-up',
    'esim': 'Mobile top-up', 'games': 'Gaming',
    'entertainment': 'Entertainment & Streaming',
    'e-commerce': 'Shopping', 'clothing': 'Fashion',
    'foods-and-restaurants': 'Food & Dining',
    'electronics': 'Electronics', 'home-and-garden': 'Home',
    'travel': 'Travel', 'cars-fuel-mobility': 'Travel',
    'health-spa-beauty': 'Other', 'kids-family': 'Other',
    'pets-animals': 'Other', 'sports-outdoors': 'Other',
    'education-books': 'Other', 'privacy-security': 'Other',
    'dating-social': 'Other', 'crypto': 'Other', 'charity': 'Other',
    # Bitrefill
    'payment-cards': 'Shopping', 'online-marketplaces': 'Shopping',
    'department-stores': 'Shopping', 'apparel': 'Fashion',
    'refill': 'Mobile top-up', 'pin': 'Mobile top-up',
    'transportation': 'Travel', 'gasoline': 'Travel',
    'sports-n-outdoors': 'Other', 'health-beauty': 'Other',
    'multi-brand': 'Shopping', 'bundles': 'Other', 'ai': 'Other',
    'gifts': 'Shopping', 'food-delivery': 'Food & Dining',
}

# Well-known brand names whose shop category was "Other" but the brand itself
# clearly belongs in one of our fixed categories.
BRAND_CAT = {
    'sephora': 'Fashion', 'ulta': 'Fashion', 'rituals': 'Fashion',
    'the body shop': 'Fashion', 'lush': 'Fashion', 'douglas': 'Fashion',
    'l occitane en provence': 'Fashion', 'loccitane': 'Fashion',
    'bath and body works': 'Fashion', 'gymshark': 'Fashion',
    'nike': 'Fashion', 'adidas': 'Fashion', 'asics': 'Fashion',
    'new balance': 'Fashion', 'puma': 'Fashion', 'under armour': 'Fashion',
    'zara': 'Fashion', 'h and m': 'Fashion', 'uniqlo': 'Fashion',
    'shein': 'Fashion', 'foot locker': 'Fashion', 'mac cosmetics': 'Fashion',
    'kiko': 'Fashion', 'yves rocher': 'Fashion', 'notino': 'Fashion',
    'abdul samad al qurashi': 'Fashion',
    'cashtocode': 'Shopping', 'flexepin': 'Shopping', 'bitsa': 'Shopping',
    'bitcard': 'Shopping', 'neosurf': 'Shopping', 'cawa': 'Shopping',
    'toneo first': 'Shopping', 'ecovoucher': 'Shopping',
    'kingdom cash': 'Shopping', 'crypto voucher': 'Shopping',
    'gift me crypto': 'Shopping', 'azteco': 'Shopping', 'icash one': 'Shopping',
    'rewarble': 'Shopping', 'paysafe': 'Shopping', 'paypal': 'Shopping',
    'cashlib': 'Shopping',
    'netease': 'Gaming',
    'tod tv': 'Entertainment & Streaming',
    'global auto card powered by expedia': 'Travel',
    'expedia': 'Travel',
    'eneba': 'Gaming', 'eneba gift card': 'Gaming', 'eneba gift card mxn': 'Gaming',
    'free fire': 'Gaming', 'clash of clans': 'Gaming', 'clash royale': 'Gaming',
    'apex legends coins origin pc': 'Gaming', 'forza horizon 4': 'Gaming',
    'dead cells': 'Gaming', 'monster hunter world': 'Gaming',
    '7 days to die': 'Gaming', 'ncsoft': 'Gaming',
    'car rental': 'Travel', 'accommodation': 'Travel', 'experiences': 'Travel',
    'bus': 'Travel',
    'reddit gold': 'Entertainment & Streaming',
    'webmoney wme': 'Shopping', 'uquid gift card': 'Shopping', 'higift': 'Shopping',
}

GIFT_TITLE_RE = re.compile(
    r'gift ?card|e-?gift|giftcard|gutschein|voucher|cadeaukaart|carte cadeau|tarjeta regalo',
    re.I,
)
TEST_TITLE_RE = re.compile(r'\b(test gift card|another test gift card)\b', re.I)


def now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def stockholm_now():
    # box clock is Europe/Stockholm
    return datetime.now().strftime('%Y-%m-%dT%H:%M:%S%z')


# -------------------- countries --------------------
def load_country_maps():
    names, by_code = {}, {}
    p = B / 'data' / 'countries_all.json'
    if p.exists():
        for row in json.load(open(p)):
            code = (row.get('code') or '').upper()
            name = row.get('name') or ''
            if code and name:
                names[code] = name
                by_code[name.lower()] = code
    # common extras the directory list may miss
    extras = {
        'UK': 'United Kingdom', 'GB': 'United Kingdom', 'US': 'United States',
        'AE': 'United Arab Emirates', 'KR': 'South Korea', 'RU': 'Russia',
        'TW': 'Taiwan', 'HK': 'Hong Kong', 'CZ': 'Czech Republic',
        'XK': 'Kosovo',
    }
    for c, n in extras.items():
        names.setdefault(c, n)
        by_code.setdefault(n.lower(), c)
    by_code['united kingdom'] = 'GB'
    by_code['great britain'] = 'GB'
    names['GB'] = 'United Kingdom'
    names['UK'] = 'United Kingdom'
    return names, by_code


COUNTRY_NAME, COUNTRY_CODE = load_country_maps()


def country_display(code=None, name=None):
    if code:
        c = str(code).upper()
        if c in ('UK',):
            c = 'GB'
        return COUNTRY_NAME.get(c) or name or c
    if name:
        return name
    return ''


def country_code(code=None, name=None):
    if code:
        c = str(code).upper()
        return 'GB' if c == 'UK' else c
    if name:
        return COUNTRY_CODE.get(name.strip().lower(), '')
    return ''


def country_slug(name: str) -> str:
    s = unicodedata.normalize('NFKD', name or '')
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')


# -------------------- categorize / brands --------------------
def categorize(*parts: str, fallback='Other') -> str:
    blob = ' '.join(p for p in parts if p).strip()
    if not blob:
        return fallback
    # Exact brand matches win over loose keyword rules.
    nb = re.sub(r'[^a-z0-9]+', ' ', blob.lower())
    nb = re.sub(r'\s+', ' ', nb).strip()
    if nb in BRAND_CAT:
        return BRAND_CAT[nb]
    # also try the first hyphen-free name token sequence without category slugs
    for raw in parts:
        keyb = re.sub(r'[^a-z0-9]+', ' ', (raw or '').lower())
        keyb = re.sub(r'\s+', ' ', keyb).strip()
        if keyb in BRAND_CAT:
            return BRAND_CAT[keyb]
    key = re.sub(r'[^a-z0-9]+', '_', blob.lower()).strip('_')
    if key in NATIVE_CAT:
        return NATIVE_CAT[key]
    # try each token / original slug
    for raw in blob.lower().replace('&', ' ').replace('/', ' ').split():
        k = raw.strip()
        if k in NATIVE_CAT:
            return NATIVE_CAT[k]
    text = ' ' + re.sub(r'[^a-z0-9]+', ' ', blob.lower()) + ' '
    for rx, lab in CATEGORY_RULES:
        if re.search(rx, text, re.I):
            return lab
    return fallback


def norm_brand(name: str) -> str:
    s = unicodedata.normalize('NFKD', name or '')
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    s = re.sub(r'\b(e-?gift|gift)\s*cards?\b', ' ', s)
    s = re.sub(r'\b(voucher|codes?|egift)\b', ' ', s)
    s = s.replace('&', ' and ')
    s = re.sub(r'\.(com|co\.uk|net|org|de|fr|it|es|ca|au|jp|se|nl|pl)\b', ' ', s)
    s = re.sub(r'[^a-z0-9]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()



def html_text(s):
    if not s:
        return ''
    return re.sub(r'\s+', ' ', html.unescape(str(s))).strip()

def dec(s):
    if s is None or s == '':
        return None
    if isinstance(s, (int, float, Decimal)):
        try:
            return Decimal(str(s))
        except InvalidOperation:
            return None
    t = str(s).strip()
    t = t.replace('$$', '$')  # Cryptorefills RSC escape
    t = re.sub(r'[^\d,.\-]', '', t)
    # "1.234,56" European thousands+decimal
    if ',' in t and '.' in t and t.rfind(',') > t.rfind('.'):
        t = t.replace('.', '').replace(',', '.')
    elif t.count(',') == 1 and t.count('.') == 0:
        after = t.split(',')[-1].lstrip('-')
        # "1,50" is a decimal; "1,000" is thousands
        if after.isdigit() and len(after) in (1, 2):
            t = t.replace(',', '.')
        else:
            t = t.replace(',', '')
    else:
        t = t.replace(',', '')
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


_CCY_WORDS = re.compile(
    r'\b(usd|eur|gbp|jpy|cny|cad|aud|nzd|chf|sek|nok|dkk|pln|czk|huf|ron|bgn|try|'
    r'inr|brl|mxn|aed|sgd|hkd|krw|twd|mop|zar|php|idr|myr|thb|vnd|sar|qar|kwd|'
    r'bhd|omr|egp|ils|rub|uah|kzt|ngn|kes|ghs|mad|tnd|dzd|ars|clp|cop|pen|uyu|'
    r'pkr|bdt|lkr|npr|isk|rsd|bam|all|mkd|gel|amd|azn|byn|mdl|crc|pab|gtq|'
    r'sats|btc|xof|xaf|xcd|ang|bmd|bzd|cve|gnf|htg|gmd|kmf|lrd|btn|bnd|djf|'
    r'mvr|mru|stn|sle|sbd|ern)\b',
    re.I,
)

def looks_like_amount(s) -> bool:
    """True when s is a numeric amount, not a plan name like '1 GB'."""
    if s is None or s == '':
        return False
    if isinstance(s, (int, float, Decimal)):
        return True
    t = str(s)
    if re.search(r'[€£¥$₹₩]', t):
        rest = re.sub(r'[€£¥$₹₩]', '', t)
    else:
        rest = t
    rest = _CCY_WORDS.sub('', rest)
    if re.search(r'[A-Za-z]{2,}', rest):
        return False
    return bool(re.search(r'\d', t))

def money(s):
    if not looks_like_amount(s):
        return None
    d = dec(s)
    if d is None:
        return None
    if d == d.to_integral_value():
        return int(d)
    return float(d)

def normalize_price_pair(pmin, pmax):
    """Order a parsed min/max. If they still cannot be trusted, blank both.
    Never invent a number that was not parsed from the shop."""
    if pmin is not None and pmax is not None and pmin > pmax:
        if pmax > 0 and (pmin / pmax) <= 10:
            return pmax, pmin
        return None, None
    return pmin, pmax


def unique_nums(vals):
    out, seen = [], set()
    for v in vals:
        n = money(v)
        if n is None:
            continue
        if n not in seen:
            seen.add(n)
            out.append(n)
    out.sort(key=lambda x: (isinstance(x, str), x))
    return out


# -------------------- HTTP --------------------
def session():
    return cr.Session()


def fetch(s, url, rules, accept_json=False, timeout=40, headers=None):
    """Polite GET that still lets us attach extra headers (RSC, etc.)."""
    if not allowed(rules, url):
        return 'robots'
    if rules.get('delay', DEFAULT_DELAY) > MAX_CRAWL_DELAY:
        return 'robots-delay'
    # refresh_products.polite doesn't take extra headers; do the delay here
    # when we need custom headers, otherwise use polite().
    if not headers:
        return polite(s, url, rules, accept_json=accept_json, timeout=timeout)
    host = urlparse(url).netloc.lower()
    # reuse polite's inter-host spacing by going through polite when possible
    # and falling back to crawl_get with headers.
    # implement the same delay logic:
    from refresh_products import _last_hit, _hit_lock
    with _hit_lock:
        wait = rules['delay'] - (time.time() - _last_hit[host])
        if wait <= 0:
            _last_hit[host] = time.time()
            wait = 0
    if wait > 0:
        time.sleep(wait)
        with _hit_lock:
            _last_hit[host] = time.time()
    h = {'Accept-Language': 'en-US,en;q=0.9'}
    if accept_json:
        h['Accept'] = 'application/json'
    h.update(headers)
    try:
        return s.get(url, timeout=timeout, allow_redirects=True, headers=h, impersonate=os.environ.get('IMP', 'chrome'), max_redirects=8)
    except Exception as e:
        return e


def ok(r):
    return (not isinstance(r, (str, Exception))) and getattr(r, 'status_code', 0) == 200


def extract_json_array(s: str, start: int):
    i = s.find('[', start)
    if i < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for j, ch in enumerate(s[i:], i):
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == '[':
            depth += 1
        elif ch == ']':
            depth -= 1
            if depth == 0:
                return s[i:j + 1]
    return None



def extract_brand_objs(text):
    """Pull brand objects out of a Cryptorefills RSC payload even when there is
    no top-level "brands":[ array (mobile top-up country pages)."""
    out = []
    start = 0
    s = text or ''
    while True:
        i = s.find('"brand_id"', start)
        if i < 0:
            break
        b = s.rfind('{', 0, i)
        if b < 0:
            break
        depth = 0
        in_str = False
        esc = False
        ended = False
        for j, ch in enumerate(s[b:], b):
            if in_str:
                if esc:
                    esc = False
                elif ch == '\\':
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    raw = s[b:j + 1]
                    try:
                        obj = json.loads(raw.replace('$$', '$'))
                        if isinstance(obj, dict) and obj.get('brand'):
                            out.append(obj)
                    except Exception:
                        pass
                    start = j + 1
                    ended = True
                    break
        if not ended:
            break
    return out


def json_ld_blocks(html: str):
    out = []
    for raw in re.findall(r'<script[^>]*type=["\']?application/ld\+json["\']?[^>]*>(.*?)</script>', html, re.I | re.S):
        try:
            j = json.loads(raw)
        except Exception:
            continue
        if isinstance(j, list):
            out.extend(x for x in j if isinstance(x, dict))
        elif isinstance(j, dict):
            if isinstance(j.get('@graph'), list):
                out.extend(x for x in j['@graph'] if isinstance(x, dict))
            else:
                out.append(j)
    return out


# -------------------- card builder --------------------
def card(
    *, brand, title, category, country, country_code_val, currency,
    denominations, price_min, price_max, product_url, shop, image=None,
    source=None, stock=None,
):
    dens = unique_nums(denominations or [])
    pmin = money(price_min)
    pmax = money(price_max)
    pmin, pmax = normalize_price_pair(pmin, pmax)
    if dens and pmin is None:
        pmin = dens[0]
    if dens and pmax is None:
        pmax = dens[-1]
    rec = {
        'brand': html_text(brand or title or ''),
        'title': html_text(title or brand or ''),
        'category': category if category in CATEGORIES else 'Other',
        'country': country or '',
        'countryCode': country_code_val or '',
        'currency': (currency or '').upper(),
        'denominations': dens,
        'priceMin': pmin,
        'priceMax': pmax,
        'productUrl': product_url,
        'shopId': shop['id'],
        'shopName': shop['name'],
        'shopUrl': shop['website'],
        'payment': shop['payment'],
    }
    if image:
        rec['image'] = image
    if source:
        rec['source'] = source
    st = (stock or '').strip().lower()
    if st in ('in', 'out', 'preorder'):
        rec['stock'] = st
    return rec


# Confirmed gift-card / voucher / game-key shops. Badge comes from
# app/data/vet-status.json when present, else lightning/verified.csv VERIFIED.
SHOPS = [
    {
        'key': 'coinsbee',
        'id': 'cmkwhecza0001r0081v71i9dv',
        'name': 'CoinsBee',
        'website': 'https://www.coinsbee.com/',
        'payment': 'lightning',  # PASS_LN
        'estimate_note': 'Homepage says 5,000+ brands in 185+ countries',
        'crawler': 'crawl_coinsbee',
    },
    {
        'key': 'cryptorefills',
        'id': 'x25463c6ad595ac84150dee7e',
        'name': 'Cryptorefills',
        'website': 'https://www.cryptorefills.com/',
        'payment': 'lightning',  # PASS_LN
        'estimate_note': 'Shop description says 6,600+ brands (gift cards, top-ups, flights, stays, eSIMs)',
        'crawler': 'crawl_cryptorefills',
    },
    {
        'key': 'spendcrypto',
        'id': 'x25550b809f1bfdfeb87df2e8',
        'name': 'SpendCrypto',
        'website': 'https://spendcrypto.com/',
        'payment': 'onchain',  # PASS_ONCHAIN
        'estimate_note': 'Shop description says 3,000+ brands; sitemap lists 1,751 gift-card URLs',
        'crawler': 'crawl_spendcrypto',
    },
    {
        'key': 'satoshee',
        'id': 'cme4rgpdz00bvqr013cnegrk2',
        'name': 'SATOSH.EE',
        'website': 'https://satosh.ee/',
        'payment': 'onchain',  # PASS_ONCHAIN in vet-status
        'estimate_note': 'A handful of third-party gift cards in a mixed Woo store',
        'crawler': 'crawl_satoshee',
    },
    {
        'key': 'traingift',
        'id': 'cmj4m14k6002np708toigi42u',
        'name': 'Train Gift',
        'website': 'https://www.traingift.com/',
        'payment': 'lightning',  # PASS_LN
        'estimate_note': 'Own-brand European train travel gift cards, a few formats',
        'crawler': 'crawl_traingift',
    },
    {
        'key': 'usebitcoin',
        'id': 'cme4rgoun002lqr01f2qg3cp1',
        'name': 'UseBitcoin',
        'website': 'https://usebitcoin.jp/',
        'payment': 'lightning',  # PASS_LN
        'estimate_note': 'Japanese prepaid / gift vouchers (small catalog)',
        'crawler': 'crawl_usebitcoin',
    },
    {
        'key': 'kodyfine',
        'id': 'cmwtdlq4u004vk107c8nxpip8',
        'name': 'KodyFine',
        'website': 'https://kodyfine.pl/',
        'payment': 'lightning',  # verified.csv VERIFIED, CoinPayments Lightning
        'estimate_note': 'Polish premium-account shop, ~70 Woo products',
        'crawler': 'crawl_woo_digital',
    },
    {
        'key': 'taniepremium',
        'id': 'cmwtdlq59004zk1076t6wsoa3',
        'name': 'Tanie Premium',
        'website': 'https://taniepremium.pl/',
        'payment': 'lightning',  # verified.csv VERIFIED, CoinPayments Lightning
        'estimate_note': 'Polish premium-account shop, ~30 Woo products',
        'crawler': 'crawl_woo_digital',
    },
    {
        'key': 'subo',
        'id': 'cmwtdlq200047k1078swtag9q',
        'name': 'Subo',
        'website': 'https://subo.ma/',
        'payment': 'lightning',  # verified.csv VERIFIED, OpenNode
        'estimate_note': 'Moroccan digital-goods shop, 400+ Shopify items (keys, gift cards, subscriptions)',
        'crawler': 'crawl_subo',
    },
    {
        'key': 'bitrefill',
        'id': 'x25b1trefill000giftcard01',
        'name': 'Bitrefill',
        'website': 'https://www.bitrefill.com/',
        'payment': 'lightning',  # public site: pay with bitcoin, lightning, and other crypto
        'estimate_note': 'Thousands of brands across ~180 countries (gift cards and mobile recharges)',
        'crawler': 'crawl_bitrefill',
    },
    {
        'key': 'coincards',
        'id': 'x25c01ncards000giftcard02',
        'name': 'CoinCards',
        'website': 'https://coincards.com/',
        'payment': 'lightning',  # Lightning and on-chain via BTCPay; checkout previously blocked by Turnstile
        'estimate_note': 'Bitcoin gift-card shop (CA/US/UK/AU/EU catalogs)',
        'crawler': 'crawl_coincards',
    },
    {
        'key': 'cardstorm',
        'id': 'x25c4rdstorm00giftcards03',
        'name': 'Cardstorm',
        'website': 'https://cardstorm.io/',
        'payment': 'lightning',  # public FAQ: Bitcoin, Ethereum, USDC, USDT, Binance Pay, Litecoin, Dogecoin, Lightning
        'estimate_note': 'Gift-card shop reachable from public catalog pages',
        'crawler': 'crawl_cardstorm',
    },
    {
        'key': 'aceb',
        'id': 'x25acebgifts000giftcard04',
        'name': 'ACEB',
        'website': 'https://aceb.com/',
        'payment': 'onchain',  # CoinGate on-chain
        'estimate_note': 'Gift-card shop (on-chain via CoinGate)',
        'crawler': 'crawl_aceb',
    },
    {
        'key': 'digitalcoingifts',
        'id': 'x25dcgifts0000giftcards05',
        'name': 'DigitalCoinGifts',
        'website': 'https://digitalcoingifts.com/',
        'payment': 'onchain',  # confirm from public payment page; leave on-chain until Lightning is documented
        'estimate_note': 'Gift-card shop, include if public catalog is reachable',
        'crawler': 'crawl_digitalcoingifts',
    },
    {
        'key': 'gyft',
        'id': 'x25gyft0000000giftcards06',
        'name': 'Gyft',
        'website': 'https://www.gyft.com/',
        'payment': 'onchain',
        'estimate_note': 'Previously unreachable (maintenance until 8 Dec 2026); include only if the catalog is reachable',
        'crawler': 'crawl_gyft',
    },
]


# -------------------- UseBitcoin --------------------
def crawl_usebitcoin(s, shop, rules):
    cards, notes = [], []
    r = fetch(s, 'https://usebitcoin.jp/api/products', rules, accept_json=True)
    if r == 'robots':
        return cards, ['robots blocked /api/products']
    if not ok(r):
        return cards, [f'/api/products failed: {getattr(r, "status_code", r)}']
    try:
        data = r.json()
    except Exception as e:
        return cards, [f'/api/products not JSON: {e}']
    products = data.get('products') if isinstance(data, dict) else data
    if not isinstance(products, list):
        return cards, ['/api/products had no products list']
    for p in products:
        if not isinstance(p, dict):
            continue
        slug = p.get('slug') or ''
        name = p.get('name') or slug
        variants = p.get('variants') or []
        dens = [v.get('price_jpy') for v in variants if isinstance(v, dict)]
        url = urljoin(shop['website'], f'en/products/{slug}') if slug else shop['website']
        img = ''
        imgs = p.get('image_urls') or []
        if imgs:
            img = imgs[0]
        elif variants and (variants[0].get('image_urls') or []):
            img = variants[0]['image_urls'][0]
        # These are prepaid / gift vouchers. Don't let a long product description
        # (restaurants, Apple Pay, etc.) pick a misleading category.
        cat = 'Shopping'
        if 'dmm' in slug or 'bitcash' in slug:
            cat = 'Gaming'
        cards.append(card(
            brand=re.sub(r'\s*\(Code-type\)\s*', '', name, flags=re.I).replace(' Gift Card', '').replace(' Gift Code', '').strip() or name,
            title=name,
            category=cat,
            country='Japan',
            country_code_val='JP',
            currency='JPY',
            denominations=dens,
            price_min=min((money(x) for x in dens if money(x) is not None), default=None),
            price_max=max((money(x) for x in dens if money(x) is not None), default=None),
            product_url=url,
            shop=shop,
            image=img,
            source='api',
        ))
    notes.append(f'{len(products)} products from /api/products')
    return cards, notes


# -------------------- Woo / Shopify digital shops --------------------
def woo_products(s, base, rules, cap=500):
    items = []
    paths = [
        '/wp-json/wc/store/v1/products?per_page=100',
        '/wp-json/wc/store/products?per_page=100',
    ]
    for path in paths:
        got = False
        for page in range(1, (cap // 100) + 3):
            r = fetch(s, urljoin(base, path + f'&page={page}'), rules, accept_json=True)
            if r == 'robots':
                return items, 'robots'
            if not ok(r):
                break
            try:
                j = r.json()
            except Exception:
                break
            if not isinstance(j, list) or not j:
                break
            got = True
            for p in j:
                if isinstance(p, dict) and (p.get('permalink') or p.get('name')):
                    items.append(p)
            if len(j) < 100 or len(items) >= cap:
                break
        if got:
            break
    return items, 'woo'


def shopify_products(s, base, rules, cap=1000):
    items = []
    for page in range(1, (cap // 250) + 3):
        r = fetch(s, urljoin(base, f'/products.json?limit=250&page={page}'), rules, accept_json=True)
        if r == 'robots':
            return items, 'robots'
        if not ok(r):
            break
        try:
            ps = (r.json() or {}).get('products') or []
        except Exception:
            break
        if not ps:
            break
        items.extend(p for p in ps if isinstance(p, dict))
        if len(ps) < 250 or len(items) >= cap:
            break
    return items, 'shopify'


def woo_item_to_card(p, shop, base, country, cc, default_cat='Entertainment & Streaming'):
    name = (p.get('name') or '').strip()
    if not name or TEST_TITLE_RE.search(name):
        return None
    permalink = p.get('permalink') or ''
    url = permalink if permalink.startswith('http') else urljoin(base, permalink or '')
    cats = []
    for c in p.get('categories') or []:
        if isinstance(c, dict) and c.get('name'):
            cats.append(c['name'])
    tags = []
    for t in p.get('tags') or []:
        if isinstance(t, dict) and t.get('name'):
            tags.append(t['name'])
    cat = categorize(name, ' '.join(cats), ' '.join(tags), fallback=default_cat)
    # prices: Woo store API
    prices = []
    pr = p.get('prices') or p.get('price') or {}
    if isinstance(pr, dict):
        # minor units sometimes
        raw = pr.get('price') or pr.get('regular_price') or ''
        cur = pr.get('currency_code') or pr.get('currency') or ''
        minor = pr.get('currency_minor_unit')
        val = money(raw)
        if val is not None and minor is not None:
            try:
                val = float(Decimal(str(raw)) / (Decimal(10) ** int(minor)))
            except Exception:
                pass
        if val is not None:
            prices.append(val)
        currency = cur
    else:
        currency = ''
        val = money(pr)
        if val is not None:
            prices.append(val)
    # variations
    dens = list(prices)
    img = ''
    im = (p.get('images') or [{}])
    if im and isinstance(im[0], dict):
        img = im[0].get('thumbnail') or im[0].get('src') or ''
    brand = html_text(name)
    brand = re.sub(r'^(konto|pakiet|account)\s+', '', brand, flags=re.I)
    brand = re.sub(r'\s*[–\-]\s*\d+\s*(dni|days|miesi[eę]cy|miesi[eę]c|month|months|msc).*$', '', brand, flags=re.I)
    brand = re.sub(r'\s+na\s+\d+\s*dni\b.*$', '', brand, flags=re.I)
    brand = re.sub(r'\s+premium\b', ' ', brand, flags=re.I)
    brand = re.sub(r'\s+', ' ', brand).strip(' -–') or html_text(name)
    return card(
        brand=brand, title=name, category=cat,
        country=country, country_code_val=cc, currency=currency or 'PLN',
        denominations=dens, price_min=min(dens) if dens else None,
        price_max=max(dens) if dens else None,
        product_url=url, shop=shop, image=img, source='woo',
        stock=stocklib.from_woo(p) or stocklib.from_payload(p),
    )


def crawl_woo_digital(s, shop, rules):
    base = origin(shop['website']) + '/'
    # country from shop
    if 'kodyfine' in base or 'taniepremium' in base:
        country, cc, default_cat = 'Poland', 'PL', 'Entertainment & Streaming'
    else:
        country, cc, default_cat = '', '', 'Other'
    items, src = woo_products(s, base, rules)
    notes = [f'{src}: {len(items)} products']
    if src == 'robots':
        return [], notes
    cards = []
    for p in items:
        c = woo_item_to_card(p, shop, base, country, cc, default_cat)
        if c:
            cards.append(c)
    return cards, notes


def crawl_satoshee(s, shop, rules):
    base = origin(shop['website']) + '/'
    items, src = woo_products(s, base, rules)
    notes = [f'{src}: {len(items)} products']
    if src == 'robots':
        return [], notes
    cards = []
    for p in items:
        name = p.get('name') or ''
        cats = ' '.join(c.get('name') or '' for c in (p.get('categories') or []) if isinstance(c, dict))
        if TEST_TITLE_RE.search(name):
            continue
        if not (GIFT_TITLE_RE.search(name) or re.search(r'gift cards?', cats, re.I)):
            continue
        # skip store-credit style only if it's clearly their own test
        c = woo_item_to_card(p, shop, base, 'Worldwide', 'WW', 'Shopping')
        if not c:
            continue
        # currency from item
        if not c['currency']:
            c['currency'] = 'USD'
        # brand from title ("SweetSats Gift Card" -> SweetSats)
        c['brand'] = re.sub(r'\s*gift cards?.*$', '', name, flags=re.I).strip() or name
        c['country'] = 'Worldwide'
        c['countryCode'] = 'WW'
        cards.append(c)
    notes.append(f'{len(cards)} gift-card products kept (physical items and discount codes skipped)')
    return cards, notes


def crawl_subo(s, shop, rules):
    base = origin(shop['website']) + '/'
    items, src = shopify_products(s, base, rules, cap=2000)
    notes = [f'{src}: {len(items)} products']
    if src == 'robots':
        return [], notes
    cards = []
    for p in items:
        title = (p.get('title') or '').strip()
        if not title:
            continue
        handle = p.get('handle') or ''
        url = urljoin(base, f'products/{handle}') if handle else base
        ptype = p.get('product_type') or ''
        tags = p.get('tags') or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(',')]
        vendor = p.get('vendor') or ''
        cat = categorize(title, ptype, ' '.join(tags), vendor, fallback='Other')
        variants = p.get('variants') or []
        dens, currency = [], ''
        for v in variants:
            if not isinstance(v, dict):
                continue
            if v.get('price'):
                dens.append(v['price'])
            # shopify doesn't always include currency in products.json
        img = ''
        if p.get('images'):
            img = p['images'][0].get('src') or ''
        elif (p.get('image') or {}).get('src'):
            img = p['image']['src']
        brand = re.sub(r'\s*[|/].*$', '', title).strip() or title
        brand = re.sub(r'\s*\d+\s*(months?|month|year|years|days?)\s*$', '', brand, flags=re.I).strip() or brand
        cards.append(card(
            brand=brand, title=title, category=cat,
            country='Morocco', country_code_val='MA', currency=currency or 'MAD',
            denominations=dens,
            price_min=min((money(x) for x in dens if money(x) is not None), default=None),
            price_max=max((money(x) for x in dens if money(x) is not None), default=None),
            product_url=url, shop=shop, image=img, source='shopify',
        ))
    return cards, notes


def crawl_traingift(s, shop, rules):
    cards, notes = [], []
    base = 'https://www.traingift.com/'
    # Known product paths plus sitemap (page-sitemap / product-like)
    urls = [
        'https://www.traingift.com/nl/product/egift-card/',
        'https://www.traingift.com/nl/product/pdf-gift-card/',
        'https://www.traingift.com/en/product/egift-card/',
        'https://www.traingift.com/en/product/pdf-gift-card/',
        'https://www.traingift.com/product/egift-card/',
        'https://www.traingift.com/product/pdf-gift-card/',
    ]
    # sitemap
    for sm in ('https://www.traingift.com/page-sitemap.xml', 'https://www.traingift.com/product-sitemap.xml', 'https://www.traingift.com/sitemap.xml'):
        r = fetch(s, sm, rules, timeout=30)
        if ok(r):
            locs = re.findall(r'<loc>([^<]+)</loc>', r.text or '')
            for u in locs:
                if re.search(r'/product/[^/]*gift', u, re.I):
                    urls.append(u)
    seen = set()
    for url in urls:
        key = urlparse(url).path.rstrip('/')
        # collapse language prefixes for dedup of the same format
        leaf = key.rsplit('/', 1)[-1]
        if leaf in seen:
            continue
        r = fetch(s, url, rules)
        if not ok(r):
            continue
        if '/hotel' in urlparse(str(r.url)).path:
            continue
        html = r.text or ''
        title = ''
        m = re.search(r'<title>([^<]+)</title>', html, re.I)
        if m:
            title = re.sub(r'\s+', ' ', m.group(1)).split('|')[0].strip()
        offers, currency, dens, price_lo, price_hi = [], '', [], [], []
        for block in json_ld_blocks(html):
            typ = block.get('@type')
            typ = typ[0] if isinstance(typ, list) else typ
            if typ == 'Product':
                title = title or block.get('name') or ''
                off = block.get('offers')
                if isinstance(off, dict):
                    offers = [off]
                elif isinstance(off, list):
                    offers = off
        for off in offers:
            typ = off.get('@type')
            typ = typ[0] if isinstance(typ, list) else typ
            currency = currency or off.get('priceCurrency') or ''
            if typ == 'AggregateOffer':
                if off.get('lowPrice') is not None:
                    price_lo.append(off.get('lowPrice'))
                if off.get('highPrice') is not None:
                    price_hi.append(off.get('highPrice'))
            elif off.get('price') is not None:
                dens.append(off.get('price'))
        # fallback: visible denomination buttons, but ignore huge 'up to' numbers already captured as range
        if not dens:
            dens = re.findall(r'(?:€|EUR)\s*([0-9]{1,4}(?:[.,][0-9]+)?)', html)
        if not currency:
            if '€' in html or 'EUR' in html:
                currency = 'EUR'
        if not title:
            title = leaf.replace('-', ' ')
        if not GIFT_TITLE_RE.search(title + ' ' + leaf):
            continue
        seen.add(leaf)
        lo_vals = [money(x) for x in (price_lo + dens) if money(x) is not None]
        hi_vals = [money(x) for x in (price_hi + dens) if money(x) is not None]
        cards.append(card(
            brand='Traingift',
            title=title or 'Train Gift Card',
            category='Travel',
            country='European Union',
            country_code_val='EU',
            currency=currency or 'EUR',
            denominations=dens if not price_hi else [],
            price_min=min(lo_vals) if lo_vals else None,
            price_max=max(hi_vals) if hi_vals else None,
            product_url=str(r.url),
            shop=shop,
            source='page',
            stock=stocklib.from_html(html),
        ))
    notes.append(f'{len(cards)} travel gift-card formats')
    return cards, notes


# -------------------- Cryptorefills --------------------
def cr_slug(brand: str) -> str:
    s = (brand or '').strip().lower()
    s = re.sub(r'\s+', '_', s)
    return s


def crawl_cryptorefills(s, shop, rules):
    cards, notes = [], []
    blocked = 0
    base = 'https://www.cryptorefills.com/'
    # sitemap -> country slugs + (incomplete) product count estimate
    r = fetch(s, 'https://www.cryptorefills.com/sitemap/0.xml', rules, timeout=60)
    sm_countries, sm_gift, sm_top = set(), 0, 0
    if ok(r):
        locs = re.findall(r'<loc>([^<]+)</loc>', r.text or '')
        for u in locs:
            parts = [p for p in unquote(u).replace('https://www.cryptorefills.com', '').strip('/').split('/') if p]
            if len(parts) >= 4 and parts[0] == 'en' and parts[2] == 'gift_cards':
                sm_countries.add(parts[1])
                sm_gift += 1
            elif len(parts) >= 4 and parts[0] == 'en' and parts[2] == 'mobile_top_up':
                sm_countries.add(parts[1])
                sm_top += 1
        notes.append(f'sitemap has {sm_gift} gift-card URLs and {sm_top} mobile top-up URLs across {len(sm_countries)} countries (sitemap is incomplete vs country pages)')
    else:
        notes.append(f'sitemap failed: {getattr(r, "status_code", r)}')

    # first country page also carries the country directory
    countries = set(sm_countries)
    # seed with a first fetch
    seed = 'united_states' if 'united_states' in countries else (next(iter(sorted(countries))) if countries else 'united_states')
    r = fetch(
        s, f'https://www.cryptorefills.com/en/{seed}/gift_cards', rules, timeout=45,
        headers={'RSC': '1', 'Accept': 'text/x-component'},
    )
    iso_map = {}
    if ok(r):
        text = r.text or ''
        m = re.search(r'"countriesByIsoCode":\{(.+?)\}\s*,\s*"', text)
        if not m:
            # looser
            for obj in re.findall(r'"([a-z]{2})":\{"localName":"[^"]+","englishName":"([^"]+)"\}', text):
                iso_map[obj[0].lower()] = obj[1]
        else:
            for iso, local, eng in re.findall(r'"([a-z]{2})":\{"localName":"([^"]+)","englishName":"([^"]+)"\}', '{' + m.group(1) + '}'):
                iso_map[iso.lower()] = eng
        for iso, eng in iso_map.items():
            countries.add(country_slug(eng))
        notes.append(f'country directory has {len(iso_map)} ISO countries')
        # parse seed brands too (handled in loop below by visiting seed again — skip duplicate work)
    else:
        notes.append(f'seed country page failed: {getattr(r, "status_code", r)}')

    # slug -> iso from english names
    slug_to_iso = {}
    for iso, eng in iso_map.items():
        slug_to_iso[country_slug(eng)] = iso.upper()
    # well-known
    slug_to_iso.setdefault('united_states', 'US')
    slug_to_iso.setdefault('united_kingdom', 'GB')
    slug_to_iso.setdefault('united_arab_emirates', 'AE')

    def parse_brands(text, kind_filter=None):
        out = []
        pos = text.find('"brands":[')
        if pos < 0:
            return out
        raw = extract_json_array(text, pos)
        if not raw:
            return out
        try:
            data = json.loads(raw.replace('$$', '$'))
        except Exception:
            return out
        for b in data:
            if not isinstance(b, dict):
                continue
            if kind_filter and (b.get('kind') or '') not in kind_filter:
                continue
            out.append(b)
        return out

    def visit(slug, kind):
        nonlocal blocked
        path = 'gift_cards' if kind == 'giftcard' else 'mobile_top_up'
        url = f'https://www.cryptorefills.com/en/{slug}/{path}'
        rr = fetch(s, url, rules, timeout=45, headers={'RSC': '1', 'Accept': 'text/x-component'})
        if rr == 'robots':
            blocked += 1
            return []
        if not ok(rr):
            return []
        kinds = {'giftcard'} if kind == 'giftcard' else {'topup', 'mobile_top_up', 'refill', 'giftcard'}
        brands = parse_brands(rr.text or '', kinds if kind == 'giftcard' else None)
        if kind != 'giftcard':
            if (not brands) or all((b.get('kind') or '') == 'giftcard' for b in brands):
                nested = extract_brand_objs(rr.text or '')
                mobile = [b for b in nested if (b.get('kind') or '').lower() in
                          ('mobile_recharge', 'topup', 'mobile_top_up', 'refill', 'phonetopup')
                          or str(b.get('category') or '').startswith('mobile')]
                if mobile:
                    brands = mobile
                else:
                    brands = [b for b in brands if (b.get('kind') or '') in
                              ('topup', 'mobile_top_up', 'refill', 'phonetopup')]
        return brands

    # If seed already fetched, parse it first
    seen_pairs = set()
    all_slugs = sorted(countries)
    notes.append(f'visiting {len(all_slugs)} country gift-card pages')

    def add_brand(b, slug, kind):
        brand = (b.get('brand') or b.get('family') or '').strip()
        if not brand:
            return
        cc = country_code(b.get('country_code') or slug_to_iso.get(slug) or '')
        cname = country_display(cc, name=iso_map.get((cc or '').lower()))
        if not cname and slug:
            cname = slug.replace('_', ' ').title()
        # currency is not always present; infer from min/max symbols if any, else leave blank
        raw_min, raw_max = b.get('min'), b.get('max')
        # min/max like "$5" or "€10" or "5"
        cur = ''
        for raw in (raw_min, raw_max):
            if not raw:
                continue
            t = str(raw)
            if '€' in t or 'EUR' in t:
                cur = 'EUR'
            elif '£' in t or 'GBP' in t:
                cur = 'GBP'
            elif '¥' in t or 'JPY' in t or '￥' in t:
                cur = 'JPY'
            elif '$' in t or 'USD' in t:
                cur = cur or 'USD'
        # better: common map by country
        if not cur:
            cur = {
                'US': 'USD', 'GB': 'GBP', 'UK': 'GBP', 'JP': 'JPY', 'CA': 'CAD',
                'AU': 'AUD', 'NZ': 'NZD', 'CH': 'CHF', 'SE': 'SEK', 'NO': 'NOK',
                'DK': 'DKK', 'PL': 'PLN', 'CZ': 'CZK', 'HU': 'HUF', 'RO': 'RON',
                'TR': 'TRY', 'IN': 'INR', 'BR': 'BRL', 'MX': 'MXN', 'AE': 'AED',
                'SG': 'SGD', 'HK': 'HKD', 'KR': 'KRW', 'CN': 'CNY', 'ZA': 'ZAR',
            }.get(cc, '')
            # eurozone leftover
            if not cur and cc in {'AT', 'BE', 'CY', 'DE', 'EE', 'ES', 'FI', 'FR', 'GR', 'IE', 'IT', 'LT', 'LU', 'LV', 'MT', 'NL', 'PT', 'SI', 'SK', 'HR', 'AD', 'MC', 'ME', 'XK'}:
                cur = 'EUR'
        kind_val = (b.get('kind') or kind or 'giftcard').lower()
        cat = 'Mobile top-up' if kind_val in ('topup', 'mobile_top_up', 'refill', 'phonetopup') else categorize(
            b.get('category') or '', ' '.join(b.get('additional_categories') or []), brand
        )
        pslug = cr_slug(brand)
        path = 'mobile_top_up' if cat == 'Mobile top-up' and kind_val != 'giftcard' else 'gift_cards'
        # gift cards use gift_cards path even in odd kinds
        if kind_val in ('giftcard', 'gift_card', '') or path == 'gift_cards':
            path = 'gift_cards' if cat != 'Mobile top-up' or kind_val == 'giftcard' else path
        if kind == 'giftcard':
            path = 'gift_cards'
        elif kind == 'topup':
            path = 'mobile_top_up'
        product_url = f'https://www.cryptorefills.com/en/{slug}/{path}/{pslug}'
        key = (norm_brand(brand), cc or slug, product_url)
        if key in seen_pairs:
            return
        seen_pairs.add(key)
        img = b.get('logo_url') or ''
        cards.append(card(
            brand=brand,
            title=f'{brand} gift card' if path == 'gift_cards' else f'{brand} mobile top-up',
            category=cat,
            country=cname,
            country_code_val=cc,
            currency=cur,
            denominations=[],
            price_min=raw_min,
            price_max=raw_max,
            product_url=product_url,
            shop=shop,
            image=img,
            source='country-page',
        ))

    # gift cards
    for i, slug in enumerate(all_slugs):
        brands = visit(slug, 'giftcard')
        for b in brands:
            add_brand(b, slug, 'giftcard')
        if i and i % 50 == 0:
            print(f'  cryptorefills gift cards {i}/{len(all_slugs)} countries, {len(cards)} cards so far', flush=True)

    n_gift = len(cards)
    # mobile top-ups: only countries that appeared in the sitemap, plus a few large ones
    top_slugs = sorted(sm_countries) if sm_countries else all_slugs
    notes.append(f'visiting {len(top_slugs)} country mobile-top-up pages')
    n_top = 0
    for i, slug in enumerate(top_slugs):
        brands = visit(slug, 'topup')
        before = len(cards)
        for b in brands:
            add_brand(b, slug, 'topup')
        n_top += len(cards) - before
        if i and i % 50 == 0:
            print(f'  cryptorefills top-ups {i}/{len(top_slugs)} countries, +{n_top} top-ups', flush=True)

    notes.append(f'{n_gift} gift-card rows, {n_top} mobile top-up rows, {blocked} robots blocks')
    return cards, notes


# -------------------- SpendCrypto --------------------
SC_PRODUCT_RE = re.compile(
    r'\{sid:"(?P<sid>[^"]+)",slug:"(?P<slug>[^"]+)",name:"(?P<name>(?:\\.|[^"\\])*)",photoCdn:"(?P<img>[^"]*)",outOfStock:(?P<oos>true|false),country:"(?P<cc>[^"]+)",currency:"(?P<cur>[^"]+)",minMax:\{min:(?P<min>[0-9.]+),max:(?P<max>[0-9.]+)\},offer:(?P<offer>[^,]*),rating:(?P<rating>[^,]*),ratingCount:(?P<rc>[0-9]+),categorySlugs:\[(?P<cats>[^\]]*)\]\}'
)


def sc_extract(text: str):
    out = []
    for m in SC_PRODUCT_RE.finditer(text or ''):
        cats_raw = m.group('cats')
        cats = [c.strip().strip('"').strip("'") for c in cats_raw.split(',') if c.strip()]
        name = bytes(m.group('name'), 'utf-8').decode('unicode_escape') if '\\' in m.group('name') else m.group('name')
        out.append({
            'slug': m.group('slug'),
            'name': name,
            'image': m.group('img'),
            'country': m.group('cc'),
            'currency': m.group('cur'),
            'min': m.group('min'),
            'max': m.group('max'),
            'categories': cats,
        })
    return out


def svelte_decode(payload):
    """Best-effort decode of a SvelteKit __data.json payload into a Python object."""
    try:
        nodes = payload.get('nodes') or []
    except Exception:
        return None
    # Fall back: not always needed if regex hits
    return payload


def crawl_spendcrypto(s, shop, rules):
    cards, notes = [], []
    # listing pages from site sitemap + known roots
    r = fetch(s, 'https://spendcrypto.com/sitemap-site.xml', rules, timeout=45)
    listing = set()
    if ok(r):
        for u in re.findall(r'<loc>([^<]+)</loc>', r.text or ''):
            if re.search(r'/gift-cards/[^/]+', u) and '/__data.json' not in u:
                listing.add(u.rstrip('/'))
    listing.add('https://spendcrypto.com/gift-cards')
    notes.append(f'{len(listing)} listing pages in site sitemap')

    # product urls from giftcards sitemap (coverage check)
    r = fetch(s, 'https://spendcrypto.com/sitemap-giftcards.xml', rules, timeout=60)
    product_urls = []
    if ok(r):
        product_urls = re.findall(r'<loc>([^<]+)</loc>', r.text or '')
        notes.append(f'{len(product_urls)} gift-card product URLs in sitemap')

    found = {}
    blocked = 0
    for i, url in enumerate(sorted(listing)):
        # Prefer HTML (has non-dehydrated objects). Also try __data.json as backup.
        rr = fetch(s, url, rules, timeout=40)
        if rr == 'robots':
            blocked += 1
            continue
        rows = sc_extract(rr.text or '') if ok(rr) else []
        if not rows:
            rr2 = fetch(s, url.rstrip('/') + '/__data.json', rules, accept_json=True, timeout=40)
            if ok(rr2):
                # dehydrated: pull slug/name/country/currency by adjacent strings is hard;
                # try regex on the raw (keys may be split). Skip if empty.
                rows = sc_extract(rr2.text or '')
        for row in rows:
            key = (row['slug'], row['country'])
            found[key] = row
        if i and i % 20 == 0:
            print(f'  spendcrypto listings {i}/{len(listing)}, {len(found)} unique so far', flush=True)

    # Any sitemap product missing from listings? Fetch its __data.json / HTML.
    missing = []
    have_slugs = {slug for slug, _cc in found}
    for u in product_urls:
        slug = u.rstrip('/').split('/')[-1]
        if slug not in have_slugs:
            missing.append(u)
    notes.append(f'{len(found)} unique from listings, {len(missing)} sitemap URLs not seen in listings')

    def add_row(row, product_url=None):
        slug = row['slug']
        url = product_url or f'https://spendcrypto.com/gift-card/{slug}'
        cc = country_code(row.get('country'))
        cats = row.get('categories') or []
        cat = 'Other'
        for c in cats:
            cat = categorize(c, fallback='')
            if cat:
                break
        if not cat:
            cat = categorize(row.get('name') or '', slug)
        cards.append(card(
            brand=row.get('name') or slug,
            title=f"{row.get('name') or slug} Gift Card",
            category=cat or 'Other',
            country=country_display(cc),
            country_code_val=cc,
            currency=row.get('currency') or '',
            denominations=[],
            price_min=row.get('min'),
            price_max=row.get('max'),
            product_url=url,
            shop=shop,
            image=row.get('image') or '',
            source='listing',
        ))

    for row in found.values():
        add_row(row)

    # fill gaps from product pages (JSON-LD)
    gap_ok = 0
    for i, u in enumerate(missing):
        rr = fetch(s, u, rules, timeout=40)
        if rr == 'robots':
            blocked += 1
            continue
        if not ok(rr):
            continue
        html = rr.text or ''
        brand, title, cur, low, high, cc, cats = '', '', '', None, None, '', []
        for block in json_ld_blocks(html):
            typ = block.get('@type')
            typ = typ[0] if isinstance(typ, list) else typ
            if typ == 'Product':
                title = block.get('name') or title
                if isinstance(block.get('brand'), dict):
                    brand = block['brand'].get('name') or brand
                off = block.get('offers') or {}
                if isinstance(off, list) and off:
                    off = off[0]
                if isinstance(off, dict):
                    cur = off.get('priceCurrency') or cur
                    low = off.get('lowPrice', off.get('price'))
                    high = off.get('highPrice', off.get('price'))
                    dest = ((off.get('shippingDetails') or {}).get('shippingDestination') or {})
                    cc = dest.get('addressCountry') or cc
            if typ == 'BreadcrumbList':
                els = block.get('itemListElement') or []
                for e in els:
                    item = e.get('item') if isinstance(e, dict) else None
                    name = e.get('name') if isinstance(e, dict) else None
                    if isinstance(item, str) and '/gift-cards/' in item:
                        parts = [p for p in urlparse(item).path.split('/') if p]
                        # /gift-cards/{country}/{category}
                        if len(parts) >= 3:
                            cats.append(parts[2])
                        if len(parts) >= 2 and not cc:
                            # country slug
                            slug_c = parts[1].replace('-', ' ')
                            cc = country_code(name=slug_c) or cc
        if not brand:
            brand = title.replace(' Gift Card', '').strip()
        if not brand:
            continue
        if not cc:
            m = re.search(r'-([a-z]{2})$', u.rstrip('/'))
            if m:
                cc = country_code(m.group(1))
        # 2026-12-04: the gap pages carry the brand's own gift-card picture in JSON-LD Product.image
        # (cf.spendcrypto.com imagedelivery); it was never read, so 2,027 SpendCrypto cards had no image.
        img = ''
        for block in json_ld_blocks(html):
            typ = block.get('@type')
            typ = typ[0] if isinstance(typ, list) else typ
            if typ == 'Product' and block.get('image'):
                im = block['image']
                if isinstance(im, list): im = im[0] if im else ''
                if isinstance(im, dict): im = im.get('url') or im.get('contentUrl') or ''
                if isinstance(im, str) and im.startswith('http'):
                    img = im.replace('&amp;', '&'); break
        if not img:
            m = re.search(r'<img[^>]+class=["\'][^"\']*object-cover[^"\']*["\'][^>]+src=["\'](https://cf\.spendcrypto\.com/[^"\']+)["\']', html, re.I)
            if m: img = m.group(1).replace('&amp;', '&')
        cards.append(card(
            brand=brand, title=title or f'{brand} Gift Card',
            category=categorize(*(cats or [brand])),
            country=country_display(cc), country_code_val=cc,
            currency=cur, denominations=[], price_min=low, price_max=high,
            product_url=u, shop=shop, image=img, source='product-page',
        ))
        gap_ok += 1
        if i and i % 50 == 0:
            print(f'  spendcrypto gap pages {i}/{len(missing)}', flush=True)
    notes.append(f'filled {gap_ok}/{len(missing)} missing product pages, {blocked} robots blocks')
    return cards, notes


# -------------------- CoinsBee --------------------
CB_EN_RE = re.compile(
    r'<loc>\s*(https://www\.coinsbee\.com/en/(?:gift-cards|mobile-top-ups)/[^<\s]+)\s*</loc>',
    re.I,
)


def coinsbee_sitemap_urls(s, rules, max_age_hours=24):
    cache = CACHE / 'coinsbee-en-urls.json'
    if cache.exists():
        try:
            cached = json.load(open(cache))
            ts = cached.get('fetchedAt') or ''
            age_ok = False
            if ts:
                # 2026-11-26T07:36:35Z
                t0 = datetime.strptime(ts.replace('Z','+0000'), '%Y-%m-%dT%H:%M:%S%z')
                age_ok = (datetime.now(timezone.utc) - t0).total_seconds() < max_age_hours * 3600
            urls = cached.get('urls') or []
            if age_ok and urls:
                return urls, [f'reused {len(urls)} cached English URLs from {ts}']
        except Exception:
            pass
    r = fetch(s, 'https://www.coinsbee.com/sitemap-index.xml', rules, timeout=45)
    if not ok(r):
        if cache.exists():
            return json.load(open(cache)), [f'sitemap-index failed ({getattr(r, "status_code", r)}); used cache']
        return [], [f'sitemap-index failed: {getattr(r, "status_code", r)}']
    maps = re.findall(r'<loc>(https://www\.coinsbee\.com/sitemap\d+\.xml)</loc>', r.text or '')
    notes = [f'sitemap-index lists {len(maps)} sitemaps']
    urls = []
    seen = set()
    for i, sm in enumerate(maps, 1):
        rr = fetch(s, sm, rules, timeout=90)
        if not ok(rr):
            notes.append(f'{sm} failed: {getattr(rr, "status_code", rr)}')
            continue
        found = 0
        for m in CB_EN_RE.finditer(rr.text or ''):
            u = m.group(1).strip()
            # drop language-alternate noise; keep clean product paths
            path = urlparse(u).path
            if path not in seen:
                seen.add(path)
                urls.append(u.split('#')[0])
                found += 1
        if i == 1 or i % 10 == 0 or found:
            print(f'  coinsbee sitemap {i}/{len(maps)}: +{found} en URLs (total {len(urls)})', flush=True)
    try:
        json.dump({'fetchedAt': now_iso(), 'urls': urls}, open(cache, 'w'), indent=0)
    except Exception:
        pass
    notes.append(f'{len(urls)} unique English gift-card / top-up URLs')
    return urls, notes


def crawl_coinsbee(s, shop, rules):
    cards, notes = [], []
    urls, sn = coinsbee_sitemap_urls(s, rules)
    notes.extend(sn)
    blocked = 0
    failed = 0

    def parse_product(url, html):
        path = urlparse(url).path
        parts = [p for p in path.split('/') if p]
        native_cat = ''
        if 'mobile-top-ups' in parts:
            native_cat = 'mobile-top-ups'
        elif 'gift-cards' in parts and 'gift-cards' in parts:
            idx = parts.index('gift-cards')
            native_cat = parts[idx + 1] if idx + 1 < len(parts) else ''
        default_cat = categorize(native_cat, fallback='Shopping' if native_cat and native_cat != 'mobile-top-ups' else 'Mobile top-up')
        brand = title = image = ''
        offers = []
        for block in json_ld_blocks(html):
            typ = block.get('@type')
            typ = typ[0] if isinstance(typ, list) else typ
            if typ == 'Brand':
                brand = brand or block.get('name') or ''
            if typ == 'WebPage' and isinstance(block.get('about'), dict):
                brand = brand or (block['about'].get('name') or '')
            if typ == 'Product':
                title = block.get('name') or title
                if isinstance(block.get('brand'), dict):
                    brand = brand or block['brand'].get('name') or brand
                image = image or (block.get('image') if isinstance(block.get('image'), str) else '')
                off = block.get('offers')
                if isinstance(off, list):
                    offers.extend(o for o in off if isinstance(o, dict))
                elif isinstance(off, dict):
                    offers.append(off)
        if not brand:
            brand = (parts[-1] if parts else '').replace('-', ' ').title()
        rows = []
        for off in offers:
            cur = off.get('priceCurrency') or ''
            low, high = off.get('lowPrice', off.get('price')), off.get('highPrice', off.get('price'))
            product_url = off.get('url') or url
            cc = ''
            q = parse_qs(urlparse(product_url).query)
            if q.get('c'):
                cc = country_code(q['c'][0])
            if not cc and isinstance(off.get('areaServed'), dict):
                cc = country_code(off['areaServed'].get('identifier') or off['areaServed'].get('name'))
            if not cc and isinstance(off.get('areaServed'), str):
                cc = country_code(off['areaServed']) or country_code(name=off['areaServed'])
            rows.append(card(
                brand=brand,
                title=title or f'{brand} Gift Card',
                category=default_cat,
                country=country_display(cc) if cc else 'Worldwide',
                country_code_val=cc or 'WW',
                currency=cur,
                denominations=[],
                price_min=low,
                price_max=high,
                product_url=product_url if str(product_url).startswith('http') else urljoin('https://www.coinsbee.com', product_url),
                shop=shop,
                image=image,
                source='json-ld',
                # CoinsBee JSON-LD availability is stale (InStock even when the
                # client UI shows Out of stock via a robots-disallowed API).
                # Only a visibly rendered #out-of-stock-form counts.
                stock=stocklib.from_html(html, skip_jsonld=True),
            ))
        return rows

    def one(url):
        # Own session per thread: curl_cffi sessions are not thread-safe.
        # CoinsBee publishes no Crawl-delay; keep a small number of parallel
        # requests and a hard timeout so one hung connection cannot stall the job.
        sess = session()
        try:
            r = sess.get(
                url, timeout=20, allow_redirects=True, impersonate=os.environ.get('IMP', 'chrome'),
                headers={'Accept-Language': 'en-US,en;q=0.9'}, max_redirects=8,
            )
            if getattr(r, 'status_code', 0) != 200:
                return url, 'fail', []
            rows = parse_product(url, r.text or '')
            return url, 'ok' if rows else 'empty', rows
        except Exception:
            return url, 'fail', []

    # 5 workers, no extra sleep: robots.txt has no Crawl-delay.
    done = 0
    workers = 5
    print(f'  fetching {len(urls)} product pages with {workers} workers', flush=True)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(one, u) for u in urls]
        for fut in as_completed(futs):
            _url, status, rows = fut.result()
            done += 1
            if status == 'ok':
                cards.extend(rows)
            elif status == 'empty':
                failed += 1
            else:
                failed += 1
            if done % 100 == 0 or done == len(urls):
                print(f'  coinsbee products {done}/{len(urls)}, {len(cards)} rows, {failed} failed/empty', flush=True)
    notes.append(f'parsed {len(urls)} product pages -> {len(cards)} country-offer rows; {blocked} robots, {failed} failed/empty')
    return cards, notes


# New gift-card shops (Bitrefill first, then CoinCards and the others).
import giftcard_shops as _giftcard_shops
_giftcard_shops.register(sys.modules[__name__])
crawl_bitrefill = _giftcard_shops.crawl_bitrefill
crawl_coincards = _giftcard_shops.crawl_coincards
crawl_cardstorm = _giftcard_shops.crawl_cardstorm
crawl_aceb = _giftcard_shops.crawl_aceb
crawl_digitalcoingifts = _giftcard_shops.crawl_digitalcoingifts
crawl_gyft = _giftcard_shops.crawl_gyft

CRAWLERS = {
    'crawl_coinsbee': crawl_coinsbee,
    'crawl_cryptorefills': crawl_cryptorefills,
    'crawl_spendcrypto': crawl_spendcrypto,
    'crawl_satoshee': crawl_satoshee,
    'crawl_traingift': crawl_traingift,
    'crawl_usebitcoin': crawl_usebitcoin,
    'crawl_woo_digital': crawl_woo_digital,
    'crawl_subo': crawl_subo,
    'crawl_bitrefill': crawl_bitrefill,
    'crawl_coincards': crawl_coincards,
    'crawl_cardstorm': crawl_cardstorm,
    'crawl_aceb': crawl_aceb,
    'crawl_digitalcoingifts': crawl_digitalcoingifts,
    'crawl_gyft': crawl_gyft,
}

def write_output(shops_out, all_cards, elapsed, partial=False):
    brands = dedupe_brands(all_cards)
    cat_c = Counter(c['category'] for c in all_cards)
    ctry_c = Counter((c.get('country') or c.get('countryCode') or 'Unknown') for c in all_cards)
    payload = {
        'generatedAt': now_iso(),
        'generatedAtStockholm': stockholm_now(),
        'elapsedSeconds': elapsed,
        'partial': bool(partial),
        'categories': list(CATEGORIES),
        'shopCount': len(shops_out),
        'cardCount': len(all_cards),
        'brandCount': len(brands),
        'uniqueBrands': len({b['brandKey'] for b in brands}),
        'countsByCategory': dict(cat_c.most_common()),
        'countsByCountry': dict(ctry_c.most_common()),
        'shops': shops_out,
        'brands': brands,
        'cards': all_cards,
    }
    dest = (B / 'data' / 'giftcards.partial.json') if partial else OUT
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + '.tmp')
    with open(tmp, 'w') as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, default=str)
        f.write('\n')
    os.replace(tmp, dest)
    if not partial:
        report = {
            'generatedAt': payload['generatedAt'],
            'elapsedSeconds': elapsed,
            'shops': shops_out,
            'cardCount': len(all_cards),
            'brandCount': len(brands),
            'uniqueBrands': payload['uniqueBrands'],
            'countsByCategory': payload['countsByCategory'],
            'countsByCountryTop15': ctry_c.most_common(15),
            'blocked': [s for s in shops_out if s.get('status') not in ('ok',) and not s.get('cards')],
            'output': str(OUT),
            'bytes': OUT.stat().st_size,
        }
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        json.dump(report, open(REPORT, 'w'), indent=2, ensure_ascii=False, default=str)
        emit_shards(payload)
    return payload, cat_c, ctry_c, brands

# -------------------- assemble --------------------

SHARD_DIR = B / 'app' / 'data' / 'giftcards'

def emit_shards(payload):
    """Write compact per-country shards + a filter index for the site API.
    The full 30MB giftcards.json stays in data/ and is never shipped to the client."""
    import shutil
    dest = SHARD_DIR
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / 'offers').mkdir(exist_ok=True)

    index = []
    offers_by_cc = defaultdict(list)
    for seq, b in enumerate(payload.get('brands') or []):
        offers = b.get('offers') or []
        pays = sorted({(o.get('payment') or '') for o in offers if o.get('payment')})
        def image_rank(url: str) -> int:
            u = (url or '').lower()
            if u.startswith('/gift-cards/'):
                return -1
            if 'cdn.bitrefill.com' in u:
                return 0
            if 'cdn.cryptorefills.com' in u:
                return 1
            if 'coinsbee.com' in u:
                return 9  # many of these 404; try other shops first
            return 5
        imgs, seen_img = [], set()
        for o in offers:
            im = o.get('image') or ''
            if im and im not in seen_img:
                seen_img.add(im)
                imgs.append(im)
        imgs.sort(key=image_rank)
        curs = [o.get('currency') for o in offers if o.get('currency')]
        cur = curs[0] if curs and len(set(curs)) == 1 else (curs[0] if curs else '')
        mins, maxs = [], []
        for o in offers:
            if o.get('currency') and cur and o.get('currency') != cur:
                continue
            if o.get('priceMin') is not None:
                mins.append(o['priceMin'])
            dens = o.get('denominations') or []
            if dens:
                mins.append(min(dens))
                maxs.append(max(dens))
            if o.get('priceMax') is not None:
                maxs.append(o['priceMax'])
        cc = (b.get('countryCode') or 'XX').upper()
        rid = f"{b.get('brandKey') or 'x'}--{cc}"
        row = {
            'id': rid,
            'brand': b.get('brand') or '',
            'brandKey': b.get('brandKey') or '',
            'category': b.get('category') or 'Other',
            'country': b.get('country') or '',
            'countryCode': cc if cc != 'XX' else '',
            'image': imgs[0] if imgs else '',
            'images': imgs[:6],
            'shopCount': b.get('shopCount') or len({o.get('shopId') for o in offers}),
            'currency': cur,
            'priceMin': min(mins) if mins else None,
            'priceMax': max(maxs) if maxs else None,
            'payments': [p for p in pays if p],
            'seq': seq,
        }
        flags = [(o.get('stock') or '') for o in offers]
        if flags and all(f == 'out' for f in flags):
            row['stock'] = 'out'
        elif 'in' in flags:
            row['stock'] = 'in'
        elif 'preorder' in flags:
            row['stock'] = 'preorder'
        index.append(row)
        slim = []
        for o in offers:
            slim.append({
                'shopId': o.get('shopId') or '',
                'shopName': o.get('shopName') or '',
                'shopUrl': o.get('shopUrl') or '',
                'payment': o.get('payment') or '',
                'title': o.get('title') or '',
                'productUrl': o.get('productUrl') or '',
                'currency': o.get('currency') or '',
                'denominations': o.get('denominations') or [],
                'priceMin': o.get('priceMin'),
                'priceMax': o.get('priceMax'),
                'image': o.get('image') or '',
            })
            if (o.get('stock') or '') in ('in', 'out', 'preorder'):
                slim[-1]['stock'] = o['stock']
        offers_by_cc[cc].append({
            'id': rid,
            'brand': row['brand'],
            'category': row['category'],
            'country': row['country'],
            'countryCode': row['countryCode'],
            'offers': slim,
        })

    meta = {
        'generatedAt': payload.get('generatedAt'),
        'generatedAtStockholm': payload.get('generatedAtStockholm'),
        'categories': payload.get('categories') or list(CATEGORIES),
        'cardCount': payload.get('cardCount'),
        'brandCount': payload.get('brandCount'),
        'uniqueBrands': payload.get('uniqueBrands'),
        'countsByCategory': payload.get('countsByCategory') or {},
        'countries': [
            {'code': next((r['countryCode'] for r in index if r['country'] == name and r['countryCode']), ''),
             'name': name, 'count': count}
            for name, count in (payload.get('countsByCountry') or {}).items()
        ],
        'globalCodes': ['WW', 'ROW'],
        'regionalGroups': {
            'EU': 'AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK'.split(),
            'GCC': 'AE SA KW QA BH OM'.split(),
            'NAC': 'US CA MX'.split(),
        },
    }
    # fill missing country codes from index
    name_to_code = {}
    for r in index:
        if r['country'] and r['countryCode']:
            name_to_code[r['country']] = r['countryCode']
    for c in meta['countries']:
        if not c['code']:
            c['code'] = name_to_code.get(c['name'] or '', '')

    def dump(path, obj):
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + '.tmp')
        with open(tmp, 'w') as f:
            json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, path)

    dump(dest / 'meta.json', meta)
    dump(dest / 'index.json', index)
    for cc, rows in offers_by_cc.items():
        safe = re.sub(r'[^A-Z0-9]', '', cc or 'XX') or 'XX'
        dump(dest / 'offers' / f'{safe}.json', rows)
    total = sum(f.stat().st_size for f in dest.rglob('*.json'))
    print(f'  wrote shards under {dest} ({total} bytes, {len(offers_by_cc)} offer files, {len(index)} index rows)', flush=True)


def dedupe_brands(cards):
    groups = defaultdict(list)
    for c in cards:
        key = (norm_brand(c['brand']) or c['brand'].lower(), (c.get('countryCode') or c.get('country') or '').upper())
        groups[key].append(c)
    brands = []
    for (nb, cc), rows in groups.items():
        # pick a display brand: shortest clean name, prefer one without TLD leftovers
        names = [r['brand'] for r in rows if r.get('brand')]
        names.sort(key=lambda n: (len(n), n.lower()))
        brand = names[0] if names else nb
        cats = Counter(r['category'] for r in rows if r.get('category'))
        category = cats.most_common(1)[0][0] if cats else 'Other'
        country = rows[0].get('country') or ''
        offers = []
        seen_shop = set()
        for r in rows:
            k = (r['shopId'], r['productUrl'])
            if k in seen_shop:
                continue
            seen_shop.add(k)
            off = {
                'shopId': r['shopId'],
                'shopName': r['shopName'],
                'shopUrl': r['shopUrl'],
                'payment': r['payment'],
                'title': r['title'],
                'productUrl': r['productUrl'],
                'currency': r.get('currency') or '',
                'denominations': r.get('denominations') or [],
                'priceMin': r.get('priceMin'),
                'priceMax': r.get('priceMax'),
                'image': r.get('image') or '',
            }
            if (r.get('stock') or '') in ('in', 'out', 'preorder'):
                off['stock'] = r['stock']
            offers.append(off)
        brands.append({
            'brand': brand,
            'brandKey': nb,
            'category': category,
            'country': country,
            'countryCode': rows[0].get('countryCode') or '',
            'offers': offers,
            'shopCount': len({o['shopId'] for o in offers}),
        })
    brands.sort(key=lambda b: (-b['shopCount'], b['brand'].lower(), b.get('country') or ''))
    return brands


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='', help='comma-separated shop keys (coinsbee,cryptorefills,...)')
    ap.add_argument('--skip', default='', help='comma-separated shop keys to skip')
    args = ap.parse_args()
    only = {x.strip().lower() for x in args.only.split(',') if x.strip()}
    skip = {x.strip().lower() for x in args.skip.split(',') if x.strip()}

    LOCK.parent.mkdir(parents=True, exist_ok=True)
    lock_f = open(LOCK, 'w')
    try:
        import fcntl
        fcntl.flock(lock_f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print('another gift-card crawl is already running; exiting', flush=True)
        return 0

    t0 = time.time()
    shops_out = []
    all_cards = []
    blocked = []
    sess = session()

    todo = [sh for sh in SHOPS if (not only or sh['key'] in only) and sh['key'] not in skip]
    print(f'gift-card crawl starting ({len(todo)} shops) at {stockholm_now()}', flush=True)

    # When this run does not include every shop, keep previously written
    # cards and shop stats so `--only bitrefill` cannot wipe the other catalogs.
    if only or skip:
        prev_path = OUT if OUT.exists() else (B / 'data' / 'giftcards.partial.json')
        if prev_path.exists():
            try:
                prev = json.load(open(prev_path))
            except Exception as e:
                prev = None
                print(f'  could not load previous catalog from {prev_path}: {e}', flush=True)
            if prev:
                keep_keys = {sh['key'] for sh in SHOPS} - {sh['key'] for sh in todo}
                keep_ids = {sh['id'] for sh in SHOPS if sh['key'] in keep_keys}
                keep_names = {sh['name'] for sh in SHOPS if sh['key'] in keep_keys}
                for rec in prev.get('shops') or []:
                    if rec.get('key') in keep_keys:
                        shops_out.append(rec)
                kept_cards = 0
                for c in prev.get('cards') or []:
                    if c.get('shopId') in keep_ids or c.get('shopName') in keep_names:
                        all_cards.append(c)
                        kept_cards += 1
                print(f'  kept {kept_cards} existing cards from {len(shops_out)} shops not in this run', flush=True)

    for sh in todo:
        start = time.time()
        base = origin(sh['website']) + '/'
        print(f'\n== {sh["name"]} {sh["website"]} ({sh["payment"]}) ==', flush=True)
        try:
            rules = load_robots(sess, base)
        except Exception as e:
            rules = {'delay': DEFAULT_DELAY, 'disallows': []}
            print(f'  robots load failed: {e}; using defaults', flush=True)
        # honour delay except when it would stall the job
        if rules.get('delay', 0) > MAX_CRAWL_DELAY:
            blocked.append({'shop': sh['name'], 'reason': f'crawl-delay {rules["delay"]}s exceeds cap'})
            shops_out.append({**{k: sh[k] for k in ('key', 'id', 'name', 'website', 'payment', 'estimate_note')},
                              'status': 'skipped-delay', 'cards': 0, 'seconds': 0, 'notes': [f'crawl-delay {rules["delay"]}']})
            print('  skipped (crawl-delay too large)', flush=True)
            continue
        fn = CRAWLERS[sh['crawler']]
        try:
            cards, notes = fn(sess, sh, rules)
        except Exception as e:
            cards, notes = [], [f'exception: {type(e).__name__}: {e}']
            print(f'  ERROR {e}', flush=True)
        elapsed = round(time.time() - start, 1)
        # filter empties
        cards = [c for c in cards if c.get('brand') and c.get('productUrl')]
        all_cards.extend(cards)
        status = 'ok' if cards else 'empty'
        if any('robots' in (n or '').lower() and 'blocked' in (n or '').lower() for n in notes):
            blocked.append({'shop': sh['name'], 'reason': '; '.join(notes)})
        shops_out.append({
            'key': sh['key'], 'id': sh['id'], 'name': sh['name'],
            'website': sh['website'], 'payment': sh['payment'],
            'estimate_note': sh.get('estimate_note') or '',
            'status': status, 'cards': len(cards),
            'uniqueBrands': len({norm_brand(c['brand']) for c in cards}),
            'seconds': elapsed, 'notes': notes,
        })
        print(f'  -> {len(cards)} cards in {elapsed}s | {"; ".join(notes)[:300]}', flush=True)
        # Write a partial file after each shop so a long crawl can be resumed
        # and a nightly run is not lost if the box restarts mid-job.
        write_output(shops_out, all_cards, elapsed=round(time.time() - t0, 1), partial=True)

    elapsed = round(time.time() - t0, 1)
    payload, cat_c, ctry_c, brands = write_output(shops_out, all_cards, elapsed, partial=False)
    # drop the partial once the final file is in place
    try:
        (B / 'data' / 'giftcards.partial.json').unlink()
    except FileNotFoundError:
        pass

    print('\n======== gift-card crawl report ========')
    print(f'shops covered: {sum(1 for x in shops_out if x["cards"])}/{len(shops_out)}')
    print(f'total cards (shop offerings): {len(all_cards)}')
    print(f'unique brands (deduped brand+country rows): {len(brands)}')
    print(f'unique brand names: {payload["uniqueBrands"]}')
    print('per category:')
    for k, v in cat_c.most_common():
        print(f'  {k}: {v}')
    print('top 15 countries:')
    for k, v in ctry_c.most_common(15):
        print(f'  {k}: {v}')
    if blocked:
        print('blocked:')
        for b in blocked:
            print(f'  {b}')
    print(f'elapsed: {elapsed}s ({elapsed/60:.1f} min)')
    print(f'wrote {OUT} ({OUT.stat().st_size} bytes)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
