#!/usr/bin/env python3
"""Fill a missing shop currency from the shop's own page or API.

Never invents a currency or an amount. A price with no confirmed currency is
cleared so the site cannot show a bare number. Zero AI tokens.
"""
import _paths  # noqa: E402
import json, sys, time
from pathlib import Path
from urllib.parse import urljoin
sys.path.insert(0, (_paths.ROOT_S + '/tools'))
from refresh_products import load_robots, allowed, polite, origin, shopify_shop_market
from crawl_platforms import (
    currency_from_html, drop_prices_without_currency, enrich_listing_prices,
    jsonld_item, parse_jsonld_products, parse_microdata_products, parse_opengraph,
)
from curl_cffi import requests as cr

OUT = Path((_paths.ROOT_S + '/crawl/products'))
done = 0
updated = 0
cleared_shops = 0
cleared_prices = 0
failed = []


def _ok_html(r):
    if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
        return ''
    return r.text or ''


def shop_needs_currency(j):
    items = j.get('items') or []
    if any(isinstance(it, list) and len(it) > 6 and it[6] and (len(it) < 8 or not it[7]) for it in items):
        return True
    return False


def apply_shopify(s, j, f):
    items = j.get('items') or []
    if j.get('src') != 'shopify':
        return False
    if j.get('currency') or any(len(it) > 7 and it[7] for it in items if isinstance(it, list)):
        return False
    if not items:
        return False
    handle = (items[0][1] or '').rsplit('/', 1)[-1]
    if not handle:
        return False
    base = (j.get('base') or '').rstrip('/') + '/'
    rules = load_robots(s, base)
    cur, _country = shopify_shop_market(s, base, rules)
    if not cur:
        url = urljoin(base, '/products/' + handle + '.json')
        if not allowed(rules, url):
            failed.append((f.stem, 'robots'))
            return False
        r = polite(s, url, rules, accept_json=True)
        if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
            failed.append((f.stem, 'http'))
            return False
        vs = (r.json().get('product') or {}).get('variants') or []
        cur = ((vs[0].get('price_currency') or vs[0].get('currency') or '') if vs else '').upper()
    if not cur:
        failed.append((f.stem, 'no-currency-field'))
        return False
    j['currency'] = cur
    for it in items:
        if len(it) < 8:
            it.extend([''] * (8 - len(it)))
        if not it[7]:
            it[7] = cur
    return True


def enrich_from_product_pages(s, j, f):
    """Replace bare amounts with the product page's own price + currency."""
    base = (j.get('base') or '').rstrip('/') + '/'
    items = j.get('items') or []
    if not items:
        return False
    rules = load_robots(s, base)
    before = json.dumps([((it[6] if len(it) > 6 else ''), (it[7] if len(it) > 7 else '')) for it in items if isinstance(it, list)])
    enrich_listing_prices(s, base, rules, items, polite, allowed, limit=max(80, sum(
        1 for it in items if isinstance(it, list) and len(it) > 6 and it[6] and (len(it) < 8 or not it[7])
    )))
    if not j.get('currency'):
        # shop-level currency only from a confirmed item or the shop home page
        cur = next((it[7] for it in items if isinstance(it, list) and len(it) > 7 and it[7]), '')
        if not cur and allowed(rules, base):
            html = _ok_html(polite(s, base, rules, timeout=20))
            cur = currency_from_html(html) if html else ''
        if cur:
            j['currency'] = cur
    after = json.dumps([((it[6] if len(it) > 6 else ''), (it[7] if len(it) > 7 else '')) for it in items if isinstance(it, list)])
    return before != after


for f in sorted(OUT.glob('*.json')):
    try:
        j = json.loads(f.read_text())
    except Exception:
        continue
    items = j.get('items') or []
    if not items:
        continue
    changed = False
    s = cr.Session()
    try:
        if shop_needs_currency(j):
            if apply_shopify(s, j, f):
                changed = True
            elif enrich_from_product_pages(s, j, f):
                changed = True
        # Always drop leftover bare numbers so they cannot reach the site.
        before_clear = sum(1 for it in items if isinstance(it, list) and len(it) > 6 and it[6] and (len(it) < 8 or not it[7]))
        drop_prices_without_currency(items)
        after_clear = sum(1 for it in items if isinstance(it, list) and len(it) > 6 and it[6] and (len(it) < 8 or not it[7]))
        n_cleared = before_clear - after_clear
        # drop_prices clears in place, so after_clear should be 0; count how many were cleared
        # Recompute from change in priced-without-currency after drop (always 0) — use before_clear
        if before_clear:
            # If enrich filled currency, those are no longer in before_clear after enrich.
            # Re-run drop on whatever is still bare; count actually cleared this save.
            still = 0
            # before_clear was computed before drop, after enrich. That's the number we clear.
            cleared_prices += before_clear
            cleared_shops += 1
            changed = True
        if changed:
            f.write_text(json.dumps(j, ensure_ascii=False, separators=(',', ':')))
            updated += 1
            print('ok', j.get('base'), j.get('currency') or '—', f.stem, flush=True)
    except Exception as e:
        failed.append((f.stem, str(e)))
    finally:
        s.close()
        done += 1

print('BACKFILL checked-missing-currency shops updated', updated, 'failed', len(failed),
      'cleared-bare-prices', cleared_prices, 'shops-cleared', cleared_shops)
if failed[:10]:
    print('fail sample', failed[:10])
