#!/usr/bin/env python3
"""Fill missing Bitrefill prices from public product-page JSON-LD.

Never invents a number. Ignores on-page XBT/BTC slider ranges. Respects
robots.txt. Results are cached under data/giftcards-cache/bitrefill/prices.json
so the nightly crawl can reuse them.
"""
from __future__ import annotations

import _paths  # noqa: E402
import json
import os
import re
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(_paths.ROOT_S)
sys.path.insert(0, str(ROOT / 'tools'))

import crawl_giftcards as cg  # noqa: E402

CACHE_DIR = ROOT / 'data' / 'giftcards-cache' / 'bitrefill'
CACHE_PATH = CACHE_DIR / 'prices.json'
LOG = ROOT / 'logs' / 'bitrefill-price-fill.log'
OUT = ROOT / 'data' / 'giftcards.json'
WORKERS = 6
TIMEOUT = 20

# Prefer a major English catalog when picking a representative URL for a slug.
PREF_CC = ['us', 'gb', 'de', 'fr', 'se', 'ca', 'au', 'nl', 'es', 'it']


def log(msg: str):
    line = f'{datetime.now().strftime("%Y-%m-%d %H:%M:%S")} {msg}'
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, 'a') as f:
        f.write(line + '\n')


def now_iso():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def load_cache() -> dict:
    if CACHE_PATH.exists():
        try:
            return json.loads(CACHE_PATH.read_text())
        except Exception:
            pass
    return {'byUrl': {}, 'bySlug': {}}


def save_cache(cache: dict):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CACHE_PATH.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(cache, ensure_ascii=False, separators=(',', ':')))
    tmp.replace(CACHE_PATH)


def slug_of(url: str) -> str:
    m = re.search(r'/en/(?:gift-cards|recharge)/([^/]+)/?$', url or '')
    return m.group(1) if m else ''


def cc_of(url: str) -> str:
    m = re.search(r'https://www\.bitrefill\.com/([a-z]{2})/', url or '')
    return m.group(1) if m else ''


def parse_product(html: str) -> dict | None:
    """Return prices from schema.org JSON-LD only. Never from XBT ranges."""
    if not html:
        return None
    product = None
    for raw in re.findall(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html, re.I | re.S,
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
                g = obj['@graph']
                stack.extend(g if isinstance(g, list) else [g])
                continue
            typ = obj.get('@type')
            typ_s = ' '.join(typ) if isinstance(typ, list) else (typ or '')
            if typ_s and 'Product' in typ_s:
                product = obj
                break
        if product:
            break
    if not product:
        return None
    offers = product.get('offers')
    dens, currency = [], ''
    pmin = pmax = None
    availability = ''
    items = []
    if isinstance(offers, dict):
        currency = offers.get('priceCurrency') or ''
        availability = offers.get('availability') or ''
        pmin = cg.money(offers.get('lowPrice'))
        pmax = cg.money(offers.get('highPrice'))
        inner = offers.get('offers') or []
        if isinstance(inner, list):
            items = inner
        elif isinstance(inner, dict):
            items = [inner]
    elif isinstance(offers, list):
        items = offers
    for off in items:
        if not isinstance(off, dict):
            continue
        currency = currency or (off.get('priceCurrency') or '')
        availability = availability or (off.get('availability') or '')
        n = cg.money(off.get('price'))
        if n is not None:
            dens.append(n)
    if dens:
        lo, hi = min(dens), max(dens)
        pmin = lo if pmin is None else pmin
        pmax = hi if pmax is None else pmax
    # Reject BTC/XBT/sats — those are not the gift-card face value.
    if (currency or '').upper() in {'XBT', 'BTC', 'SATS', 'XSAT'}:
        return {
            'ok': False, 'reason': f'json-ld currency is {currency}',
            'name': product.get('name') or '', 'fetchedAt': now_iso(),
        }
    pmin, pmax = cg.normalize_price_pair(pmin, pmax)
    avail_s = str(availability)
    # A lone OutOfStock "1" in a generic currency is a common stub, not a face value.
    if 'OutOfStock' in avail_s and (not dens or dens == [1]) and pmin == 1 and (pmax is None or pmax == 1):
        return {
            'ok': False, 'reason': 'out-of-stock stub price 1',
            'name': product.get('name') or '', 'availability': avail_s,
            'fetchedAt': now_iso(),
        }
    if pmin is None and pmax is None and not dens:
        return {
            'ok': False, 'reason': 'json-ld had no numeric prices',
            'name': product.get('name') or '', 'fetchedAt': now_iso(),
        }
    img = ''
    image = product.get('image')
    if isinstance(image, list) and image:
        image = image[0]
    if isinstance(image, dict):
        img = image.get('url') or ''
    elif isinstance(image, str):
        img = image
    return {
        'ok': True,
        'priceMin': pmin,
        'priceMax': pmax,
        'currency': currency,
        'denominations': dens if 1 < len(set(dens)) <= 30 else (dens if len(dens) == 1 else []),
        'name': product.get('name') or '',
        'image': img,
        'availability': avail_s,
        'fetchedAt': now_iso(),
    }


def pick_rep(urls: list[str]) -> str:
    by_cc = {cc_of(u): u for u in urls}
    for cc in PREF_CC:
        if cc in by_cc:
            return by_cc[cc]
    return urls[0]


def fetch_one(url: str, rules) -> tuple[str, dict]:
    sess = cg.session()
    try:
        if not cg.allowed(rules, url):
            return url, {'ok': False, 'reason': 'robots', 'fetchedAt': now_iso()}
        r = sess.get(
            url, timeout=TIMEOUT, allow_redirects=True,
            impersonate=os.environ.get('IMP', 'chrome'), max_redirects=8,
            headers={'Accept-Language': 'en-US,en;q=0.9'},
        )
        if getattr(r, 'status_code', 0) != 200:
            return url, {'ok': False, 'reason': f'http {getattr(r, "status_code", 0)}', 'fetchedAt': now_iso()}
        rec = parse_product(r.text or '')
        if not rec:
            return url, {'ok': False, 'reason': 'no product json-ld', 'fetchedAt': now_iso()}
        return url, rec
    except Exception as e:
        return url, {'ok': False, 'reason': f'error:{type(e).__name__}', 'fetchedAt': now_iso()}


def cache_fresh(rec: dict, max_age=14 * 86400) -> bool:
    ts = rec.get('fetchedAt') or ''
    try:
        dt = datetime.strptime(ts, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).total_seconds() < max_age
    except Exception:
        return False


def fill_prices(cards: list, rules=None, sess=None) -> tuple[int, int, dict]:
    """Update Bitrefill cards in place. Returns (updated, failed, notes)."""
    bit = [c for c in cards if (c.get('shopName') == 'Bitrefill' or (c.get('shopUrl') or '').find('bitrefill.com') >= 0)]
    unpriced = [c for c in bit if c.get('priceMin') is None and c.get('priceMax') is None]
    notes = {'bitrefill': len(bit), 'unpricedBefore': len(unpriced)}
    if not unpriced:
        return 0, 0, notes

    if rules is None:
        s = sess or cg.session()
        try:
            rules = cg.load_robots(s, 'https://www.bitrefill.com/')
        except Exception:
            rules = {'delay': 0.35, 'disallows': []}

    cache = load_cache()
    by_url = cache.setdefault('byUrl', {})

    # Group unpriced rows by slug
    groups = defaultdict(list)
    for c in unpriced:
        slug = slug_of(c.get('productUrl') or '')
        if slug:
            groups[slug].append(c)
    notes['uniqueSlugs'] = len(groups)

    # Representative URL per slug, plus a second country for multi-country slugs.
    to_fetch = []
    second = []
    for slug, rows in groups.items():
        urls = [r['productUrl'] for r in rows]
        # reuse fresh cache
        cached_ok = [u for u in urls if u in by_url and by_url[u].get('ok') and cache_fresh(by_url[u])]
        if cached_ok:
            continue
        # any fresh ok cache for this slug?
        if any(by_url.get(u, {}).get('ok') and cache_fresh(by_url[u]) for u in urls):
            continue
        rep = pick_rep(urls)
        if rep not in by_url or not cache_fresh(by_url[rep]):
            to_fetch.append(rep)
        if len(urls) > 1:
            other = next((u for u in urls if u != rep and (u not in by_url or not cache_fresh(by_url[u]))), None)
            if other:
                second.append((slug, other, rep))

    fetch_list = list(dict.fromkeys(to_fetch + [o for _, o, _ in second]))
    notes['toFetch'] = len(fetch_list)
    log(f'bitrefill prices: {len(unpriced)} unpriced rows, {len(groups)} slugs, fetching {len(fetch_list)} product pages with {WORKERS} workers')

    done = ok_n = fail_n = 0
    if fetch_list:
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(fetch_one, u, rules) for u in fetch_list]
            for fut in as_completed(futs):
                url, rec = fut.result()
                by_url[url] = rec
                done += 1
                if rec.get('ok'):
                    ok_n += 1
                else:
                    fail_n += 1
                if done % 200 == 0 or done == len(fetch_list):
                    log(f'  fetched {done}/{len(fetch_list)} ok={ok_n} fail={fail_n}')
                    save_cache(cache)
        save_cache(cache)

    # For multi-country slugs whose two samples disagree, fetch the rest.
    disagree = []
    for slug, rows in groups.items():
        urls = [r['productUrl'] for r in rows]
        if len(urls) < 2:
            continue
        recs = [(u, by_url.get(u)) for u in urls if by_url.get(u) and by_url[u].get('ok')]
        if len(recs) < 2:
            # only one (or zero) fetched; if one ok, we'll treat as slug-global unless we queued a second that failed
            continue
        keys = {(r.get('currency'), r.get('priceMin'), r.get('priceMax')) for _, r in recs}
        if len(keys) > 1:
            missing = [u for u in urls if u not in by_url or not by_url[u].get('ok')]
            disagree.extend(missing)
    disagree = list(dict.fromkeys(disagree))
    if disagree:
        log(f'  {len(disagree)} extra URLs to fetch because prices differ by country for the same slug')
        done = ok2 = fail2 = 0
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(fetch_one, u, rules) for u in disagree]
            for fut in as_completed(futs):
                url, rec = fut.result()
                by_url[url] = rec
                done += 1
                if rec.get('ok'):
                    ok2 += 1
                else:
                    fail2 += 1
                if done % 200 == 0 or done == len(disagree):
                    log(f'  extra {done}/{len(disagree)} ok={ok2} fail={fail2}')
                    save_cache(cache)
        save_cache(cache)
    notes['disagreeExtra'] = len(disagree)

    # Apply: exact URL first; if slug-global (all fetched samples agree, or only one sample and no disagreement), apply to all.
    updated = 0
    skipped_blank = 0
    for slug, rows in groups.items():
        url_recs = {r['productUrl']: by_url.get(r['productUrl']) for r in rows}
        ok_recs = [(u, rec) for u, rec in url_recs.items() if rec and rec.get('ok')]
        price_keys = {(rec.get('currency'), rec.get('priceMin'), rec.get('priceMax')) for _, rec in ok_recs}
        slug_global = len(ok_recs) >= 1 and len(price_keys) == 1
        # If we only fetched one URL of many and never confirmed a second, still apply
        # when the SKU is clearly the same path slug (international catalog). The second
        # fetch is what would have split price_keys if they differed.
        shared = None
        if slug_global:
            shared = ok_recs[0][1]
        for row in rows:
            rec = url_recs.get(row['productUrl']) if url_recs.get(row['productUrl']) and url_recs[row['productUrl']].get('ok') else shared
            if not rec or not rec.get('ok'):
                skipped_blank += 1
                continue
            row['priceMin'] = rec.get('priceMin')
            row['priceMax'] = rec.get('priceMax')
            if rec.get('currency') and not row.get('currency'):
                row['currency'] = rec['currency']
            if rec.get('denominations') and not row.get('denominations'):
                row['denominations'] = rec['denominations']
            # Prefer the product-page title/name when ours was slug-derived
            if rec.get('name') and (not row.get('title') or row.get('source') == 'sitemap'):
                name = rec['name']
                row['title'] = name
                brand = re.sub(r'\s+gift\s*cards?\s*$', '', name, flags=re.I).strip() or name
                if row.get('source') == 'sitemap' or not row.get('brand'):
                    row['brand'] = brand
            if rec.get('image') and not row.get('image'):
                row['image'] = rec['image']
            src = row.get('source') or ''
            if 'product-jsonld' not in src:
                row['source'] = (src + '+product-jsonld').strip('+')
            updated += 1
    notes['updated'] = updated
    notes['stillUnpriced'] = skipped_blank
    log(f'bitrefill prices applied: {updated} rows, {skipped_blank} still unpriced')
    return updated, skipped_blank, notes


def apply_stock(cards: list, cache: dict | None = None) -> dict:
    """Set stock on Bitrefill cards from cached product-page JSON-LD availability.

    Exact product URL wins. The same slug is applied to every country only when
    every cached sample for that slug agrees (or there is a single sample).
    Records that failed the price parse still count when they include availability
    (e.g. OutOfStock stub price 1). No signal means the row is left unchanged.
    """
    import stock as stocklib
    cache = cache or load_cache()
    by_url = cache.get('byUrl') or {}
    # availability by slug from cache
    by_slug = defaultdict(list)
    for u, rec in by_url.items():
        if not isinstance(rec, dict):
            continue
        st = stocklib.norm_avail(rec.get('availability') or '')
        if not st:
            continue
        sl = slug_of(u)
        if sl:
            by_slug[sl].append((u, st))

    slug_stock = {}
    for sl, rows in by_slug.items():
        flags = {st for _, st in rows}
        if len(flags) == 1:
            slug_stock[sl] = next(iter(flags))

    updated = 0
    exact = 0
    via_slug = 0
    for c in cards:
        url = c.get('productUrl') or ''
        if 'bitrefill.com' not in url and c.get('shopName') != 'Bitrefill':
            continue
        rec = by_url.get(url) or {}
        st = stocklib.norm_avail((rec or {}).get('availability') or '') if rec else ''
        if st:
            exact += 1
        else:
            sl = slug_of(url)
            st = slug_stock.get(sl) or ''
            if st:
                via_slug += 1
        if st in ('in', 'out', 'preorder'):
            if c.get('stock') != st:
                c['stock'] = st
                updated += 1
            else:
                # already set, still counts as covered
                pass
    notes = {
        'bitrefillStockUpdated': updated,
        'bitrefillStockExactUrl': exact,
        'bitrefillStockViaSlug': via_slug,
        'bitrefillStockCachedSignals': sum(1 for rec in by_url.values() if isinstance(rec, dict) and rec.get('availability')),
    }
    log(f"bitrefill stock applied: updated={updated} exactUrl={exact} viaSlug={via_slug}")
    return notes


def main():
    log('=== fill_bitrefill_prices start ===')
    if not OUT.exists():
        log(f'missing {OUT}')
        return 1
    data = json.loads(OUT.read_text())
    cards = data.get('cards') or []
    before = sum(1 for c in cards if c.get('shopName') == 'Bitrefill' and (c.get('priceMin') is not None or c.get('priceMax') is not None))
    updated, still, notes = fill_prices(cards)
    after = sum(1 for c in cards if c.get('shopName') == 'Bitrefill' and (c.get('priceMin') is not None or c.get('priceMax') is not None))
    notes['bitrefillPricedBefore'] = before
    notes['bitrefillPricedAfter'] = after
    if updated:
        from collections import Counter
        brands = cg.dedupe_brands(cards)
        cat_c = Counter(c['category'] for c in cards)
        ctry_c = Counter((c.get('country') or c.get('countryCode') or 'Unknown') for c in cards)
        data['cards'] = cards
        data['brands'] = brands
        data['brandCount'] = len(brands)
        data['uniqueBrands'] = len({b['brandKey'] for b in brands})
        data['countsByCategory'] = dict(cat_c.most_common())
        data['countsByCountry'] = dict(ctry_c.most_common())
        data['cardCount'] = len(cards)
        data['generatedAt'] = cg.now_iso()
        data['generatedAtStockholm'] = cg.stockholm_now()
        data['bitrefillPriceFill'] = notes
        tmp = OUT.with_suffix('.json.tmp')
        with open(tmp, 'w') as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=str)
            f.write('\n')
        tmp.replace(OUT)
        log(f'wrote {OUT} ({OUT.stat().st_size} bytes)')
        cg.emit_shards(data)
    else:
        log('no prices applied; leaving giftcards.json unchanged')
    log(f'done priced {before} -> {after}; notes={notes}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
