#!/usr/bin/env python3
"""Builds the admin-only prototype data (zero AI tokens, no network except BTC rates):
  app/data/prototypes/best.json   comparison pages (/best, /best/<slug>)
  extension/shops.json            domain -> {slug, name, pay} for the browser extension badge
Not wired into the pipeline; run by hand: python3 tools/build_prototypes.py"""
from __future__ import annotations
import collections, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from proto_catalog import Catalog, sats_of, fetch_rates, now_iso, APP, ROOT
from proto_rules import CATEGORIES, PAGES, title_ok, page_title

MAX_PER_PAGE = 120


def category_gids(c: Catalog, name: str) -> list[int]:
    cat = CATEGORIES[name]
    out = []
    if cat['source'] == 'node':
        gids = c.node_gids(cat['node'])
    else:
        gids = []
        for row in c.brand_rows(cat['brand']):
            g = c.gid_for(row.get('shop') or '', '', row.get('title') or '')
            if g is None and row.get('path'):
                # brand rows store the decoded path; match on shop + title fallback above, else skip
                pass
            if g is not None:
                gids.append(g)
    seen = set()
    for gid in gids:
        if gid in seen:
            continue
        seen.add(gid)
        r = c.rec(gid)
        sid = c.shops[r[6]]['id']
        flags = int(r[8] or 0)
        if not c.shop_ok(sid) or gid in c.adult_node:
            continue
        if flags & 1 or flags & 2:  # accessory / collection
            continue
        if not r[1] or not c.image_url(gid):
            continue
        if (r[5] or '') == 'out':
            continue
        if not title_ok(name, r[0] or ''):
            continue
        out.append(gid)
    return out


def brand_candidates(c: Catalog, name: str) -> tuple[list[dict], int]:
    """Brand comparison pages: candidates come straight from the curated brand list written by
    tools/build_seo_buy.py (app/public/ps/b/<brand>.json), not from a catalog re-match."""
    brand = CATEGORIES[name]['brand']
    rows = c.brand_rows(brand)
    out = []
    for row in rows:
        sid = row.get('shop') or ''
        img = row.get('img') or ''
        if not c.shop_ok(sid):
            continue
        if not row.get('path') or not img or img.endswith('/'):
            continue
        if (row.get('stock') or '') == 'out':
            continue
        if not title_ok(name, row.get('title') or ''):
            continue
        out.append({'shop': sid, 'shopSlug': c.shop_slug(sid), 'title': row.get('title') or '', 'path': row.get('path') or '',
                    'img': img, 'price': row.get('price') or '', 'cur': row.get('cur') or '', 'stock': row.get('stock') or ''})
    return out, len(rows)


def row_sats(it: dict, rates: dict):
    try:
        amount = float(str(it.get('price') or '').replace(',', ''))
    except Exception:
        return None
    return sats_of(amount, it.get('cur') or '', rates)


def build_best(c: Catalog, rates: dict) -> dict:
    pages = {}
    for p in PAGES:
        cat = CATEGORIES[p['category']]
        if cat['source'] == 'brand':
            cands, total = brand_candidates(c, p['category'])
        else:
            gids = category_gids(c, p['category'])
            cands, total = [c.item(g) for g in gids], len(gids)
        under = []
        for it in cands:
            s = row_sats(it, rates)
            if s and s <= p['maxSats']:
                under.append((int(round(s)), it))
        uniq, seen = [], set()
        for s, it in sorted(under, key=lambda x: x[0]):
            k = (it['shop'], it['title'].strip().lower())
            if k in seen:
                continue
            seen.add(k)
            uniq.append((s, it))
        # round-robin across shops: cheapest first within a shop, shops ordered by their cheapest product
        by_shop = collections.OrderedDict()
        for x in uniq:
            by_shop.setdefault(x[1]['shop'], []).append(x)
        order = []
        lists = list(by_shop.values())
        i = 0
        while lists and len(order) < MAX_PER_PAGE:
            lst = lists[i % len(lists)]
            if lst:
                order.append(lst.pop(0))
            if not lst:
                lists.remove(lst)
                if not lists:
                    break
                continue
            i += 1
        items = []
        for s, it in order:
            it = dict(it)
            it['satsAtBuild'] = s
            items.append(it)
        h1 = page_title(p)
        pages[p['slug']] = {
            'slug': p['slug'], 'category': p['category'], 'label': cat['label'],
            'maxSats': p['maxSats'], 'title': h1, 'h1': h1,
            'totalUnder': len(uniq), 'shopsUnder': len({x[1]['shop'] for x in uniq}), 'categoryTotal': total,
            'items': items,
        }
    return pages


def build_extension(c: Catalog) -> dict:
    domains: dict[str, dict] = {}
    conflicts = 0
    for s in c.shops:
        sid = s['id']
        if not c.shop_ok(sid):
            continue
        st = c.vet_status(sid)
        pay = {'PASS_BOTH': 'both', 'PASS_LN': 'lightning', 'PASS_ONCHAIN': 'onchain'}.get(st, '')
        for d in c.domains(sid):
            if d in domains and domains[d]['slug'] != c.shop_slug(sid):
                conflicts += 1
                continue
            domains[d] = {'slug': c.shop_slug(sid), 'name': (s.get('name') or '').strip(), 'pay': pay}
    return {'builtAt': now_iso(), 'site': 'https://bitcoinlistings.org', 'count': len(domains),
            'domains': dict(sorted(domains.items()))}, conflicts


def main():
    c = Catalog()
    ri = fetch_rates()
    rates = ri['rates']
    if not rates.get('USD'):
        raise SystemExit('no BTC rates')
    pages = build_best(c, rates)
    out = APP / 'data' / 'prototypes'
    out.mkdir(parents=True, exist_ok=True)
    (out / 'best.json').write_text(json.dumps({'builtAt': now_iso(), 'indexBuiltAt': c.meta.get('builtAt'),
                                               'btcUsd': ri['usd'], 'pages': pages}, ensure_ascii=False, indent=1))
    for slug, p in pages.items():
        print(f"{slug}: listed {len(p['items'])} / under-limit {p['totalUnder']} from {p['shopsUnder']} shops (category {p['categoryTotal']})")
    ext, conflicts = build_extension(c)
    (ROOT / 'extension').mkdir(parents=True, exist_ok=True)
    (ROOT / 'extension' / 'shops.json').write_text(json.dumps(ext, ensure_ascii=False, separators=(',', ':')))
    print('extension domains', ext['count'], 'conflicts', conflicts)


if __name__ == '__main__':
    main()
