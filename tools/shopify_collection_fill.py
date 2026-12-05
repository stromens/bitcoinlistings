#!/usr/bin/env python3
"""BL-80: fill prices/photos/stock for Shopify catalogs past the 25,000-row /products.json ceiling.

Shops like Many Realms (142,926 products) and Red Yeti Records (80,002) list the extra handles from
their product sitemaps with no price. Shopify's public per-collection list
/collections/<handle>/products.json?limit=250&page=N has its own 25k ceiling, so walking the shop's
collections (largest first) reaches the rest. Rows are updated in place in crawl/products/<id>.json;
nothing is invented: a handle no collection returns keeps its empty price. Zero AI. Same polite()
rate/robots handling as refresh_products.py. Run by tools/pipeline.py on full passes for every
'shopify+…' catalog with >20% unpriced rows (budget per shop), or by hand:
  shopify_collection_fill.py <id> [--budget 2400]
"""
import argparse, json, sys, time
from pathlib import Path
from urllib.parse import urljoin
sys.path.insert(0, str(Path(__file__).parent))
import refresh_products as rp
from curl_cffi import requests as cr

def fill(lid, budget):
    p = rp.OUT / f'{lid}.json'
    d = json.loads(p.read_text())
    base = d['base']; items = d['items']
    idx = {}
    for i, it in enumerate(items):
        if isinstance(it, list) and len(it) > 1 and (it[1] or '').startswith('/products/'):
            idx[it[1].split('/products/', 1)[1].rstrip('/').lower()] = i
    need = {h for h, i in idx.items() if not (len(items[i]) > 6 and items[i][6])}
    print(f'{lid} {base}: {len(items)} rows, {len(need)} unpriced', flush=True)
    if not need:
        return 0
    s = cr.Session(); rules = rp.load_robots(s, base)
    currency, country = rp.shopify_shop_market(s, base, rules)
    s2 = cr.Session()
    if currency or country:
        rp.pin_shopify_market(s2, base, currency, country)
    t0 = time.time(); cols = []
    for page in range(1, 60):
        r = rp.polite(s2, urljoin(base, f'/collections.json?limit=250&page={page}'), rules, accept_json=True)
        try: cs = r.json().get('collections') or []
        except Exception: cs = []
        if not cs: break
        cols += [(c.get('products_count') or 0, c.get('handle')) for c in cs if c.get('handle')]
        if len(cs) < 250: break
    cols.sort(reverse=True)
    print(f'  {len(cols)} collections', flush=True)
    filled = 0; reqs = 0
    for cnt, h in cols:
        if not need or time.time() - t0 > budget: break
        if cnt == 0: continue
        for page in range(1, 101):
            if time.time() - t0 > budget or not need: break
            r = rp.polite(s2, urljoin(base, f'/collections/{h}/products.json?limit=250&page={page}'), rules, accept_json=True)
            reqs += 1
            try: ps = r.json().get('products') or []
            except Exception: ps = []
            if not ps: break
            hit = 0
            for pr in ps:
                hd = (pr.get('handle') or '').lower()
                if hd not in need: continue
                price, _ = rp.min_variant_price(pr.get('variants') or [])
                if not price: continue
                it = items[idx[hd]]
                while len(it) < 9: it.append('')
                im = (pr.get('images') or [{}])[0].get('src') or ''
                tg = pr.get('tags') or []
                if isinstance(tg, str): tg = [t.strip() for t in tg.split(',')]
                it[3] = it[3] or ' '.join(x for x in [rp.clean(pr.get('vendor') or ''), rp.clean(pr.get('product_type') or '')] if x)[:80]
                it[4] = it[4] or rp.img_compact(im)
                it[5] = it[5] or (rp.clean(pr.get('product_type') or '')[:60] + '|' + ','.join(rp.clean(t)[:30] for t in tg[:12] if t)[:160])
                it[6] = price; it[7] = currency or d.get('currency') or ''; it[8] = rp.stock_from_shopify(pr)
                need.discard(hd); filled += 1; hit += 1
            if len(ps) < 250: break
            if hit == 0 and page >= 3 and cnt > 25000: break   # deep pages of a giant 'all' collection we already covered
    # re-read: a pipeline pass may have rewritten the file meanwhile; apply our fills onto that version
    filled_rows = {items[i][1]: items[i] for h, i in idx.items() if h not in need and len(items[i]) > 6 and items[i][6]}
    d = json.loads(p.read_text()); items = d['items']
    for j, it in enumerate(items):
        if isinstance(it, list) and len(it) > 1 and it[1] in filled_rows and not (len(it) > 6 and it[6]):
            items[j] = filled_rows[it[1]]
    d['items'] = items
    d['collectionFillAt'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    tmp = p.with_suffix('.json.tmp'); tmp.write_text(json.dumps(d, ensure_ascii=False, separators=(',', ':'))); tmp.replace(p)
    print(f'  filled {filled} in {reqs} requests, {int(time.time()-t0)}s; still unpriced {len(need)}', flush=True)
    return filled

def auto_ids():
    out = []
    for f in rp.OUT.glob('*.json'):
        try: d = json.loads(f.read_text())
        except Exception: continue
        if not (d.get('src') or '').startswith('shopify'): continue
        it = d.get('items') or []
        if len(it) >= 20000 and sum(1 for x in it if len(x) > 6 and x[6]) < 0.8 * len(it): out.append(f.stem)
    return out

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('ids', nargs='*'); ap.add_argument('--auto', action='store_true')
    ap.add_argument('--budget', type=float, default=1500); a = ap.parse_args()
    ids = a.ids or (auto_ids() if a.auto else [])
    for i in ids:
        try: fill(i, a.budget)
        except Exception as e: print(f'{i}: {type(e).__name__}: {e}', flush=True)
