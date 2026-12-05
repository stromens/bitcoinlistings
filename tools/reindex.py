#!/usr/bin/env python3
"""Weekly re-index (called by tools/reindex.sh). Steps, each re-entrant (safe to re-run after a crash):
  fetch   pull current listings from the public API (read-only) -> data/listings_snapshot.json (+ .prev.json)
  crawl   re-crawl every listing into /tmp, then merge into crawl/digests (a failed fetch never wipes good old content)
  favicons  each shop's favicon URL (data/favicons.json)
  products  refresh product titles + URLs + main product photo URLs + the shop's own product type/tags/categories (crawl/products), keeping old items if a shop's feed is temporarily empty
  links   sample-check deep links (data/link_status.json); broken ones are dropped at build time
  build   rebuild app/data/search-index.json + countries files
  report  data/reindex_report.txt
Usage: reindex.py [step ...]   (default: all steps in order)"""
import _paths  # noqa: E402
import json, os, sys, time, shutil, subprocess, glob
B = _paths.ROOT_S
T = os.environ.get('REINDEX_TMP', '/tmp/bls/reindex')
# Since 2026-11-26 bitcoinlistings.org serves the new app, whose /api/businesses is built FROM this index
# (circular). The DB-backed, read-only feed below returns the approved rows straight from the live DB.
API = 'https://bitcoinlistings.org/api/v1/source-listings'
STATE = f'{T}/state.json'
os.makedirs(T, exist_ok=True); os.makedirs('/tmp/bls', exist_ok=True)
def st():
    return json.load(open(STATE)) if os.path.exists(STATE) else {}
def save_st(s):
    s = dict(s)
    json.dump(s, open(STATE + '.tmp', 'w'), indent=1); os.replace(STATE + '.tmp', STATE)
def run(cmd, env=None):
    print('+', ' '.join(cmd), flush=True)
    subprocess.run(cmd, check=True, env={**os.environ, **(env or {})})
def wjson(p, o, **kw):
    json.dump(o, open(p + '.tmp', 'w'), ensure_ascii=False, **kw); os.replace(p + '.tmp', p)

def step_fetch(s):
    raw = subprocess.run(['curl', '-s', '--max-time', '120', '-H', 'Accept: application/json', API], capture_output=True, check=True).stdout
    new = json.loads(raw)
    rows = new['businesses']
    if 'countries' not in new: raise SystemExit('listing source is not the DB feed (no countries key); refusing to continue')
    if len(rows) < 100: raise SystemExit(f'API returned only {len(rows)} listings; refusing to continue')
    new['fetchedAt'] = time.strftime('%Y-%m-%d')
    snap = f'{B}/data/listings_snapshot.json'
    if os.path.exists(snap) and not s.get('prev_saved'):
        shutil.copy(snap, f'{B}/data/listings_snapshot.prev.json')
    prev = json.load(open(f'{B}/data/listings_snapshot.prev.json')) if os.path.exists(f'{B}/data/listings_snapshot.prev.json') else {'businesses': []}
    wjson(snap, new)
    # keep curation indexes stable: only ever append new ids to index_order.json
    order = json.load(open(f'{B}/data/index_order.json'))
    known = set(order); added = [r['id'] for r in rows if r['id'] not in known]
    if added: wjson(f'{B}/data/index_order.json', order + added)
    prev_ids = {r['id'] for r in prev['businesses']}
    s.update(prev_saved=True, new_ids=[r['id'] for r in rows if r['id'] not in prev_ids],
             gone_ids=[i for i in prev_ids if i not in {r['id'] for r in rows}], n_live=len(rows))
    # countries for the filters (read-only public endpoint)
    try:
        ca = new.get('countries')
        if isinstance(ca, list) and len(ca) > 50: wjson(f'{B}/data/countries_all.json', ca); wjson(f'{B}/app/data/countries-all.json', ca)
    except Exception as e: print('countries/all skipped:', e)

def step_crawl(s):
    out = f'{T}/digests'; os.makedirs(out, exist_ok=True)
    run([sys.executable, f'{B}/tools/crawl.py'], env={'CRAWL_OUT': out})   # only crawls ids not yet in {out} => resumable
    old_dead = {}; newly_dead = []; recovered = []
    for p in glob.glob(f'{out}/*.json'):
        lid = os.path.basename(p)[:-5]; new = json.load(open(p))
        dst = f'{B}/crawl/digests/{lid}.json'
        old = json.load(open(dst)) if os.path.exists(dst) else None
        was_dead = bool(old) and (old.get('status') == 'dead' or old.get('dead_now'))
        if new.get('status') == 'ok':
            for k in ('manual', 'reader'):   # keep hand notes and reader-proxy text from earlier runs
                if old and old.get(k) and not new.get(k): new[k] = old[k]
            merged = new
            if was_dead: recovered.append(lid)
        elif old and old.get('status') in ('ok', 'blocked'):
            merged = old
            if new.get('status') == 'dead':
                if not old.get('dead_now'): newly_dead.append(lid)
                merged = {**old, 'dead_now': True, 'dead_checked': new.get('ts'), 'error_now': new.get('error', '')}
            elif new.get('blocked') or new.get('status') == 'blocked':
                merged = old
        else:
            merged = new
            if new.get('status') == 'dead' and not was_dead: newly_dead.append(lid)
        if merged.get('status') == 'ok' and merged is new: merged.pop('dead_now', None)
        wjson(dst, merged)
        os.remove(p)
    s.setdefault('newly_dead', []); s['newly_dead'] = sorted(set(s['newly_dead'] + newly_dead))
    s.setdefault('recovered', []); s['recovered'] = sorted(set(s['recovered'] + recovered))

def step_favicons(s):
    # each shop's favicon URL (homepage <link rel=icon>/apple-touch-icon, /favicon.ico, else Google s2), verified to be an image
    run([sys.executable, f'{B}/tools/favicons.py', '--refresh'])
    fv = json.load(open(f'{B}/data/favicons.json'))
    s['fav_counts'] = {k: sum(1 for v in fv.values() if v['src'] == k) for k in ('link', 'ico', 's2')}

def step_products(s):
    # back up current product files so a temporarily empty feed doesn't wipe a shop's items
    bk = f'{T}/products_prev'; os.makedirs(bk, exist_ok=True)
    if not s.get('products_backed_up'):
        for p in glob.glob(f'{B}/crawl/products/*.json'): shutil.copy(p, bk)
        s['products_backed_up'] = True; save_st(s)
    done = f'{T}/products_done.txt'
    order = json.load(open(f'{B}/data/index_order.json'))
    finished = set(open(done).read().split()) if os.path.exists(done) else set()
    # Never overwrite a catalog: crawl/products is owned by the refresh pipeline (refresh_products.py:
    # uncapped, prices, stock, fetchedAt). On 2026-11-30 this step re-ran the legacy crawl_products.py on
    # every shop and replaced full catalogs with capped (1000/1200), priceless, undated ones (-134k products).
    # Only shops that have no catalog yet get a first legacy crawl; the next pipeline pass refreshes them.
    todo = [i for i in order if i not in finished and os.path.exists(f'{B}/crawl/digests/{i}.json')
            and not os.path.exists(f'{B}/crawl/products/{i}.json')]
    for k in range(0, len(todo), 60):
        chunk = todo[k:k + 60]
        run([sys.executable, f'{B}/tools/crawl_products.py'] + chunk)
        open(done, 'a').write('\n'.join(chunk) + '\n')
    for p in glob.glob(f'{bk}/*.json'):
        lid = os.path.basename(p)[:-5]; cur = f'{B}/crawl/products/{lid}.json'
        old = json.load(open(p)); new = json.load(open(cur)) if os.path.exists(cur) else {'items': []}
        dg = json.load(open(f'{B}/crawl/digests/{lid}.json')) if os.path.exists(f'{B}/crawl/digests/{lid}.json') else {}
        if not new.get('items') and old.get('items') and not dg.get('dead_now'):
            wjson(cur, old)   # feed hiccup: keep last good items (links still get checked)

def step_links(s):
    prev = json.load(open(f'{B}/data/link_status.json')) if os.path.exists(f'{B}/data/link_status.json') else {}
    run([sys.executable, f'{B}/tools/link_check.py'])
    cur = json.load(open(f'{B}/data/link_status.json'))
    s['links_checked'] = sum(r['checked'] for r in cur.values())
    s['links_bad'] = sum(len(r['bad']) for r in cur.values())
    s['links_shops_dropped'] = sorted(i for i, r in cur.items() if r['dropAll'])
    s['links_newly_dropped'] = sorted(i for i, r in cur.items() if r['dropAll'] and not prev.get(i, {}).get('dropAll'))

def step_build(s):
    for f in glob.glob(f'{B}/data/curated/c*.txt'):
        run([sys.executable, f'{B}/tools/apply_curation.py', f, f[:-4] + '.jsonl'])
    run([sys.executable, f'{B}/tools/build_index.py'])
    idx = json.load(open(f'{B}/app/data/search-index.json'))
    seen = {}
    for d in idx['docs']:
        c = d.get('country')
        if isinstance(c, dict) and c.get('id'):
            seen[c['id']] = c
    wjson(f'{B}/app/data/countries-used.json', sorted(seen.values(), key=lambda c: (c['name'] != 'Worldwide', c['name'])))
    s['built'] = idx['builtAt']; s['n_docs'] = idx['count']
    s['status_counts'] = {k: sum(1 for d in idx['docs'] if d['siteStatus'] == k) for k in ('ok', 'blocked', 'dead', 'unknown')}
    s['n_deeplinks'] = sum(1 for d in idx['docs'] for p in d.get('catp', []) if p)
    s['n_catalog_shops'] = sum(1 for d in idx['docs'] if d.get('cat'))
    s['n_images'] = sum(1 for d in idx['docs'] for x in d.get('cati', []) if x)
    s['n_image_shops'] = sum(1 for d in idx['docs'] if any(d.get('cati', [])))
    lk = [(d, i) for d in idx['docs'] for i, p in enumerate(d.get('catp', [])) if p]
    cv = [((d.get('catc') or [])[i] if i < len(d.get('catc') or []) else -1) for d, i in lk]
    s['cat_cover'] = {'linked': len(lk), 'categorized': sum(1 for v in cv if v >= 0), 'title': sum(1 for v in cv if 0 <= v < 100),
                      'shop_type': sum(1 for v in cv if 100 <= v < 200), 'inferred': sum(1 for v in cv if v >= 200)}
    out = subprocess.run([sys.executable, f'{B}/tools/image_check.py', '30'], capture_output=True, text=True, timeout=600).stdout.strip().splitlines()
    s['img_check'] = json.loads(out[-1]) if out else {}

def step_report(s):
    snap = {r['id']: r for r in json.load(open(f'{B}/data/listings_snapshot.json'))['businesses']}
    prev_path = f'{B}/data/listings_snapshot.prev.json'
    prev = {r['id']: r for r in json.load(open(prev_path))['businesses']} if os.path.exists(prev_path) else {}
    s.setdefault('n_live', f"{len(snap)} (snapshot)")
    if s.get('links_checked') is None and os.path.exists(f'{B}/data/link_status.json'):
        cur = json.load(open(f'{B}/data/link_status.json'))
        s['links_checked'] = sum(r['checked'] for r in cur.values()); s['links_bad'] = sum(len(r['bad']) for r in cur.values())
        s['links_shops_dropped'] = sorted(i for i, r in cur.items() if r['dropAll'])
    def nm(i):
        r = snap.get(i) or prev.get(i)
        return f"{r['name'].strip()} ({r['website']})" if r else i
    L = [f"bitcoinlistings search re-index report  {time.strftime('%Y-%m-%d %H:%M %Z')}", '']
    L.append(f"Listings on live API: {s.get('n_live')}   in search index: {s.get('n_docs')}   (excluded on purpose: {len(json.load(open(f'{B}/data/excluded_ids.json')))})")
    L.append(f"Site status: {s.get('status_counts')}")
    L.append(f"Shops with a product catalog: {s.get('n_catalog_shops')}   product deep links: {s.get('n_deeplinks')}")
    ic = s.get('img_check', {})
    L.append(f"Product photos (shop's own image URLs): {s.get('n_images')} items in {s.get('n_image_shops')} shops   sample check: {ic.get('ok')}/{ic.get('checked')} OK" + (f"   bad: {ic.get('bad')}" if ic.get('bad') else ''))
    cc = s.get('cat_cover') or {}
    if cc: L.append(f"Product categories: {cc['categorized']}/{cc['linked']} linked products ({100*cc['categorized']/max(1,cc['linked']):.1f}%) - from title {cc['title']}, shop's own type/tags {cc['shop_type']}, inferred from shop {cc['inferred']}")
    if s.get('fav_counts'): L.append(f"Favicons: {s['fav_counts']} (link = from the homepage, ico = /favicon.ico, s2 = Google fallback)")
    L.append(f"Deep links sample-checked: {s.get('links_checked')}   broken links dropped: {s.get('links_bad')}   shops falling back to homepage: {len(s.get('links_shops_dropped', []))}")
    L.append('')
    L.append(f"New listings ({len(s.get('new_ids', []))}) - auto-tagged only; review/curate them in data/curated/:")
    L += ['  + ' + nm(i) for i in s.get('new_ids', [])] or ['  (none)']
    L.append(f"Listings gone from the live API ({len(s.get('gone_ids', []))}):")
    L += ['  - ' + nm(i) for i in s.get('gone_ids', [])] or ['  (none)']
    L.append(f"Newly dead shops ({len(s.get('newly_dead', []))}):")
    L += ['  x ' + nm(i) for i in s.get('newly_dead', [])] or ['  (none)']
    L.append(f"Shops back online ({len(s.get('recovered', []))}):")
    L += ['  ok ' + nm(i) for i in s.get('recovered', [])] or ['  (none)']
    L.append(f"Shops whose deep links were newly dropped ({len(s.get('links_newly_dropped', []))}):")
    L += ['  ~ ' + nm(i) for i in s.get('links_newly_dropped', [])] or ['  (none)']
    L.append(''); L.append('Next: deploy is a separate, manual step (see NOTES.md).')
    open(f'{B}/data/reindex_report.txt', 'w').write('\n'.join(L) + '\n')
    print('\n'.join(L))

STEPS = ['fetch', 'crawl', 'favicons', 'products', 'links', 'build', 'report']
if __name__ == '__main__':
    want = sys.argv[1:] or STEPS
    s = st()
    if want == STEPS and s.get('done') == STEPS: s = {}; save_st(s)   # previous full run finished: start a new one
    s.setdefault('done', [])
    for name in STEPS:
        if name not in want: continue
        if name in s['done'] and want == STEPS: print('skip (already done this run):', name); continue
        print(f'=== {name} ===', flush=True)
        globals()['step_' + name](s)
        if want == STEPS:   # single-step runs (debugging) never change the saved full-run state
            if name not in s['done']: s['done'].append(name)
            save_st(s)
    if s['done'] == STEPS:
        # tidy temp files (ours only)
        for d in (f'{T}/products_prev', f'{T}/digests'):
            shutil.rmtree(d, ignore_errors=True)
        for f in (f'{T}/products_done.txt',):
            if os.path.exists(f): os.remove(f)
