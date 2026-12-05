#!/usr/bin/env python3
"""Fill size options for Shopify shops whose public /products.json stopped early.

Tries, in order, with the honest UA and the same politeness as backfill_sizes.py:
  1. /collections/all/products.json
  2. /collections.json, then each collection's /products.json
  3. /products/<handle>.json for product URLs still missing from the sitemap

Only updates catalog field 9. Does not take the pipeline lock. Zero AI.

Usage: python3 tools/backfill_sizes_extend.py [--only ID ...]
"""
from __future__ import annotations
import _paths  # noqa: E402
import json, os, re, sys, time
from pathlib import Path
from urllib.parse import urljoin, urlparse
import gzip, xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from backfill_sizes import (
    LOG, OUT, HONEST_UA, session, robots, polite_get, path_key,
    apply_sizes, shop_base, log, load_state as load_main_state,
)
from size_options import shopify_sizes

LOG_DIR = Path(os.environ.get('BLS_SIZE_LOG_DIR') or (_paths.RESULTS_S + '/facets'))
STATE = LOG_DIR / 'size-extend-state.json'
SHOPS = Path((_paths.RESULTS_S + '/facets/fashion_shops.json'))
MAIN = LOG_DIR / 'size-backfill-state.json'
SITEMAP_CAP = int(os.environ.get('BLS_SIZE_SITEMAP_CAP', '4000'))  # per-shop product.json cap


def load_ext():
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {'done': {}, 'started': None}


def save_ext(st):
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False))
    tmp.replace(STATE)


def is_truncated(rec, result) -> bool:
    pages = int(result.get('pages') or 0)
    prods = int(result.get('products') or rec.get('catalog_n') or 0)
    return prods > pages * 250 + 100 and (result.get('via') == 'shopify' or 'shopify' in (rec.get('src') or ''))


def merge_sizes(dest: dict, more: dict):
    for k, v in more.items():
        if k not in dest:
            dest[k] = v


def page_collection(base, rules, handle, sizes, label=''):
    pages = 0
    status = 'ok'
    for page in range(1, 201):
        url = urljoin(base, f'/collections/{handle}/products.json?limit=250&page={page}')
        r = polite_get(url, rules)
        if r in ('robots', 'robots-delay'):
            return pages, r
        if isinstance(r, Exception) or getattr(r, 'status_code', 0) != 200:
            if page == 1:
                return pages, f'http {getattr(r, "status_code", type(r).__name__)}'
            break
        try:
            ps = r.json().get('products') or []
        except Exception:
            if page == 1:
                return pages, 'not-json'
            break
        pages += 1
        if not ps:
            break
        before = len(sizes)
        for p in ps:
            handle_p = p.get('handle') or ''
            if not handle_p:
                continue
            sz = shopify_sizes(p)
            if sz:
                key = path_key('/products/' + handle_p)
                if key not in sizes:
                    sizes[key] = sz
        if pages % 10 == 0:
            log(f'  collection {handle} page {page} new={len(sizes)-before} total_sized={len(sizes)} {base}')
        if len(ps) < 250:
            break
    return pages, status


def list_collections(base, rules):
    handles = []
    seen = set()
    for page in range(1, 20):
        url = urljoin(base, f'/collections.json?limit=250&page={page}')
        r = polite_get(url, rules)
        if r in ('robots', 'robots-delay') or isinstance(r, Exception) or getattr(r, 'status_code', 0) != 200:
            break
        try:
            cs = r.json().get('collections') or []
        except Exception:
            break
        if not cs:
            break
        for c in cs:
            h = (c.get('handle') or '').strip()
            if h and h not in seen:
                seen.add(h)
                handles.append(h)
        if len(cs) < 250:
            break
    # prefer 'all' first
    handles.sort(key=lambda h: (0 if h == 'all' else 1, h))
    if 'all' not in seen:
        handles.insert(0, 'all')
    return handles


def sitemap_product_handles(base, rules):
    """Product handles from the shop's sitemap (and robots Sitemap: lines)."""
    cand = [urljoin(base, p) for p in ('/sitemap.xml', '/sitemap_index.xml', '/sitemap/sitemap.xml')]
    r = polite_get(urljoin(base, '/robots.txt'), rules, timeout=20)
    if not isinstance(r, (str, Exception)) and getattr(r, 'status_code', 0) == 200:
        for line in (r.text or '').splitlines()[:400]:
            if line.lower().startswith('sitemap:'):
                cand.insert(0, line.split(':', 1)[1].strip())
    seen_sm, handles, queue = set(), [], list(dict.fromkeys(cand))
    fetched = 0
    while queue and fetched < 30 and len(handles) < 80000:
        sm = queue.pop(0)
        if sm in seen_sm:
            continue
        seen_sm.add(sm)
        fetched += 1
        r = polite_get(sm, rules, timeout=30)
        if r in ('robots', 'robots-delay') or isinstance(r, Exception) or getattr(r, 'status_code', 0) != 200:
            continue
        content = getattr(r, 'content', b'') or b''
        if sm.endswith('.gz') or content[:2] == b'\x1f\x8b':
            try:
                content = gzip.decompress(content)
            except Exception:
                pass
        try:
            root = ET.fromstring(content)
        except Exception:
            continue
        if root.tag.endswith('sitemapindex'):
            locs = [e.text.strip() for e in root.iter() if e.tag.endswith('loc') and e.text]
            locs.sort(key=lambda x: (0 if re.search(r'product', x, re.I) else 1))
            queue = locs[:20] + queue
            continue
        for e in root.iter():
            if e.tag.endswith('loc') and e.text:
                path = urlparse(e.text.strip()).path
                m = re.search(r'/products/([^/?#]+)', path)
                if m:
                    handles.append(m.group(1))
    # uniq preserve
    out, seen = [], set()
    for h in handles:
        if h not in seen:
            seen.add(h)
            out.append(h)
    return out


def fetch_product_json(base, rules, handle):
    url = urljoin(base, f'/products/{handle}.json')
    r = polite_get(url, rules)
    if r in ('robots', 'robots-delay') or isinstance(r, Exception) or getattr(r, 'status_code', 0) != 200:
        return []
    try:
        p = r.json().get('product') or r.json()
    except Exception:
        return []
    if not isinstance(p, dict):
        return []
    return shopify_sizes(p)


def extend_one(rec, already_sized_hint=0):
    sid = rec['id']
    base = shop_base(rec)
    cat = OUT / f'{sid}.json'
    if not base or not cat.exists():
        return {'status': 'no-catalog', 'updated': 0}
    rules = robots(base)
    if rules['delay'] > 30:
        return {'status': 'robots-delay', 'delay': rules['delay'], 'updated': 0}
    sizes = {}
    # 1) collections/all
    pages_all, st_all = page_collection(base, rules, 'all', sizes, 'all')
    log(f'{sid} collections/all pages={pages_all} sized={len(sizes)} status={st_all} {base}')
    # 2) other collections if still short
    catalog_n = 0
    try:
        catalog_n = sum(1 for it in json.loads(cat.read_text()).get('items') or []
                        if isinstance(it, list) and len(it) > 2 and it[2] == 'p')
    except Exception:
        catalog_n = int(rec.get('catalog_n') or 0)
    used = 'collections/all'
    pages = pages_all
    if catalog_n > len(sizes) + 100 and (pages_all * 250 < catalog_n - 100 or pages_all == 0):
        handles = list_collections(base, rules)
        log(f'{sid} collections listed={len(handles)} {base}')
        col_pages = 0
        stagnant = 0
        last_n = len(sizes)
        for i, h in enumerate(handles):
            if h == 'all' and pages_all:
                continue
            p, st = page_collection(base, rules, h, sizes)
            col_pages += p
            if (i + 1) % 20 == 0:
                log(f'{sid} collections {i+1}/{len(handles)} sized={len(sizes)} {base}')
            if len(sizes) >= catalog_n * 0.9:
                break
            # stop when further collections add almost nothing
            if len(sizes) - last_n < 5:
                stagnant += 1
            else:
                stagnant = 0
            last_n = len(sizes)
            if stagnant >= 25 or (i + 1) >= 200:
                log(f'{sid} stopping collections i={i+1} stagnant={stagnant} sized={len(sizes)} {base}')
                break
        pages += col_pages
        used = 'collections'
        log(f'{sid} collections done sized={len(sizes)} extra_pages={col_pages} {base}')
    # 3) sitemap product.json for remaining catalog paths still missing sizes
    missing = []
    try:
        data = json.loads(cat.read_text())
        have = set(sizes)
        for it in data.get('items') or []:
            if not (isinstance(it, list) and len(it) > 2 and it[2] == 'p'):
                continue
            key = path_key(it[1] if len(it) > 1 else '')
            if key in have:
                continue
            # already has sizes from the first recrawl
            if len(it) > 9 and it[9]:
                continue
            m = re.search(r'/products/([^/?#]+)', key)
            if m:
                missing.append(m.group(1))
    except Exception:
        missing = []
    sitemap_n = 0
    if missing and len(sizes) + already_sized_hint < catalog_n * 0.85:
        # prefer handles we already know from the catalog; also union sitemap
        sm = sitemap_product_handles(base, rules)
        need, seen = [], set(missing)
        for h in missing + sm:
            if h not in seen or h in missing:
                if h not in {path_key('/products/' + x).rsplit('/', 1)[-1] for x in ()}:
                    pass
            if h not in {y for y in []}:
                if h not in {z for z in (need)}:
                    if h not in set(need):
                        need.append(h)
        # only fetch handles that are still missing
        need = [h for h in need if path_key('/products/' + h) not in sizes][:SITEMAP_CAP]
        log(f'{sid} sitemap/catalog product.json todo={len(need)} cap={SITEMAP_CAP} {base}')
        used = used + '+product.json'
        for i, h in enumerate(need, 1):
            sz = fetch_product_json(base, rules, h)
            sitemap_n += 1
            if sz:
                sizes[path_key('/products/' + h)] = sz
            if i % 50 == 0:
                log(f'{sid} product.json {i}/{len(need)} sized={len(sizes)} {base}')
    updated, n_prod = apply_sizes(cat, sizes) if sizes else (0, catalog_n)
    rec_out = {
        'status': 'ok' if sizes else st_all,
        'via': used,
        'pages': pages,
        'sized_payload': len(sizes),
        'updated': updated,
        'products': n_prod or catalog_n,
        'sitemap_fetches': sitemap_n,
        'base': base,
        'still_short': (n_prod or catalog_n) > pages * 250 + 100 and len(sizes) < (n_prod or catalog_n) * 0.5,
    }
    # still_short means we didn't attach sizes to most catalog rows; JSON may still be shorter than sitemap extras
    rec_out['coverage'] = round(100 * (updated + already_sized_hint) / (n_prod or catalog_n or 1), 1)
    return rec_out


def already_sized(sid):
    cat = OUT / f'{sid}.json'
    if not cat.exists():
        return 0
    try:
        n = 0
        for it in json.loads(cat.read_text()).get('items') or []:
            if isinstance(it, list) and len(it) > 9 and it[9]:
                n += 1
        return n
    except Exception:
        return 0


def main():
    shops = json.loads(SHOPS.read_text())
    shops.sort(key=lambda r: -int(r.get('fashion_items') or 0))
    main_st = load_main_state()
    only = set()
    args = sys.argv[1:]
    if '--only' in args:
        only = set(args[args.index('--only') + 1:])
    ext = load_ext()
    if not ext.get('started'):
        ext['started'] = time.strftime('%Y-%m-%d %H:%M:%S %z')
    log(f'extend start ua={HONEST_UA}')
    for rec in shops:
        sid = rec['id']
        if only and sid not in only:
            continue
        if sid in (ext.get('done') or {}) and not os.environ.get('BLS_SIZE_REDO'):
            continue
        # only shops the main recrawl has finished, so we don't race a write
        main = (main_st.get('done') or {}).get(sid)
        if not main:
            continue
        if not is_truncated(rec, main) and not only:
            continue
        have = already_sized(sid)
        log(f'{sid} extend begin already_sized={have} cat={rec.get("catalog_n")} pages={main.get("pages")} {rec.get("base")}')
        try:
            out = extend_one(rec, already_sized_hint=have)
        except Exception as e:
            out = {'status': f'error {type(e).__name__}: {e}'[:240], 'updated': 0}
            log(f'{sid} extend error {e}')
        ext['done'][sid] = out
        save_ext(ext)
        log(f"{sid} extend {out.get('status')} via={out.get('via')} sized={out.get('sized_payload')} updated={out.get('updated')}/{out.get('products')} {out.get('base')}")
    log(f"extend finished shops={len(ext['done'])}")
    save_ext(ext)


if __name__ == '__main__':
    main()
