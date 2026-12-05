"""Crawlers for gift-card shops added after the original nine.

Imported from crawl_giftcards after helpers are defined (call-time use only
to avoid a circular import). Public catalog pages and sitemaps only; no paid
APIs. Respect robots.txt.
"""
from __future__ import annotations

import _paths  # noqa: E402
import json
import os
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlparse

# Filled at register() time from crawl_giftcards.
cg = None

CACHE = Path((_paths.ROOT_S + '/data/giftcards-cache'))

# Category listing slugs on Bitrefill (not products).
BITREFILL_CAT_SLUGS = {
    'food', 'apparel', 'home', 'esim', 'esims', 'refill', 'recharge', 'pin',
    'games', 'travel', 'payment-cards', 'electronics', 'department-stores',
    'online-marketplaces', 'transportation', 'entertainment', 'gasoline',
    'ai', 'multi-brand', 'bundles', 'sports-n-outdoors', 'gifts',
    'health-beauty', 'food-delivery', 'gift-cards', 'phones', 'shopping',
}

BITREFILL_SKIP_TYPES = {'esim', 'esims', 'flights', 'stays', 'hotels'}

# Trailing slug tokens that are country labels, not part of the brand.
_COUNTRY_SLUG_TAIL = {
    'usa', 'us', 'uk', 'gb', 'eu', 'europe', 'intl', 'international', 'global',
    'worldwide', 'ww', 'latam', 'apac', 'emea',
}


def register(mod):
    global cg
    cg = mod


def _imp():
    return os.environ.get('IMP', 'chrome')


def _get(url, timeout=30, headers=None):
    sess = cg.session()
    kw = dict(timeout=timeout, allow_redirects=True, impersonate=_imp(), max_redirects=8)
    if headers:
        kw['headers'] = headers
    return sess.get(url, **kw)


def _extract_json_objects(text, required_keys=('slug', 'name')):
    """Walk braces and keep objects that look like Bitrefill product records."""
    out = []
    start = 0
    needle = '"baseName":' if 'baseName' in required_keys or True else '"slug":'
    while True:
        i = text.find('"baseName":', start)
        if i < 0:
            break
        b = text.rfind('{', 0, i)
        if b < 0:
            start = i + 1
            continue
        depth = 0
        in_str = False
        esc = False
        ended = False
        for j, ch in enumerate(text[b:], b):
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
                    raw = text[b:j + 1]
                    try:
                        obj = json.loads(raw)
                    except Exception:
                        obj = None
                    if isinstance(obj, dict) and all(obj.get(k) for k in required_keys):
                        out.append(obj)
                    start = j + 1
                    ended = True
                    break
        if not ended:
            start = i + 1
    return out


def _pretty_slug(slug: str) -> str:
    parts = [p for p in (slug or '').split('-') if p]
    while parts:
        last = parts[-1].lower()
        if last in _COUNTRY_SLUG_TAIL or (len(last) == 2 and last.isalpha() and last in cg.COUNTRY_NAME):
            parts.pop()
            continue
        # three-letter country-ish tails already in the set; also drop 'sweden' etc.
        if last in {v.lower().replace(' ', '') for v in cg.COUNTRY_NAME.values()} or last in {
            n.lower().replace(' ', '') for n in cg.COUNTRY_NAME.values()
        }:
            parts.pop()
            continue
        break
    body = '-'.join(parts) or (slug or '')
    # amazon_com -> Amazon.com
    words = []
    for token in body.split('-'):
        if '_' in token:
            bits = token.split('_')
            # amazon_com -> Amazon.com
            if len(bits) == 2 and bits[1] in {'com', 'net', 'org', 'io', 'co', 'uk'}:
                words.append(bits[0].capitalize() + '.' + bits[1])
            else:
                words.append(' '.join((b.upper() if len(b) <= 2 else b.capitalize()) for b in bits if b))
        else:
            if token.isupper() or (len(token) <= 3 and token.isalpha()):
                words.append(token.upper() if len(token) <= 3 else token.capitalize())
            else:
                words.append(token.capitalize())
    return ' '.join(words).strip() or slug


def _bitrefill_image(slug: str) -> str:
    if not slug:
        return ''
    return f'https://cdn.bitrefill.com/primg/i1w192h192/{slug}.webp'


def _bitrefill_category(obj, url=''):
    if '/recharge/' in (url or '') or (obj or {}).get('type') in ('refill', 'pin'):
        typ = (obj or {}).get('type') or 'refill'
        return cg.categorize(typ, *(((obj or {}).get('categories') or [])), fallback='Mobile top-up')
    typ = (obj or {}).get('type') or ''
    cats = (obj or {}).get('categories') or []
    name = (obj or {}).get('baseName') or (obj or {}).get('name') or ''
    return cg.categorize(typ, *cats, name, fallback='Other')


def _parse_sitemap_locs(xml: str):
    return re.findall(r'<loc>\s*([^<\s]+)\s*</loc>', xml or '')


def crawl_bitrefill(s, shop, rules):
    cards, notes = [], []
    cache_dir = CACHE / 'bitrefill'
    cache_dir.mkdir(parents=True, exist_ok=True)

    idx = cg.fetch(s, 'https://www.bitrefill.com/sitemap.xml', rules, timeout=40)
    if idx == 'robots':
        return cards, ['robots blocked sitemap.xml']
    if not cg.ok(idx):
        return cards, [f'sitemap.xml failed: {getattr(idx, "status_code", idx)}']
    all_sitemaps = _parse_sitemap_locs(idx.text or '')
    # English catalog for every country: /{cc}/en/sitemap.xml
    en_maps = []
    for loc in all_sitemaps:
        m = re.search(r'https://www\.bitrefill\.com/([a-z]{2})/en/sitemap\.xml', loc)
        if m:
            en_maps.append((m.group(1), loc))
    notes.append(f'sitemap index had {len(all_sitemaps)} sitemaps, {len(en_maps)} English country sitemaps')
    if not en_maps:
        return cards, notes + ['no English country sitemaps found']

    # --- country sitemaps ---
    product_urls = []  # (cc, kind, slug, url)

    def one_sitemap(cc, loc):
        sess = cg.session()
        try:
            if not cg.allowed(rules, loc):
                return cc, 'robots', []
            r = sess.get(loc, timeout=25, allow_redirects=True, impersonate=_imp(), max_redirects=8)
            if getattr(r, 'status_code', 0) != 200:
                return cc, 'fail', []
            rows = []
            for u in _parse_sitemap_locs(r.text or ''):
                m = re.search(
                    r'https://www\.bitrefill\.com/([a-z]{2})/en/(gift-cards|recharge)/([^/]+)/?$',
                    u,
                )
                if not m:
                    continue
                cc2, kind, slug = m.group(1), m.group(2), m.group(3)
                if slug.lower() in BITREFILL_CAT_SLUGS:
                    continue
                rows.append((cc2, kind, slug, u if u.endswith('/') else u + '/'))
            return cc, 'ok', rows
        except Exception as e:
            return cc, f'fail:{e}', []

    workers = 8
    print(f'  bitrefill: fetching {len(en_maps)} country sitemaps with {workers} workers', flush=True)
    sm_fail = sm_robots = 0
    done = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(one_sitemap, cc, loc) for cc, loc in en_maps]
        for fut in as_completed(futs):
            cc, status, rows = fut.result()
            done += 1
            if status == 'ok':
                product_urls.extend(rows)
            elif status == 'robots':
                sm_robots += 1
            else:
                sm_fail += 1
            if done % 50 == 0 or done == len(en_maps):
                print(f'  bitrefill sitemaps {done}/{len(en_maps)}, {len(product_urls)} product urls, {sm_fail} failed, {sm_robots} robots', flush=True)
    notes.append(f'sitemaps: {len(product_urls)} gift-card/recharge URLs from {len(en_maps)} countries; {sm_robots} robots, {sm_fail} failed')

    # --- listing pages for names, prices, categories ---
    countries = sorted({cc for cc, _, _, _ in product_urls} | {cc for cc, _ in en_maps})
    listing_urls = []
    for cc in countries:
        listing_urls.append((cc, 'gift-cards', f'https://www.bitrefill.com/{cc}/en/gift-cards/'))
        listing_urls.append((cc, 'recharge', f'https://www.bitrefill.com/{cc}/en/recharge/'))

    meta_by_slug = {}

    def one_listing(cc, kind, url):
        cache_p = cache_dir / f'{cc}-{kind}.json'
        # Reuse a same-day cache (mtime within 24h) so a restart is cheap.
        if cache_p.exists() and (time.time() - cache_p.stat().st_mtime) < 24 * 3600:
            try:
                return cc, kind, 'cache', json.loads(cache_p.read_text())
            except Exception:
                pass
        sess = cg.session()
        try:
            if not cg.allowed(rules, url):
                return cc, kind, 'robots', []
            r = sess.get(url, timeout=30, allow_redirects=True, impersonate=_imp(), max_redirects=8,
                         headers={'Accept-Language': 'en-US,en;q=0.9'})
            if getattr(r, 'status_code', 0) != 200:
                return cc, kind, 'fail', []
            objs = _extract_json_objects(r.text or '')
            slim = []
            for o in objs:
                slim.append({
                    'slug': o.get('slug'),
                    'name': o.get('name') or '',
                    'baseName': o.get('baseName') or o.get('name') or '',
                    'type': o.get('type') or '',
                    'categories': o.get('categories') or [],
                    'countryCode': o.get('countryCode') or '',
                    'currency': o.get('currency') or '',
                    'range': o.get('range') or None,
                    'countries': o.get('countries') or [],
                })
            try:
                cache_p.write_text(json.dumps(slim, ensure_ascii=False, separators=(',', ':')))
            except Exception:
                pass
            return cc, kind, 'ok', slim
        except Exception as e:
            return cc, kind, f'fail:{e}', []

    print(f'  bitrefill: fetching {len(listing_urls)} country listing pages with 5 workers', flush=True)
    list_ok = list_fail = list_robots = list_cache = 0
    done = 0
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(one_listing, cc, kind, url) for cc, kind, url in listing_urls]
        for fut in as_completed(futs):
            cc, kind, status, objs = fut.result()
            done += 1
            if status in ('ok', 'cache'):
                if status == 'cache':
                    list_cache += 1
                else:
                    list_ok += 1
                for o in objs:
                    slug = o.get('slug')
                    if not slug:
                        continue
                    prev = meta_by_slug.get(slug)
                    # Prefer a record that has a price range.
                    if not prev or (o.get('range') and not (prev.get('range'))):
                        meta_by_slug[slug] = o
            elif status == 'robots':
                list_robots += 1
            else:
                list_fail += 1
            if done % 50 == 0 or done == len(listing_urls):
                print(f'  bitrefill listings {done}/{len(listing_urls)}, {len(meta_by_slug)} unique slugs in JSON, {list_ok} fetched, {list_cache} cache, {list_fail} failed', flush=True)
    notes.append(f'listing pages: {len(meta_by_slug)} unique product slugs ({list_ok} fetched, {list_cache} cache, {list_robots} robots, {list_fail} failed)')

    # Name fallback map: slug and slug-without-country-tail → display name
    name_by_slug = {}
    name_by_stem = {}
    type_by_stem = {}
    for slug, o in meta_by_slug.items():
        nm = (o.get('baseName') or o.get('name') or '').strip()
        if not nm:
            continue
        name_by_slug[slug] = nm
        stem = re.sub(r'-[a-z]{2,}$', '', slug)
        name_by_stem.setdefault(stem, nm)
        if o.get('type'):
            type_by_stem.setdefault(stem, o.get('type'))

    skipped_esim = 0
    seen = set()
    priced = 0
    for cc, kind, slug, url in product_urls:
        key = (cc.upper(), slug, kind)
        if key in seen:
            continue
        seen.add(key)
        meta = meta_by_slug.get(slug) or {}
        typ = (meta.get('type') or type_by_stem.get(re.sub(r'-[a-z]{2,}$', '', slug)) or '')
        if typ in BITREFILL_SKIP_TYPES or kind == 'esim':
            skipped_esim += 1
            continue
        if typ == 'esim':
            skipped_esim += 1
            continue
        name = (meta.get('baseName') or meta.get('name') or name_by_slug.get(slug)
                or name_by_stem.get(re.sub(r'-[a-z]{2,}$', '', slug))
                or _pretty_slug(slug))
        if typ in BITREFILL_SKIP_TYPES:
            skipped_esim += 1
            continue
        rng = meta.get('range') or {}
        pmin = cg.money(rng.get('min')) if rng else None
        pmax = cg.money(rng.get('max')) if rng else None
        pmin, pmax = cg.normalize_price_pair(pmin, pmax)
        if pmin is not None or pmax is not None:
            priced += 1
        currency = (meta.get('currency') or '') if meta else ''
        cc_u = cg.country_code(code=cc)
        country = cg.country_display(code=cc_u)
        cat = _bitrefill_category(meta if meta else {'type': typ or ('refill' if kind == 'recharge' else '')}, url)
        title = f'{name} Gift Card' if kind == 'gift-cards' and 'gift card' not in name.lower() else name
        if kind == 'recharge' and 'top' not in name.lower() and 'recharge' not in name.lower():
            title = f'{name} Mobile top-up'
        cards.append(cg.card(
            brand=name,
            title=title,
            category=cat,
            country=country,
            country_code_val=cc_u,
            currency=currency,
            denominations=[],
            price_min=pmin,
            price_max=pmax,
            product_url=url,
            shop=shop,
            image=_bitrefill_image(slug),
            source='sitemap+listing' if meta else 'sitemap',
        ))

    notes.append(f'emitted {len(cards)} cards ({priced} with a price range from listing JSON); skipped {skipped_esim} eSIM/out-of-scope')
    # Fill missing prices from cached / freshly fetched product-page JSON-LD.
    # Nightly pipeline.py full runs this crawler; the cache keeps the extra
    # fetches off the critical path after the first successful fill.
    try:
        from fill_bitrefill_prices import fill_prices, apply_stock
        n_upd, n_still, extra = fill_prices(cards, rules=rules)
        notes.append(f'product-page price fill: +{n_upd} priced, {n_still} still unpriced')
        priced = sum(1 for c in cards if c.get('priceMin') is not None or c.get('priceMax') is not None)
        stock_notes = apply_stock(cards)
        notes.append(
            'product-page stock fill: '
            f"{stock_notes.get('bitrefillStockUpdated', 0)} set "
            f"(exact {stock_notes.get('bitrefillStockExactUrl', 0)}, "
            f"slug {stock_notes.get('bitrefillStockViaSlug', 0)})"
        )
    except Exception as e:
        notes.append(f'product-page price fill skipped: {type(e).__name__}: {e}')
    # persist a slim cache of the mered catalog for restarts
    try:
        slim_path = cache_dir / 'cards-summary.json'
        slim_path.write_text(json.dumps({
            'cards': len(cards),
            'priced': priced,
            'countries': len({c.get('countryCode') for c in cards}),
            'slugs_with_meta': len(meta_by_slug),
        }))
    except Exception:
        pass
    return cards, notes


# -------------------- CoinCards / Cardstorm / ACEB / DigitalCoinGifts / Gyft --------------------

def _product_locs_from_sitemaps(s, shop, rules, sitemap_candidates, product_path_re):
    """Fetch sitemap index or product sitemaps; return product URLs."""
    urls, notes = [], []
    found = []
    for cand in sitemap_candidates:
        r = cg.fetch(s, cand, rules, timeout=30)
        if r == 'robots':
            notes.append(f'robots blocked {cand}')
            continue
        if not cg.ok(r):
            continue
        locs = _parse_sitemap_locs(r.text or '')
        found.append(cand)
        # If this is an index, follow child sitemaps that look like products.
        children = [u for u in locs if u.endswith('.xml') or 'sitemap' in u.lower()]
        if children:
            for child in children:
                if re.search(r'(product|gift|brand|shop|post|page|category|author|tag)', child, re.I) and \
                   re.search(r'(author|tag|page|attachment)', child, re.I) and 'product' not in child.lower():
                    continue
                cr = cg.fetch(s, child, rules, timeout=30)
                if cr == 'robots' or not cg.ok(cr):
                    continue
                locs.extend(_parse_sitemap_locs(cr.text or ''))
        for u in locs:
            if product_path_re.search(u):
                urls.append(u.split('#')[0].rstrip('/') + '/')
        if urls:
            break
    urls = list(dict.fromkeys(urls))
    notes.append(f'sitemaps tried={sitemap_candidates}; used={found}; product urls={len(urls)}')
    return urls, notes


def _jsonld_product(html_text):
    rows = []
    for raw in re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html_text or '', re.I | re.S,
    ):
        raw = raw.strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            obj = stack.pop()
            if isinstance(obj, list):
                stack.extend(obj)
                continue
            if not isinstance(obj, dict):
                continue
            if '@graph' in obj:
                stack.extend(obj['@graph'] if isinstance(obj['@graph'], list) else [obj['@graph']])
                continue
            typ = obj.get('@type')
            typ_s = ' '.join(typ) if isinstance(typ, list) else (typ or '')
            if typ_s and 'Product' in typ_s:
                rows.append(obj)
    return rows


def _offers_from_jsonld(prod):
    offers = prod.get('offers')
    dens, currency, pmin, pmax = [], '', None, None
    items = []
    if isinstance(offers, list):
        items = offers
    elif isinstance(offers, dict):
        typ = offers.get('@type') or ''
        if typ == 'AggregateOffer' or 'lowPrice' in offers or 'highPrice' in offers:
            currency = offers.get('priceCurrency') or ''
            pmin = cg.money(offers.get('lowPrice'))
            pmax = cg.money(offers.get('highPrice'))
            inner = offers.get('offers') or []
            if isinstance(inner, list):
                items = inner
        else:
            items = [offers]
    for off in items:
        if not isinstance(off, dict):
            continue
        currency = currency or off.get('priceCurrency') or ''
        n = cg.money(off.get('price'))
        if n is not None:
            dens.append(n)
    if dens:
        pmin = min(dens) if pmin is None else pmin
        pmax = max(dens) if pmax is None else pmax
    pmin, pmax = cg.normalize_price_pair(pmin, pmax)
    return dens, currency, pmin, pmax


def _woo_products(s, shop, rules, api_bases):
    """Woo Store API / WordPress products.json style lists."""
    all_p, notes = [], []
    for base in api_bases:
        page = 1
        got = 0
        while page <= 50:
            url = base
            if '{page}' in base:
                url = base.format(page=page)
            elif 'page=' in base:
                url = re.sub(r'page=\d+', f'page={page}', base)
            else:
                sep = '&' if '?' in base else '?'
                url = f'{base}{sep}page={page}&per_page=100'
            r = cg.fetch(s, url, rules, accept_json=True, timeout=30)
            if r == 'robots':
                notes.append(f'robots blocked {url}')
                break
            if not cg.ok(r):
                break
            try:
                data = r.json()
            except Exception:
                break
            items = data
            if isinstance(data, dict):
                items = data.get('products') or data.get('items') or data.get('data') or []
            if not isinstance(items, list) or not items:
                break
            all_p.extend([p for p in items if isinstance(p, dict)])
            got += len(items)
            if len(items) < 50:
                break
            page += 1
        if got:
            notes.append(f'{got} products from {base}')
            break
    return all_p, notes


def crawl_coincards(s, shop, rules):
    """CoinCards regional Woo catalogs (us, ca, uk, au, eu, …)."""
    cards, notes = [], []
    # Discover region sitemaps from the index if present.
    candidates = [
        'https://coincards.com/us/sitemap_index.xml',
        'https://coincards.com/ca/sitemap_index.xml',
        'https://coincards.com/uk/sitemap_index.xml',
        'https://coincards.com/au/sitemap_index.xml',
        'https://coincards.com/eu/sitemap_index.xml',
        'https://coincards.com/us/product-sitemap.xml',
        'https://coincards.com/ca/product-sitemap.xml',
        'https://coincards.com/uk/product-sitemap.xml',
        'https://coincards.com/au/product-sitemap.xml',
        'https://coincards.com/eu/product-sitemap.xml',
    ]
    # Collect from EVERY regional sitemap (not just the first that has URLs).
    url_re = re.compile(r'https?://(?:www\.)?coincards\.com/[a-z]{2}/product/[^\s<]+', re.I)
    urls, sn = [], []
    for cand in candidates:
        r = cg.fetch(s, cand, rules, timeout=30)
        if r == 'robots':
            sn.append(f'robots blocked {cand}')
            continue
        if not cg.ok(r):
            continue
        locs = _parse_sitemap_locs(r.text or '')
        children = [u for u in locs if 'sitemap' in u.lower() or u.endswith('.xml')]
        to_read = children or [cand]
        if children:
            # also keep product locs already on this page
            to_read = children
        pages = [cand] + children
        seen_p = set()
        for page in pages:
            if page in seen_p:
                continue
            seen_p.add(page)
            if page == cand:
                cr = r
            else:
                cr = cg.fetch(s, page, rules, timeout=30)
                if cr == 'robots' or not cg.ok(cr):
                    continue
            for u in _parse_sitemap_locs(cr.text or ''):
                if url_re.search(u):
                    urls.append(u.split('#')[0].rstrip('/') + '/')
    urls = list(dict.fromkeys(urls))
    sn.append(f'regional product sitemap urls={len(urls)}')
    notes.extend(sn)

    # Also try Woo store API per region.
    regions = [
        ('us', 'United States', 'US'),
        ('ca', 'Canada', 'CA'),
        ('uk', 'United Kingdom', 'GB'),
        ('au', 'Australia', 'AU'),
        ('eu', 'Europe', 'EU'),
    ]
    api_items = []
    for slug, _, _ in regions:
        items, an = _woo_products(s, shop, rules, [
            f'https://coincards.com/{slug}/wp-json/wc/store/products?per_page=100&page={{page}}',
            f'https://coincards.com/{slug}/wp-json/wc/store/v1/products?per_page=100&page={{page}}',
        ])
        for it in items:
            it['_region'] = slug
        api_items.extend(items)
        notes.extend(an)
        if items:
            print(f'  coincards {slug} api {len(items)}', flush=True)

    def region_of(url):
        m = re.search(r'coincards\.com/([a-z]{2})/', url)
        if m:
            return m.group(1)
        return ''

    region_meta = {s: (n, c) for s, n, c in regions}

    # Prefer API rows when present (prices, images, names).
    seen_urls = set()
    if api_items:
        for p in api_items:
            name = (p.get('name') or p.get('title') or '').strip()
            if not name:
                continue
            permalink = p.get('permalink') or p.get('url') or ''
            if not permalink and p.get('slug'):
                slug_r = p.get('_region') or 'us'
                permalink = f'https://coincards.com/{slug_r}/product/{p["slug"]}/'
            if not permalink:
                continue
            if permalink in seen_urls:
                continue
            seen_urls.add(permalink)
            prices = []
            if p.get('prices'):
                pr = p['prices']
                # Woo store API amounts are often in minor units
                for k in ('price', 'regular_price', 'sale_price'):
                    raw = pr.get(k)
                    if raw in (None, '', '0'):
                        continue
                    try:
                        minor = int(str(raw))
                        decs = int(pr.get('currency_minor_unit') or 2)
                        prices.append(minor / (10 ** decs) if decs else minor)
                    except Exception:
                        n = cg.money(raw)
                        if n is not None:
                            prices.append(n)
                currency = pr.get('currency_code') or ''
            else:
                currency = p.get('currency') or ''
                for k in ('price', 'regular_price', 'sale_price'):
                    n = cg.money(p.get(k))
                    if n is not None:
                        prices.append(n)
            pmin = min(prices) if prices else None
            pmax = max(prices) if prices else None
            pmin, pmax = cg.normalize_price_pair(pmin, pmax)
            imgs = p.get('images') or []
            img = ''
            if imgs and isinstance(imgs[0], dict):
                img = imgs[0].get('src') or imgs[0].get('thumbnail') or ''
            elif imgs and isinstance(imgs[0], str):
                img = imgs[0]
            cats = []
            for c in (p.get('categories') or []):
                if isinstance(c, dict):
                    cats.append(c.get('name') or c.get('slug') or '')
                else:
                    cats.append(str(c))
            slug_r = p.get('_region') or region_of(permalink)
            cname, ccode = region_meta.get(slug_r, ('', slug_r.upper()))
            if slug_r == 'eu':
                cname, ccode = 'Europe', 'EU'
            brand = re.sub(r'\s*(e-?gift|gift)\s*cards?\s*$', '', name, flags=re.I).strip() or name
            cards.append(cg.card(
                brand=brand, title=name,
                category=cg.categorize(*cats, name, fallback='Other'),
                country=cname or cg.country_display(code=ccode),
                country_code_val=cg.country_code(code=ccode) or ccode,
                currency=currency, denominations=prices,
                price_min=pmin, price_max=pmax,
                product_url=permalink, shop=shop, image=img, source='woo-store-api',
                stock=__import__('stock').from_payload(p),
            ))

    # Fill remaining sitemap URLs from product-page JSON-LD (threaded).
    missing = [u for u in urls if u.rstrip('/') + '/' not in seen_urls and u.rstrip('/') not in {x.rstrip('/') for x in seen_urls}]
    if missing:
        print(f'  coincards: fetching {len(missing)} sitemap product pages not in the API', flush=True)

        def one(url):
            sess = cg.session()
            try:
                if not cg.allowed(rules, url):
                    return url, 'robots', None
                r = sess.get(url, timeout=20, allow_redirects=True, impersonate=_imp(), max_redirects=8)
                if getattr(r, 'status_code', 0) != 200:
                    return url, 'fail', None
                prods = _jsonld_product(r.text or '')
                if not prods:
                    # og:title fallback
                    title = ''
                    m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', r.text or '', re.I)
                    if m:
                        title = m.group(1)
                    img = ''
                    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', r.text or '', re.I)
                    if m:
                        img = m.group(1)
                    if not title:
                        return url, 'empty', None
                    return url, 'ok', {'name': title, 'image': img, 'offers': None, 'raw': None}
                prod = prods[0]
                dens, currency, pmin, pmax = _offers_from_jsonld(prod)
                img = prod.get('image')
                if isinstance(img, list):
                    img = img[0] if img else ''
                if isinstance(img, dict):
                    img = img.get('url') or ''
                return url, 'ok', {
                    'name': prod.get('name') or '',
                    'image': img or '',
                    'dens': dens, 'currency': currency, 'pmin': pmin, 'pmax': pmax,
                    'brand': (prod.get('brand') or {}).get('name') if isinstance(prod.get('brand'), dict) else (prod.get('brand') or ''),
                }
            except Exception:
                return url, 'fail', None

        fail = 0
        done = 0
        with ThreadPoolExecutor(max_workers=5) as ex:
            futs = [ex.submit(one, u) for u in missing]
            for fut in as_completed(futs):
                url, status, rec = fut.result()
                done += 1
                if status != 'ok' or not rec:
                    fail += 1
                    continue
                name = rec.get('name') or rec.get('brand') or ''
                if not name:
                    fail += 1
                    continue
                name = re.sub(r'\s*[|\-–]\s*CoinCards.*$', '', name, flags=re.I).strip()
                brand = rec.get('brand') or re.sub(r'\s*(e-?gift|gift)\s*cards?\s*$', '', name, flags=re.I).strip() or name
                slug_r = region_of(url)
                cname, ccode = region_meta.get(slug_r, ('', (slug_r or '').upper()))
                cards.append(cg.card(
                    brand=brand, title=name,
                    category=cg.categorize(name, fallback='Other'),
                    country=cname or cg.country_display(code=ccode),
                    country_code_val=cg.country_code(code=ccode) or ccode,
                    currency=rec.get('currency') or '',
                    denominations=rec.get('dens') or [],
                    price_min=rec.get('pmin'), price_max=rec.get('pmax'),
                    product_url=url, shop=shop, image=rec.get('image') or '', source='json-ld',
                ))
                if done % 50 == 0 or done == len(missing):
                    print(f'  coincards products {done}/{len(missing)}, {fail} failed/empty', flush=True)
        notes.append(f'json-ld product pages: {len(missing)} fetched-or-attempted, {fail} failed/empty')

    notes.append(f'total coincards cards {len(cards)}')
    return cards, notes


def crawl_cardstorm(s, shop, rules):
    cards, notes = [], []
    candidates = [
        'https://cardstorm.io/sitemap_index.xml',
        'https://cardstorm.io/sitemap.xml',
        'https://cardstorm.io/product-sitemap.xml',
        'https://cardstorm.io/product-sitemap1.xml',
    ]
    url_re = re.compile(r'https?://(?:www\.)?cardstorm\.io/product-category/[^\s<]+', re.I)
    urls, sn = _product_locs_from_sitemaps(s, shop, rules, candidates, url_re)
    urls = [u for u in urls if '/product-category/' in u and not u.rstrip('/').endswith('/shop')]
    notes.extend(sn)
    notes.append(f'category-product urls kept={len(urls)}')
    items, an = _woo_products(s, shop, rules, [
        'https://cardstorm.io/wp-json/wc/store/products?per_page=100&page={page}',
        'https://cardstorm.io/wp-json/wc/store/v1/products?per_page=100&page={page}',
        'https://cardstorm.io/products.json?limit=250&page={page}',
    ])
    notes.extend(an)
    # Determine default country from the site if present later; leave blank if unknown.
    def add_from_woo(p, url_fallback=''):
        name = (p.get('name') or p.get('title') or '').strip()
        if not name:
            return
        permalink = p.get('permalink') or p.get('url') or url_fallback
        if not permalink:
            return
        prices, currency = [], ''
        if p.get('prices'):
            pr = p['prices']
            currency = pr.get('currency_code') or ''
            for k in ('price', 'regular_price', 'sale_price'):
                raw = pr.get(k)
                if raw in (None, '', '0'):
                    continue
                try:
                    minor = int(str(raw))
                    decs = int(pr.get('currency_minor_unit') or 2)
                    prices.append(minor / (10 ** decs) if decs else minor)
                except Exception:
                    n = cg.money(raw)
                    if n is not None:
                        prices.append(n)
        pmin = min(prices) if prices else None
        pmax = max(prices) if prices else None
        pmin, pmax = cg.normalize_price_pair(pmin, pmax)
        imgs = p.get('images') or []
        img = ''
        if imgs and isinstance(imgs[0], dict):
            img = imgs[0].get('src') or ''
        elif imgs and isinstance(imgs[0], str):
            img = imgs[0]
        cats = [c.get('name') or c.get('slug') or '' for c in (p.get('categories') or []) if isinstance(c, dict)]
        brand = re.sub(r'\s*(e-?gift|gift)\s*cards?\s*$', '', name, flags=re.I).strip() or name
        # Country often encoded in the product name (Amazon SE) — leave country blank if unknown.
        cards.append(cg.card(
            brand=brand, title=name,
            category=cg.categorize(*cats, name, fallback='Other'),
            country='', country_code_val='',
            currency=currency, denominations=prices, price_min=pmin, price_max=pmax,
            product_url=permalink, shop=shop, image=img, source='woo-store-api',
                stock=__import__('stock').from_payload(p),
        ))

    seen = set()
    for p in items:
        permalink = p.get('permalink') or ''
        if permalink:
            seen.add(permalink.rstrip('/'))
        add_from_woo(p)

    missing = [u for u in urls if u.rstrip('/') not in seen]
    if missing and len(missing) <= 4000:
        print(f'  cardstorm: fetching {len(missing)} product pages', flush=True)

        def one(url):
            sess = cg.session()
            try:
                if not cg.allowed(rules, url):
                    return url, 'robots', None
                r = sess.get(url, timeout=20, allow_redirects=True, impersonate=_imp(), max_redirects=8)
                if getattr(r, 'status_code', 0) != 200:
                    return url, 'fail', None
                prods = _jsonld_product(r.text or '')
                if not prods:
                    return url, 'empty', None
                prod = prods[0]
                dens, currency, pmin, pmax = _offers_from_jsonld(prod)
                img = prod.get('image')
                if isinstance(img, list):
                    img = img[0] if img else ''
                if isinstance(img, dict):
                    img = img.get('url') or ''
                return url, 'ok', {
                    'name': prod.get('name') or '',
                    'image': img or '', 'dens': dens, 'currency': currency,
                    'pmin': pmin, 'pmax': pmax,
                }
            except Exception:
                return url, 'fail', None

        fail = done = 0
        with ThreadPoolExecutor(max_workers=5) as ex:
            futs = [ex.submit(one, u) for u in missing]
            for fut in as_completed(futs):
                url, status, rec = fut.result()
                done += 1
                if status != 'ok' or not rec or not rec.get('name'):
                    fail += 1
                    continue
                name = rec['name']
                brand = re.sub(r'\s*(e-?gift|gift)\s*cards?\s*$', '', name, flags=re.I).strip() or name
                cards.append(cg.card(
                    brand=brand, title=name,
                    category=cg.categorize(name, fallback='Other'),
                    country='', country_code_val='',
                    currency=rec.get('currency') or '', denominations=rec.get('dens') or [],
                    price_min=rec.get('pmin'), price_max=rec.get('pmax'),
                    product_url=url, shop=shop, image=rec.get('image') or '', source='json-ld',
                ))
        notes.append(f'json-ld product pages {done}, {fail} failed/empty')
    notes.append(f'total cardstorm cards {len(cards)}')
    return cards, notes



def _country_from_slug_tail(slug: str):
    """Map a trailing country token in a product slug to an ISO code. Empty if unknown."""
    if not slug:
        return '', ''
    s = slug.lower().strip('/')
    s = re.sub(r'\.(html?)$', '', s)
    parts = re.split(r'[-_]', s)
    aliases = {
        'usa': 'US', 'us': 'US', 'unitedstates': 'US',
        'uk': 'GB', 'gb': 'GB', 'unitedkingdom': 'GB', 'greatbritain': 'GB',
        'eu': 'EU', 'europe': 'EU', 'worldwide': 'WW', 'global': 'WW',
        'international': 'WW', 'intl': 'WW',
    }
    # exact country names without spaces/hyphens
    name_map = {}
    for code, name in cg.COUNTRY_NAME.items():
        key = re.sub(r'[^a-z0-9]', '', name.lower())
        name_map[key] = 'GB' if code == 'UK' else code
        name_map[code.lower()] = 'GB' if code == 'UK' else code
    name_map.update(aliases)
    for n in (3, 2, 1):
        if len(parts) >= n:
            tail = ''.join(parts[-n:])
            if tail in name_map:
                cc = name_map[tail]
                return cg.country_display(code=cc) or cc, cc
    return '', ''


def crawl_aceb(s, shop, rules):
    """English /giftcards/{slug} URLs only (es/fr/de are the same products)."""
    cards, notes = [], []
    candidates = [
        'https://aceb.com/sitemap.xml',
        'https://aceb.com/sitemap-products-1.xml',
        'https://aceb.com/sitemap-products-2.xml',
    ]
    url_re = re.compile(r'^https://aceb\.com/giftcards/([^/\s]+)/?$', re.I)
    urls, sn = [], []
    for cand in candidates:
        r = cg.fetch(s, cand, rules, timeout=30)
        if r == 'robots':
            sn.append(f'robots blocked {cand}')
            continue
        if not cg.ok(r):
            continue
        locs = _parse_sitemap_locs(r.text or '')
        # follow product sitemaps from the index
        pages = [cand]
        for loc in locs:
            if re.search(r'sitemap-products-\d+\.xml$', loc):
                pages.append(loc)
        seen_p = set()
        for page in pages:
            if page in seen_p:
                continue
            seen_p.add(page)
            if page == cand:
                cr = r
            else:
                cr = cg.fetch(s, page, rules, timeout=30)
                if cr == 'robots' or not cg.ok(cr):
                    continue
            for u in _parse_sitemap_locs(cr.text or ''):
                m = url_re.match(u.rstrip('/') )
                if not m:
                    # allow missing trailing slash variants
                    m = url_re.match(u if u.endswith('/') else u + '/') or url_re.match(u)
                if m or url_re.match(u) or url_re.match(u.rstrip('/')):
                    urls.append(u if u.endswith('/') else u + '/')
    urls = list(dict.fromkeys(u if u.endswith('/') else u + '/' for u in urls if url_re.match(u.rstrip('/')) or url_re.match(u)))
    # filter strictly
    urls = [u for u in urls if re.match(r'^https://aceb\.com/giftcards/[^/]+/$', u)]
    notes.extend(sn)
    notes.append(f'english /giftcards/ urls={len(urls)}')
    print(f'  aceb: fetching {len(urls)} English gift-card pages', flush=True)

    def one(url):
        sess = cg.session()
        try:
            if not cg.allowed(rules, url):
                return url, 'robots', None
            r = sess.get(url, timeout=20, allow_redirects=True, impersonate=_imp(), max_redirects=8)
            if getattr(r, 'status_code', 0) != 200:
                return url, 'fail', None
            text = r.text or ''
            prods = _jsonld_product(text)
            name, img, dens, currency, pmin, pmax = '', '', [], '', None, None
            if prods:
                prod = prods[0]
                name = prod.get('name') or ''
                dens, currency, pmin, pmax = _offers_from_jsonld(prod)
                img = prod.get('image')
                if isinstance(img, list):
                    img = img[0] if img else ''
                if isinstance(img, dict):
                    img = img.get('url') or ''
            if not name:
                m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', text, re.I)
                name = m.group(1) if m else ''
            if not img:
                m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', text, re.I)
                img = m.group(1) if m else ''
            if not name:
                return url, 'empty', None
            name = re.sub(r'\s*[|\-–]\s*ACEB.*$', '', name, flags=re.I).strip()
            slug = url.rstrip('/').split('/')[-1]
            country, cc = _country_from_slug_tail(slug)
            return url, 'ok', {
                'name': name, 'image': img or '', 'dens': dens, 'currency': currency,
                'pmin': pmin, 'pmax': pmax, 'country': country, 'cc': cc,
            }
        except Exception:
            return url, 'fail', None

    fail = done = 0
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(one, u) for u in urls]
        for fut in as_completed(futs):
            url, status, rec = fut.result()
            done += 1
            if status != 'ok' or not rec or not rec.get('name'):
                fail += 1
            else:
                name = rec['name']
                brand = re.sub(r'\s*(e-?gift|gift)\s*cards?\s*$', '', name, flags=re.I).strip() or name
                cards.append(cg.card(
                    brand=brand, title=name,
                    category=cg.categorize(name, fallback='Other'),
                    country=rec.get('country') or '',
                    country_code_val=rec.get('cc') or '',
                    currency=rec.get('currency') or '',
                    denominations=rec.get('dens') or [],
                    price_min=rec.get('pmin'), price_max=rec.get('pmax'),
                    product_url=url, shop=shop, image=rec.get('image') or '', source='json-ld',
                ))
            if done % 200 == 0 or done == len(urls):
                print(f'  aceb products {done}/{len(urls)}, {len(cards)} cards, {fail} failed/empty', flush=True)
    notes.append(f'json-ld pages {done}, {fail} failed/empty, cards {len(cards)}')
    return cards, notes



def crawl_digitalcoingifts(s, shop, rules):
    """Prefer English Woo products / English store URLs; skip translated duplicates."""
    cards, notes = [], []
    items, an = _woo_products(s, shop, rules, [
        'https://digitalcoingifts.com/en/wp-json/wc/store/v1/products?per_page=100&page={page}',
        'https://digitalcoingifts.com/en/wp-json/wc/store/products?per_page=100&page={page}',
        'https://digitalcoingifts.com/wp-json/wc/store/v1/products?per_page=100&page={page}',
        'https://digitalcoingifts.com/wp-json/wc/store/products?per_page=100&page={page}',
    ])
    notes.extend(an)
    seen = set()
    for p in items:
        name = (p.get('name') or p.get('title') or '').strip()
        permalink = p.get('permalink') or p.get('url') or ''
        if not name or not permalink:
            continue
        # Prefer English permalinks when several locales exist
        if re.search(r'digitalcoingifts\.com/(es|pt|de|it|pl|ro|bg|ar|tr|uk|ary|fr)/', permalink):
            continue
        seen.add(permalink.rstrip('/'))
        prices, currency = [], ''
        if p.get('prices'):
            pr = p['prices']
            currency = pr.get('currency_code') or ''
            for k in ('price', 'regular_price', 'sale_price'):
                raw = pr.get(k)
                if raw in (None, '', '0'):
                    continue
                try:
                    minor = int(str(raw))
                    decs = int(pr.get('currency_minor_unit') or 2)
                    prices.append(minor / (10 ** decs) if decs else minor)
                except Exception:
                    n = cg.money(raw)
                    if n is not None:
                        prices.append(n)
        pmin, pmax = cg.normalize_price_pair(min(prices) if prices else None, max(prices) if prices else None)
        imgs = p.get('images') or []
        img = (imgs[0].get('src') if imgs and isinstance(imgs[0], dict) else (imgs[0] if imgs else '')) or ''
        brand = re.sub(r'\s*(e-?gift|gift)\s*cards?\s*$', '', name, flags=re.I).strip() or name
        cards.append(cg.card(
            brand=brand, title=name, category=cg.categorize(name, fallback='Other'),
            country='', country_code_val='', currency=currency,
            denominations=prices, price_min=pmin, price_max=pmax,
            product_url=permalink, shop=shop, image=img, source='woo-store-api',
                stock=__import__('stock').from_payload(p),
        ))

    # Fallback: English category/store pages → product links → JSON-LD
    if not cards:
        seeds = [
            'https://digitalcoingifts.com/en/store/',
            'https://digitalcoingifts.com/en/gaming-gift-card/',
            'https://digitalcoingifts.com/en/prepaid-card-refill/',
        ]
        r = cg.fetch(s, 'https://digitalcoingifts.com/product-sitemap.xml', rules, timeout=30)
        if cg.ok(r):
            for u in _parse_sitemap_locs(r.text or ''):
                if re.match(r'https://digitalcoingifts\.com/en/[^/]+/?$', u) and '/en/store' not in u:
                    seeds.append(u if u.endswith('/') else u + '/')
        seeds = list(dict.fromkeys(seeds))
        product_urls = []
        for seed in seeds:
            rr = cg.fetch(s, seed, rules, timeout=25)
            if rr == 'robots' or not cg.ok(rr):
                continue
            for href in re.findall(r'href=["\'](https://digitalcoingifts\.com/en/[^"\']+)["\']', rr.text or '', re.I):
                path = href.rstrip('/')
                # product-ish: /en/category/slug/ (3+ segments)
                if path.count('/') >= 5 and not re.search(r'/(cart|checkout|account|tag|store)/?$', path):
                    product_urls.append(path + '/')
        product_urls = list(dict.fromkeys(product_urls))
        notes.append(f'html fallback: {len(seeds)} category pages, {len(product_urls)} product-like links')
        print(f'  digitalcoingifts: fetching {len(product_urls)} product-like pages', flush=True)

        def one(url):
            sess = cg.session()
            try:
                if not cg.allowed(rules, url):
                    return url, 'robots', None
                r = sess.get(url, timeout=20, allow_redirects=True, impersonate=_imp(), max_redirects=8)
                if getattr(r, 'status_code', 0) != 200:
                    return url, 'fail', None
                prods = _jsonld_product(r.text or '')
                if not prods:
                    return url, 'empty', None
                prod = prods[0]
                dens, currency, pmin, pmax = _offers_from_jsonld(prod)
                img = prod.get('image')
                if isinstance(img, list):
                    img = img[0] if img else ''
                if isinstance(img, dict):
                    img = img.get('url') or ''
                return url, 'ok', {'name': prod.get('name') or '', 'image': img or '',
                                   'dens': dens, 'currency': currency, 'pmin': pmin, 'pmax': pmax}
            except Exception:
                return url, 'fail', None

        fail = done = 0
        with ThreadPoolExecutor(max_workers=5) as ex:
            futs = [ex.submit(one, u) for u in product_urls]
            for fut in as_completed(futs):
                url, status, rec = fut.result()
                done += 1
                if status != 'ok' or not rec or not rec.get('name'):
                    fail += 1
                    continue
                name = rec['name']
                brand = re.sub(r'\s*(e-?gift|gift)\s*cards?\s*$', '', name, flags=re.I).strip() or name
                if url.rstrip('/') in seen:
                    continue
                seen.add(url.rstrip('/'))
                cards.append(cg.card(
                    brand=brand, title=name, category=cg.categorize(name, fallback='Other'),
                    country='', country_code_val='', currency=rec.get('currency') or '',
                    denominations=rec.get('dens') or [], price_min=rec.get('pmin'), price_max=rec.get('pmax'),
                    product_url=url, shop=shop, image=rec.get('image') or '', source='json-ld',
                ))
        notes.append(f'json-ld pages {done}, {fail} failed/empty')
    notes.append(f'total digitalcoingifts cards {len(cards)}')
    return cards, notes


def crawl_gyft(s, shop, rules):
    """Gyft public catalog. Bitcoin checkout was previously down; /bitcoin currently 500
    and the homepage bitcoin badge is commented out. Still crawl brands if the catalog is up."""
    cards, notes = [], []
    sitemap = 'https://www.gyft.com/sitemaps/sitemap.xml'
    r = cg.fetch(s, sitemap, rules, timeout=30)
    if r == 'robots':
        return cards, ['robots blocked sitemaps/sitemap.xml']
    if not cg.ok(r):
        # fallback homepage probe
        home = cg.fetch(s, 'https://www.gyft.com/', rules, timeout=20)
        if not cg.ok(home):
            return cards, [f'sitemap failed: {getattr(r, "status_code", r)}; homepage failed: {getattr(home, "status_code", home)}']
        text = home.text or ''
        if re.search(r'down due to maintenance|resuming operations|currently down', text, re.I):
            return cards, ['homepage still down for maintenance; catalog not crawled']
        return cards, [f'sitemap failed: {getattr(r, "status_code", r)}; homepage up but no sitemap']
    locs = _parse_sitemap_locs(r.text or '')
    urls = []
    for u in locs:
        if re.match(r'https://www\.gyft\.com/buy-gift-cards/[^/]+/?$', u):
            urls.append(u if u.endswith('/') else u + '/')
    urls = list(dict.fromkeys(urls))
    notes.append(f'sitemap locs={len(locs)}, brand pages={len(urls)}')
    # payment evidence
    home = cg.fetch(s, 'https://www.gyft.com/', rules, timeout=20)
    if cg.ok(home):
        if re.search(r'<!--\s*<li><a[^>]+/bitcoin/', home.text or '', re.I):
            notes.append('homepage bitcoin payment badge is HTML-commented out')
        btc = cg.fetch(s, 'https://www.gyft.com/bitcoin', rules, timeout=15)
        if not cg.ok(btc):
            notes.append(f'/bitcoin returned {getattr(btc, "status_code", btc)}; bitcoin checkout not confirmed')
        else:
            notes.append(f'/bitcoin returned {btc.status_code}')
    print(f'  gyft: fetching {len(urls)} brand pages', flush=True)

    def one(url):
        sess = cg.session()
        try:
            if not cg.allowed(rules, url):
                return url, 'robots', None
            r = sess.get(url, timeout=20, allow_redirects=True, impersonate=_imp(), max_redirects=8)
            if getattr(r, 'status_code', 0) != 200:
                return url, 'fail', None
            text = r.text or ''
            prods = _jsonld_product(text)
            name, img, dens, currency, pmin, pmax = '', '', [], '', None, None
            if prods:
                prod = prods[0]
                name = prod.get('name') or ''
                dens, currency, pmin, pmax = _offers_from_jsonld(prod)
                img = prod.get('image')
                if isinstance(img, list):
                    img = img[0] if img else ''
                if isinstance(img, dict):
                    img = img.get('url') or ''
            if not name:
                m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', text, re.I)
                name = m.group(1) if m else ''
            if not img:
                m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', text, re.I)
                img = m.group(1) if m else ''
            if not img:
                # 2026-12-04: Gyft brand pages have no JSON-LD/og image but show <img class="merchant-image" src=...>
                m = re.search(r'<img[^>]+class=["\'][^"\']*merchant-image[^"\']*["\'][^>]*?\ssrc=["\']([^"\']+)["\']', text, re.I) \
                    or re.search(r'<img[^>]+\ssrc=["\']([^"\']+)["\'][^>]+class=["\'][^"\']*merchant-image[^"\']*["\']', text, re.I)
                if m: img = m.group(1).replace('&amp;', '&')
            if not name:
                # last path segment
                slug = url.rstrip('/').split('/')[-1].replace('-', ' ')
                name = slug.title()
            name = re.sub(r'\s*[|\-–]\s*Gyft.*$', '', name, flags=re.I).strip()
            return url, 'ok', {'name': name, 'image': img or '', 'dens': dens,
                               'currency': currency, 'pmin': pmin, 'pmax': pmax}
        except Exception:
            return url, 'fail', None

    fail = done = 0
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = [ex.submit(one, u) for u in urls]
        for fut in as_completed(futs):
            url, status, rec = fut.result()
            done += 1
            if status != 'ok' or not rec or not rec.get('name'):
                fail += 1
                continue
            name = rec['name']
            brand = re.sub(r'\s*(e-?gift|gift)\s*cards?\s*$', '', name, flags=re.I).strip() or name
            cards.append(cg.card(
                brand=brand, title=name, category=cg.categorize(name, fallback='Other'),
                country='United States', country_code_val='US',
                currency=rec.get('currency') or '',
                denominations=rec.get('dens') or [],
                price_min=rec.get('pmin'), price_max=rec.get('pmax'),
                product_url=url, shop=shop, image=rec.get('image') or '', source='json-ld',
            ))
            if done % 50 == 0 or done == len(urls):
                print(f'  gyft products {done}/{len(urls)}, {len(cards)} cards, {fail} failed/empty', flush=True)
    notes.append(f'json-ld pages {done}, {fail} failed/empty, cards {len(cards)}')
    return cards, notes
