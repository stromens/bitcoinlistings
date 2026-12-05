#!/usr/bin/env python3
"""Fill catalog stock from Shopify, Woo, or schema.org on the product page. Never guesses."""
from __future__ import annotations
import _paths  # noqa: E402
import json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from stock import from_shopify, from_woo, from_offers, from_payload
from crawl_platforms import products_from_html_markup
from refresh_products import (
    shop_list, origin, load_robots, allowed, polite, MAX_CRAWL_DELAY, OUT, shopify, woo,
)
from repair_file_products import norm_url, rel

REPORT = Path((_paths.RESULTS_S + '/stock_backfill.json'))


def pad(it):
    row = list(it) + [''] * (9 - len(it))
    return row[:9]


def apply_map(items, mapping):
    """mapping: norm path -> stock. Returns (updated, in, out, pre, unknown)."""
    n = 0
    for it in items:
        path = it[1] or ''
        st = mapping.get(norm_url(path)) or mapping.get(norm_url(path.split('#')[0]))
        if not st:
            continue
        if it[8] != st:
            it[8] = st
            n += 1
        else:
            it[8] = st
    def c(v): return sum(1 for it in items if it[8] == v)
    return n, c('in'), c('out'), c('preorder'), sum(1 for it in items if not it[8])


def shopify_map(s, base, rules):
    items, currency, src = shopify(s, base, rules, 200)
    if src == 'robots' or not items:
        # shopify() returns items already with stock in field 8; also build from products.json
        # if empty, no map
        return {}
    # shopify() already wrote? We shouldn't use shopify() because it re-crawls products
    # and returns full items. We'll map from those rows.
    return {norm_url(it[1]): (it[8] if len(it) > 8 else '') for it in items if len(it) > 1}


def woo_map(s, base, rules):
    items, currency, src = woo(s, base, rules, 200)
    if not items:
        return {}
    return {norm_url(it[1]): (it[8] if len(it) > 8 else '') for it in items if len(it) > 1}


def html_map(s, base, rules, items, cap=200):
    mapping = {}
    for it in items[:cap]:
        if it[8]:
            continue
        path = it[1] or ''
        if not path:
            continue
        url = path if path.startswith('http') else urljoin(base, path)
        if not allowed(rules, url):
            continue
        r = polite(s, url, rules, timeout=15)
        if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
            continue
        rows = products_from_html_markup(r.text or '', base)
        st = ''
        want = norm_url(path)
        for row in rows:
            got = norm_url(row[1] if len(row) > 1 else '')
            if len(row) > 8 and row[8] and (not got or got == want or want.endswith(got) or got.endswith(want)):
                st = row[8]
                if got == want:
                    break
        if not st and len(rows) == 1 and len(rows[0]) > 8:
            st = rows[0][8] or st
        if not st:
            # last resort: any Product JSON-LD on this page (we're already on the PDP)
            from crawl_platforms import parse_jsonld_products
            from stock import from_offers
            for obj in parse_jsonld_products(r.text or ''):
                st = from_offers(obj)
                if st:
                    break
        if st:
            mapping[want] = st
    return mapping


def process(shop, html=False, skip_api=False):
    from curl_cffi import requests as cr
    lid = shop['id']
    rec = {'id': lid, 'name': shop.get('name'), 'src': '', 'updated': 0,
           'in': 0, 'out': 0, 'preorder': 0, 'unknown': 0, 'total': 0, 'via': '', 'status': ''}
    outp = OUT / f'{lid}.json'
    if not outp.exists():
        rec['status'] = 'no-file'
        return rec
    data = json.loads(outp.read_text())
    items = [pad(it) for it in (data.get('items') or []) if isinstance(it, list)]
    rec['total'] = len(items)
    rec['src'] = data.get('src') or ''
    if not items:
        rec['status'] = 'empty'
        return rec
    base = (data.get('base') or origin(shop.get('website') or '') or '').rstrip('/') + '/'
    s = cr.Session()
    try:
        rules = load_robots(s, base)
        if rules.get('delay', 0) > MAX_CRAWL_DELAY:
            rec['status'] = 'robots-delay'
            rec['unknown'] = len(items)
            return rec
        mapping, via = {}, ''
        src = rec['src']
        if not skip_api:
            mp = shopify_map(s, base, rules)
            if mp and any(mp.values()):
                mapping, via = mp, 'shopify'
            if not mapping:
                mp = woo_map(s, base, rules)
                if mp and any(mp.values()):
                    mapping, via = mp, 'woo'
        if not mapping and html:
            mp = html_map(s, base, rules, items)
            if mp and any(mp.values()):
                mapping, via = mp, 'html'
        n, inn, out, pre, unk = apply_map(items, mapping)
        rec.update(updated=n, **{'in': inn}, out=out, preorder=pre, unknown=unk, via=via or 'none')
        rec['status'] = 'ok'
        if n or any(it[8] for it in items):
            data['items'] = items
            data['fetchedAt'] = data.get('fetchedAt') or time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
            tmp = outp.with_suffix('.json.tmp')
            tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
            tmp.replace(outp)
        return rec
    except Exception as e:
        rec['status'] = 'fail'
        rec['error'] = f'{type(e).__name__}: {e}'
        rec['unknown'] = rec['total']
        return rec
    finally:
        try:
            s.close()
        except Exception:
            pass


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--html', action='store_true', help='Also fetch product pages when APIs have no stock')
    ap.add_argument('--only-html-src', action='store_true', help='Only sitemap/html shops (for a second pass)')
    args = ap.parse_args()
    shops, _ = shop_list()
    targets = []
    for s in shops:
        p = OUT / f"{s['id']}.json"
        if not p.exists():
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        if not d.get('items'):
            continue
        if args.only_html_src and (d.get('src') or '') in ('shopify', 'woo', 'woo-alt'):
            continue
        targets.append(s)
    # iStore and sitemap shops first when doing HTML
    def pri(s):
        name = (s.get('name') or '').lower()
        return (0 if 'istore' in name else 1, name)
    targets.sort(key=pri)
    print(f'stock backfill {len(targets)} shops html={args.html} only_html_src={args.only_html_src}', flush=True)
    results = []
    with ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(process, s, args.html, args.only_html_src): s for s in targets}
        done = 0
        for fut in as_completed(futs):
            rec = fut.result()
            results.append(rec)
            done += 1
            if done % 10 == 0 or rec.get('name', '').lower().find('istore') >= 0 or rec.get('via') == 'html':
                print(f"  {done}/{len(targets)} {rec.get('status')} via={rec.get('via')} in={rec.get('in')} out={rec.get('out')} pre={rec.get('preorder')} unk={rec.get('unknown')} {rec.get('name','')[:40]}", flush=True)
    totals = {
        'shops': len(results),
        'in': sum(r.get('in') or 0 for r in results),
        'out': sum(r.get('out') or 0 for r in results),
        'preorder': sum(r.get('preorder') or 0 for r in results),
        'unknown': sum(r.get('unknown') or 0 for r in results),
        'updated': sum(r.get('updated') or 0 for r in results),
    }
    REPORT.write_text(json.dumps({'finishedAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'totals': totals, 'results': results}, ensure_ascii=False, indent=2) + '\n')
    print('WROTE', REPORT, 'totals', totals, flush=True)


if __name__ == '__main__':
    main()
