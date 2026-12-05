#!/usr/bin/env python3
"""Second pass: fill official title, price, image from each product page.

Used after repair_file_products.py so rows that were remapped from image files
(or sitemap slugs) get the shop's own product data, not just a slug title.
"""
from __future__ import annotations
import _paths  # noqa: E402
import json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crawl_platforms import products_from_html_markup, currency_from_html, ok_title
from catalog import seg_title
from refresh_products import (
    B, shop_list, origin, load_robots, allowed, polite, MAX_CRAWL_DELAY, OUT,
)
from repair_file_products import FILE_IN_TITLE, REPORT

FILE = Path((_paths.RESULTS_S + '/file_product_enrich.json'))


def slugish(title, path) -> bool:
    t = (title or '').strip()
    if not t:
        return True
    if FILE_IN_TITLE.search(t):
        return True
    st = seg_title(path or '')
    if st and t.lower() == st.lower():
        return True
    # all lowercase, no punctuation except spaces — typical seg_title
    if t == t.lower() and re.fullmatch(r"[a-z0-9][a-z0-9 ''-]{7,}", t):
        return True
    return False


def enrich_one(s, base, rules, path, existing):
    title, price, cur, img = existing
    url = path if path.startswith('http') else base.rstrip('/') + '/' + path.lstrip('/')
    if not allowed(rules, url):
        return title, price, cur, img, False
    r = polite(s, url, rules, timeout=15)
    if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
        return title, price, cur, img, False
    html = r.text or ''
    rows = products_from_html_markup(html, base)
    want = path.split('?')[0].rstrip('/').lower()
    picked = None
    for row in rows:
        got = (row[1] or '').split('?')[0].rstrip('/').lower()
        if got == want or got.endswith(want) or want.endswith(got):
            picked = row
            break
    if not picked and len(rows) == 1:
        picked = rows[0]
    if picked:
        if picked[0] and ok_title(picked[0]) and not FILE_IN_TITLE.search(picked[0]):
            if slugish(title, path) or not title:
                title = picked[0]
        if picked[6]:
            price = picked[6]
        if len(picked) > 7 and picked[7]:
            cur = picked[7]
        if len(picked) > 4 and picked[4]:
            img = picked[4]
    if not cur:
        cur = currency_from_html(html) or cur
    return title, price, cur, img, True


def process(shop):
    from curl_cffi import requests as cr
    lid = shop['id']
    rec = {'id': lid, 'name': shop.get('name'), 'updated': 0, 'priced_before': 0, 'priced_after': 0, 'fetched': 0, 'status': ''}
    outp = OUT / f'{lid}.json'
    if not outp.exists():
        rec['status'] = 'no-file'
        return rec
    data = json.loads(outp.read_text())
    items = [list(it) + [''] * (8 - len(it)) for it in (data.get('items') or []) if isinstance(it, list)]
    base = (data.get('base') or origin(shop.get('website') or '') or '').rstrip('/') + '/'
    rec['priced_before'] = sum(1 for it in items if it[6])
    need_idx = [i for i, it in enumerate(items) if not it[6] or slugish(it[0], it[1])]
    rec['need'] = len(need_idx)
    if not need_idx:
        rec['status'] = 'nothing-to-do'
        rec['priced_after'] = rec['priced_before']
        rec['final'] = len(items)
        return rec
    s = cr.Session()
    try:
        rules = load_robots(s, base)
        if rules.get('delay', 0) > MAX_CRAWL_DELAY:
            rec['status'] = 'robots-delay'
            rec['priced_after'] = rec['priced_before']
            return rec
        for i in need_idx:
            it = items[i]
            title, price, cur, img, ok = enrich_one(s, base, rules, it[1], (it[0], it[6], it[7], it[4]))
            rec['fetched'] += 1 if ok else 0
            changed = False
            if title and title != it[0]:
                it[0] = title
                changed = True
            if price and price != it[6]:
                it[6] = price
                changed = True
            if cur and cur != it[7]:
                it[7] = cur
                changed = True
            if img and img != it[4]:
                it[4] = img
                changed = True
            if changed:
                rec['updated'] += 1
            items[i] = it
        rec['priced_after'] = sum(1 for it in items if it[6])
        rec['final'] = len(items)
        data['items'] = items
        if any(it[7] for it in items):
            data['currency'] = next((it[7] for it in items if it[7]), data.get('currency') or '')
        data['fetchedAt'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        tmp = outp.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
        tmp.replace(outp)
        rec['status'] = 'ok'
        return rec
    except Exception as e:
        rec['status'] = 'fail'
        rec['error'] = f'{type(e).__name__}: {e}'
        return rec
    finally:
        try:
            s.close()
        except Exception:
            pass


def main():
    shops, _ = shop_list()
    by_id = {s['id']: s for s in shops}
    targets = []
    if REPORT.exists():
        rep = json.loads(REPORT.read_text())
        for r in rep.get('results') or []:
            s = by_id.get(r['id'])
            if s:
                targets.append(s)
    else:
        targets = shops
    print(f'enrich {len(targets)} shops', flush=True)
    results = []
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(process, s): s for s in targets}
        done = 0
        for fut in as_completed(futs):
            rec = fut.result()
            results.append(rec)
            done += 1
            print(f"  {done}/{len(targets)} {rec.get('status')} updated={rec.get('updated')} priced {rec.get('priced_before')}->{rec.get('priced_after')} fetched={rec.get('fetched')} need={rec.get('need')} {rec.get('name','')[:40]}", flush=True)
    FILE.write_text(json.dumps({'finishedAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'results': results}, ensure_ascii=False, indent=2) + '\n')
    print('WROTE', FILE, flush=True)


if __name__ == '__main__':
    main()
