#!/usr/bin/env python3
"""Audit product catalogs for every test-site shop.

Writes results/catalog_audit.csv with platform and miss-reason
for shops that have 0 products, or far fewer than the live site shows.
Does not invent counts: site_estimate comes from a public API or a sitemap
or from product cards actually present in the shop's HTML.
"""
from __future__ import annotations
import _paths  # noqa: E402
import csv, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crawl import get
from crawl_platforms import (
    detect_platform, parse_html_cards, products_from_html_markup,
    is_product_url, is_product_sitemap, _ok_json, _ok_html,
)
from refresh_products import (
    B, shop_list, origin, load_robots, allowed, polite, MAX_CRAWL_DELAY, OUT,
)

DEST = Path((_paths.RESULTS_S + '/catalog_audit.csv'))
FIELDS = [
    'id', 'name', 'website', 'country', 'category',
    'current_products', 'current_priced', 'current_src',
    'platform', 'miss_reason', 'site_estimate', 'http_status',
    'robots_delay', 'notes',
]

SERVICE_HINT = re.compile(
    r'\b(funds*)?(funds*)?|'  # placeholder
    r'(funds*)?',
    re.I,
)
# Categories / descriptions that usually mean there is no product catalog
SERVICE_CAT = {
    'services', 'service', 'charity', 'non-profit', 'nonprofit', 'fund',
    'travel', 'flights', 'hotels', 'booking', 'directory', 'exchange',
    'atm', 'education', 'media',
}
SERVICE_TEXT = re.compile(
    r'\b(book a (flight|table|room)|crowdfund|donation|donate|non-?profit|'
    r'flight search|airline ticket|meeting rooms?|clinic|telehealth|'
    r'email service|vpn service|saas\b|software as a service|'
    r'lightning address|wallet app|mobile app only)\b',
    re.I,
)


def current_counts(lid):
    p = OUT / f'{lid}.json'
    if not p.exists():
        return 0, 0, 'no-file', ''
    try:
        data = json.loads(p.read_text())
    except Exception:
        return 0, 0, 'bad-file', ''
    items = data.get('items') or []
    n = len(items)
    priced = sum(1 for it in items if isinstance(it, list) and len(it) > 6 and it[6])
    return n, priced, data.get('src') or '', data.get('base') or ''


def guess_service(shop, html=''):
    cat = (shop.get('category') or '').lower()
    blob = ' '.join([
        shop.get('name') or '', shop.get('description') or '', cat,
        (html or '')[:1500],
    ])
    if SERVICE_TEXT.search(blob):
        return True
    if cat in SERVICE_CAT and not re.search(r'product|shop|store|buy', blob, re.I):
        return True
    return False


def probe(shop):
    lid = shop['id']
    name = shop.get('name') or ''
    website = (shop.get('website') or '').strip()
    country = (shop.get('country') or {}).get('name') if isinstance(shop.get('country'), dict) else (shop.get('country') or '')
    category = shop.get('category') or ''
    n, priced, src, base_saved = current_counts(lid)
    base = origin(website) or origin(base_saved)
    row = {
        'id': lid, 'name': name, 'website': website, 'country': country,
        'category': category, 'current_products': n, 'current_priced': priced,
        'current_src': src, 'platform': src if src in ('shopify', 'woo', 'sitemap') else '',
        'miss_reason': '', 'site_estimate': '', 'http_status': '',
        'robots_delay': '', 'notes': '',
    }
    if n >= 200:
        row['miss_reason'] = 'capped-at-200' if n == 200 else 'ok'
        row['platform'] = src or row['platform'] or 'unknown'
        if n == 200:
            row['notes'] = 'catalog cap is 200 products per shop'
        return row
    if n > 8 and src in ('shopify', 'woo') and priced > 0:
        row['miss_reason'] = 'ok'
        row['platform'] = src
        return row

    # Live probe for empty, low-count, sitemap-unpriced, or missing file
    if not base:
        row['miss_reason'] = 'no-website'
        row['notes'] = 'listing has no usable website URL'
        return row

    from curl_cffi import requests as cr
    s = cr.Session()
    notes = []
    platform = row['platform']
    estimate = None
    status = ''
    try:
        rules = load_robots(s, base + '/')
        delay = rules.get('delay') or 0
        row['robots_delay'] = delay
        if delay > MAX_CRAWL_DELAY:
            row['miss_reason'] = 'robots-delay'
            row['notes'] = f'crawl-delay {delay}s exceeds {MAX_CRAWL_DELAY}s cap; skipped'
            return row

        home = base + '/'
        html = ''
        if not allowed(rules, home):
            row['miss_reason'] = 'robots-blocked'
            row['notes'] = 'robots.txt disallows the homepage'
            return row
        r = polite(s, home, rules, timeout=20)
        if isinstance(r, str):
            row['miss_reason'] = 'robots-blocked' if r == 'robots' else r
            row['notes'] = f'homepage fetch: {r}'
            return row
        if isinstance(r, Exception):
            err = type(r).__name__ + ': ' + str(r)
            row['http_status'] = 'error'
            row['miss_reason'] = 'timeout' if 'timeout' in err.lower() or 'timed out' in err.lower() else 'fetch-error'
            row['notes'] = err[:200]
            return row
        status = str(getattr(r, 'status_code', ''))
        row['http_status'] = status
        final = getattr(r, 'url', '') or home
        html = _ok_html(r) if status == '200' else (r.text or '')
        if status in ('401', '403', '429', '503'):
            # still try to detect platform from a short body
            platform = detect_platform(html, getattr(r, 'headers', None), final) or platform
            row['platform'] = platform or 'unknown'
            row['miss_reason'] = 'http-blocked'
            row['notes'] = f'homepage HTTP {status}'
            return row
        if status and status != '200':
            notes.append(f'homepage HTTP {status}')
        platform = detect_platform(html, getattr(r, 'headers', None), final) or platform
        # shortlink
        host = urlparse(website).netloc.lower()
        if any(h in host for h in ('tinyurl.com', 'bit.ly', 't.co', 'goo.gl')):
            notes.append('shortlink listing URL')

        # Count cards / markup on the homepage (real, not invented)
        cards = []
        try:
            cards = products_from_html_markup(html, home) + parse_html_cards(html, home)
            # unique paths
            seen = set()
            uniq = []
            for it in cards:
                k = (it[1] or '').split('?')[0].rstrip('/').lower()
                if k and k not in seen:
                    seen.add(k)
                    uniq.append(it)
            cards = uniq
        except Exception as e:
            notes.append(f'html-parse {type(e).__name__}')
            cards = []
        html_n = len(cards)

        # Public API totals (only when the endpoint actually returns a list)
        api_n = None
        api_name = ''
        def try_json(path, key_products=True):
            url = urljoin(home, path)
            if not allowed(rules, url):
                return None, 'robots'
            resp = polite(s, url, rules, accept_json=True, timeout=15)
            return _ok_json(resp), getattr(resp, 'status_code', None) if not isinstance(resp, (str, Exception)) else resp

        if platform in ('shopify', '') or n == 0:
            j, st = try_json('/products.json?limit=1&page=1')
            if isinstance(j, dict) and isinstance(j.get('products'), list) and j['products']:
                # no total key; peek page size via a larger page later only if needed
                j2, _ = try_json('/products.json?limit=250&page=1')
                if isinstance(j2, dict) and isinstance(j2.get('products'), list):
                    api_n = len(j2['products'])
                    if api_n == 250:
                        notes.append('shopify /products.json has at least 250')
                    api_name = 'shopify'
                    platform = platform or 'shopify'
            elif st in (401, 403) or st == 'robots':
                notes.append(f'shopify products.json {st}')

        if api_n is None and platform in ('woocommerce', 'wordpress', ''):
            j, st = try_json('/wp-json/wc/store/v1/products?per_page=1')
            if isinstance(j, list) and j:
                # total header if we can
                url = urljoin(home, '/wp-json/wc/store/v1/products?per_page=1')
                resp = polite(s, url, rules, accept_json=True, timeout=15)
                total = None
                if not isinstance(resp, (str, Exception)):
                    total = resp.headers.get('X-WP-Total') or resp.headers.get('x-wp-total')
                api_n = int(total) if total and str(total).isdigit() else len(j)
                api_name = 'woocommerce'
                platform = platform or 'woocommerce'
            elif st in (401, 403) or st == 'robots':
                notes.append(f'woo store api {st}')

        # sitemap estimate
        sm_n = None
        if api_n is None and (n == 0 or src == 'sitemap' or html_n):
            try:
                from crawl import sitemap as crawl_sitemap
                if allowed(rules, urljoin(home, '/sitemap.xml')) or allowed(rules, urljoin(home, '/robots.txt')):
                    urls = crawl_sitemap(s, home) or []
                    prod_urls = []
                    for u in urls:
                        if isinstance(u, (list, tuple)):
                            u = u[0]
                        if isinstance(u, str) and is_product_url(u, from_product_sitemap=is_product_sitemap(u)):
                            prod_urls.append(u)
                    if prod_urls:
                        sm_n = len(prod_urls)
                        notes.append(f'sitemap product URLs {sm_n}')
            except Exception as e:
                notes.append(f'sitemap {type(e).__name__}')

        if api_n is not None:
            estimate = api_n
        elif html_n:
            estimate = html_n
        elif sm_n:
            estimate = sm_n
        if estimate is not None:
            row['site_estimate'] = estimate

        row['platform'] = platform or (api_name or 'unknown')

        # Miss reason
        if guess_service(shop, html) and not estimate and n == 0:
            row['miss_reason'] = 'no-catalog'
            notes.append('looks like a service/booking/donation site with no product catalog')
        elif n == 0:
            if 'tinyurl.com' in host or 'bit.ly' in host:
                row['miss_reason'] = 'shortlink'
            elif api_name and estimate:
                row['miss_reason'] = 'json-missed'  # API works now; previous crawl missed it
                notes.append(f'{api_name} API currently lists ~{estimate} products')
            elif any('products.json 401' in x or 'products.json 403' in x or 'woo store api 401' in x or 'woo store api 403' in x or 'robots' in x for x in notes):
                row['miss_reason'] = 'json-blocked'
            elif html_n:
                row['miss_reason'] = 'custom-html'
                notes.append(f'homepage has {html_n} product cards/markup the previous Shopify/Woo/sitemap crawl missed')
            elif sm_n and n == 0:
                row['miss_reason'] = 'sitemap-path-mismatch'
                notes.append('sitemap has product-like URLs that the previous path filter dropped')
            elif platform in ('shopify', 'woocommerce') and api_n is None:
                row['miss_reason'] = 'json-404'
                notes.append('platform detected but public product JSON was empty or missing')
            elif not html and status == '200':
                row['miss_reason'] = 'spa-no-ssr'
            else:
                row['miss_reason'] = 'unknown'
        else:
            # we have some products; is it far fewer than the site shows?
            if estimate and estimate >= max(n * 2, n + 8) and n < 200:
                row['miss_reason'] = 'underfilled'
                notes.append(f'site shows ~{estimate} vs catalog {n}')
            elif src == 'sitemap' and priced == 0 and n <= 8:
                row['miss_reason'] = 'sitemap-unpriced' if not html_n else 'underfilled'
            else:
                row['miss_reason'] = 'ok'
        row['notes'] = '; '.join(notes)[:400]
        return row
    except Exception as e:
        row['miss_reason'] = row['miss_reason'] or 'fetch-error'
        row['notes'] = f'{type(e).__name__}: {e}'[:200]
        row['platform'] = platform or row['platform'] or 'unknown'
        return row
    finally:
        try:
            s.close()
        except Exception:
            pass


def main():
    shops, vet = shop_list()
    print(f'audit {len(shops)} shops', flush=True)
    rows = []
    # Full live probe only where it matters; well-filled Shopify/Woo shops are classified locally
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(probe, s): s for s in shops}
        done = 0
        for fut in as_completed(futs):
            row = fut.result()
            rows.append(row)
            done += 1
            if done % 25 == 0 or row['miss_reason'] not in ('ok', 'capped-at-200'):
                print(f"  {done}/{len(shops)} n={row['current_products']} {row['miss_reason'] or '-'} {row['platform'] or '-'} {row['name'][:40]}", flush=True)
    rows.sort(key=lambda r: (r['name'] or '').lower())
    DEST.parent.mkdir(parents=True, exist_ok=True)
    with DEST.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, '') for k in FIELDS})
    from collections import Counter
    c = Counter(r['miss_reason'] or 'unset' for r in rows)
    print('Wrote', DEST)
    print('reasons', dict(c))
    print('empty', sum(1 for r in rows if int(r['current_products'] or 0) == 0))
    print('underfilled', c.get('underfilled', 0))


if __name__ == '__main__':
    main()
