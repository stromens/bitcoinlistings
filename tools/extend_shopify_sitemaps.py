#!/usr/bin/env python3
"""Fill in products past Shopify's public /products.json 25,000 ceiling.

Uses each shop's product sitemaps (image:title + image:loc from the shop).
Existing API rows keep their prices and stock. New sitemap-only rows are
stored with an empty price (never invented). cap 0 = no catalog cap.
"""
from __future__ import annotations
import _paths  # noqa: E402
import argparse, json, os, sys, time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from caputil import take
from crawl_platforms import shopify_sitemap_extend
from refresh_products import load_robots, polite, allowed, merge_catalog, origin

B = Path(_paths.ROOT_S)
OUT = B / 'crawl' / 'products'


def extend_one(lid: str, cap: int = 0) -> dict:
    path = OUT / f'{lid}.json'
    if not path.exists():
        return {'id': lid, 'status': 'missing'}
    existing = json.loads(path.read_text())
    base = (existing.get('base') or '').rstrip('/') + '/'
    old_items = existing.get('items') or []
    before = len(old_items)
    from curl_cffi import requests as cr
    s = cr.Session()
    t0 = time.time()
    try:
        rules = load_robots(s, base)
        more, src2, trunc = shopify_sitemap_extend(s, base, rules, cap, polite, allowed)
        priced_more = sum(1 for it in more if len(it) > 6 and it[6])
        titled_more = sum(1 for it in more if it and it[0])
        imaged_more = sum(1 for it in more if len(it) > 4 and it[4])
        if not more:
            return {
                'id': lid, 'base': base, 'status': 'no-sitemap', 'before': before,
                'after': before, 'sitemap': 0, 'secs': round(time.time() - t0, 1),
            }
        # API/priced rows win on overlap; sitemap-only titles/photos are appended.
        merged = merge_catalog(more, old_items, cap)
        currency = existing.get('currency') or ''
        payload = {
            'base': base,
            'src': (existing.get('src') or 'shopify') + '+shopify-sitemap',
            'currency': currency,
            'fetchedAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
            'items': take(merged, cap),
        }
        tmp = path.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
        tmp.replace(path)
        after = len(payload['items'])
        priced = sum(1 for it in payload['items'] if len(it) > 6 and it[6])
        imaged = sum(1 for it in payload['items'] if len(it) > 4 and it[4])
        return {
            'id': lid, 'base': base, 'status': 'ok', 'before': before, 'after': after,
            'added': after - before, 'sitemapRows': len(more),
            'sitemapTitled': titled_more, 'sitemapImaged': imaged_more,
            'sitemapPriced': priced_more, 'pricedAfter': priced, 'imagedAfter': imaged,
            'truncated': bool(trunc), 'secs': round(time.time() - t0, 1),
        }
    except Exception as e:
        return {'id': lid, 'base': base, 'status': 'fail', 'before': before,
                'error': f'{type(e).__name__}: {e}', 'secs': round(time.time() - t0, 1)}
    finally:
        try:
            s.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='+')
    ap.add_argument('--cap', type=int, default=0)
    args = ap.parse_args()
    recs = []
    for lid in args.ids:
        rec = extend_one(lid, args.cap)
        recs.append(rec)
        print(json.dumps(rec, ensure_ascii=False), flush=True)
    print('DONE', json.dumps({'shops': len(recs), 'ok': sum(1 for r in recs if r.get('status')=='ok'),
                              'before': sum(r.get('before') or 0 for r in recs),
                              'after': sum(r.get('after') or 0 for r in recs)}), flush=True)


if __name__ == '__main__':
    main()
