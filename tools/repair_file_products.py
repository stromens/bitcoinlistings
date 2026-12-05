#!/usr/bin/env python3
"""Resolve catalog rows whose URL or title is an image/file to the real product page.

Uses the shop's sitemap (page <loc> + image:loc), Shopify /products.json, and
JSON-LD/OpenGraph on the product page. Merges several images of the same
product. Drops a row only when no product page can be found.
Never invents prices. Reports per-shop fixed / merged / dropped counts.
"""
from __future__ import annotations
import _paths  # noqa: E402
import json, os, re, sys, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crawl import get, is_asset_url, parse_sitemap_xml, ASSET_URL
from crawl_platforms import (
    products_from_html_markup, parse_html_cards, jsonld_item, parse_jsonld_products,
    parse_opengraph, parse_microdata_products, currency_from_html, ok_title,
    is_product_url, rel, img_ok, absolutize,
)
from catalog import seg_title, img_compact
from refresh_products import (
    B, shop_list, origin, load_robots, allowed, polite, MAX_CRAWL_DELAY, OUT, DEFAULT_DELAY,
)

REPORT = Path((_paths.RESULTS_S + '/file_product_repair.json'))
FILE_IN_TITLE = re.compile(r'\.(jpe?g|png|webp|gif|svg|pdf|avif)\b', re.I)
CAP = 200


def is_file_item(title, path) -> bool:
    blob = f'{title or ""} {path or ""}'
    if is_asset_url(path or '') or is_asset_url(title or ''):
        return True
    if FILE_IN_TITLE.search(title or '') or FILE_IN_TITLE.search(path or ''):
        return True
    return False


def norm_url(u: str) -> str:
    if not u:
        return ''
    u = u.strip()
    if u.startswith('//'):
        u = 'https:' + u
    return u.split('#')[0].split('?')[0].rstrip('/').lower()


def filename(u: str) -> str:
    path = urlparse(u if '://' in (u or '') else 'https://x' + (u or '')).path
    return unquote(path.rsplit('/', 1)[-1]).lower()


def load_shop_sitemaps(s, base, rules, max_maps=12):
    """Fetch sitemaps; return (page_urls, image_to_page)."""
    pages, imap = [], {}
    cand = [urljoin(base, '/sitemap.xml'), urljoin(base, '/sitemap_index.xml'), urljoin(base, '/wp-sitemap.xml')]
    if allowed(rules, urljoin(base, '/robots.txt')):
        r = polite(s, urljoin(base, '/robots.txt'), rules, timeout=10)
        if not isinstance(r, (str, Exception)) and getattr(r, 'status_code', 0) == 200:
            for line in (r.text or '').splitlines()[:200]:
                if line.lower().startswith('sitemap:'):
                    cand.insert(0, line.split(':', 1)[1].strip())
    seen, queue, fetched = set(), list(dict.fromkeys(cand)), 0
    while queue and fetched < max_maps:
        sm = queue.pop(0)
        if sm in seen or not sm:
            continue
        seen.add(sm)
        if not allowed(rules, sm):
            continue
        r = polite(s, sm, rules, timeout=45)
        if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
            continue
        fetched += 1
        content = r.content or b''
        if sm.endswith('.gz'):
            import gzip
            try:
                content = gzip.decompress(content)
            except Exception:
                continue
        pgs, submap, children = parse_sitemap_xml(content, base)
        pages.extend(pgs)
        for k, v in submap.items():
            imap.setdefault(k, v)
        if children:
            children.sort(key=lambda x: (0 if re.search(r'product|categor|collection|shop', x, re.I) and not re.search(r'image|video', x, re.I) else 1))
            queue = children[:10] + queue
    # de-dupe pages
    seen_p, out = set(), []
    for u in pages:
        k = norm_url(u)
        if k and k not in seen_p and not is_asset_url(u):
            seen_p.add(k)
            out.append(u)
    return out, imap


def shopify_image_map(s, base, rules):
    """image url / filename -> (handle_path, title, price, currency, image)."""
    mapping = {}
    for page in range(1, 5):
        url = urljoin(base, f'/products.json?limit=250&page={page}')
        if not allowed(rules, url):
            break
        r = polite(s, url, rules, accept_json=True, timeout=20)
        if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
            break
        try:
            ps = (r.json() or {}).get('products') or []
        except Exception:
            break
        if not ps:
            break
        for p in ps:
            handle, title = p.get('handle') or '', (p.get('title') or '').strip()
            if not handle:
                continue
            path = '/products/' + handle
            price = ''
            variants = p.get('variants') or []
            if variants and variants[0].get('price') not in (None, ''):
                # lowest positive
                best = None
                for v in variants:
                    try:
                        n = float(str(v.get('price')).replace(',', ''))
                    except Exception:
                        continue
                    if n > 0 and (best is None or n < best[0]):
                        best = (n, str(v.get('price')).strip())
                price = best[1] if best else ''
            imgs = []
            if p.get('images'):
                imgs.extend(im.get('src') or '' for im in p['images'] if isinstance(im, dict))
            if (p.get('image') or {}).get('src'):
                imgs.append(p['image']['src'])
            rec = (path, title, price, '', img_compact(imgs[0]) if imgs else '')
            for im in imgs:
                if not im:
                    continue
                mapping[norm_url(im)] = rec
                fn = filename(im)
                if fn:
                    mapping.setdefault('fn:' + fn, rec)
        if len(ps) < 250:
            break
    return mapping


def lookup(path, title, imap, shopify_map, base):
    """Return product path or (path, title, price, cur, img) from maps."""
    candidates = []
    for raw in (path, title):
        if not raw:
            continue
        u = raw if raw.startswith('http') else urljoin(base, raw)
        candidates.append(norm_url(u))
        fn = filename(u)
        if fn:
            candidates.append('fn:' + fn)
        # also the path as stored
        candidates.append(norm_url(raw))
    for key in candidates:
        if key in shopify_map:
            return shopify_map[key]
        if key in imap:
            page = imap[key]
            return (page, '', '', '', path if is_asset_url(path) else '')
        # try filename only
        if key.startswith('fn:') and key in imap:
            return (imap[key], '', '', '', '')
    return None


def enrich(s, base, rules, path, existing):
    """Fill title/price/image from the product page. Keep existing when already set."""
    title, price, cur, img = existing
    url = path if path.startswith('http') else urljoin(base, path)
    if not allowed(rules, url):
        return title, price, cur, img
    r = polite(s, url, rules, timeout=15)
    if isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
        return title, price, cur, img
    html = r.text or ''
    rows = products_from_html_markup(html, base)
    # prefer the row whose path matches this page
    want = norm_url(path)
    picked = None
    for row in rows:
        if norm_url(row[1]) == want or norm_url(rel(row[1], base)) == want:
            picked = row
            break
    if not picked and rows:
        picked = rows[0]
    if picked:
        if not title and picked[0]:
            title = picked[0]
        if not price and len(picked) > 6 and picked[6]:
            price, cur = picked[6], picked[7] or cur
        if not img and len(picked) > 4 and picked[4]:
            img = picked[4]
    if not img:
        # the original file URL may be a usable photo
        pass
    if not title:
        t = seg_title(path)
        if t and ok_title(t) and not FILE_IN_TITLE.search(t):
            title = t
    if not cur:
        cur = currency_from_html(html) or cur
    return title, price, cur, img


def score_row(it):
    titled = 1 if it[0] and ok_title(it[0]) and not FILE_IN_TITLE.search(it[0] or '') else 0
    priced = 1 if len(it) > 6 and it[6] else 0
    imaged = 1 if len(it) > 4 and it[4] else 0
    return (priced, titled, imaged)


def process_shop(shop, cap=CAP):
    from curl_cffi import requests as cr
    lid = shop['id']
    name = shop.get('name') or ''
    website = (shop.get('website') or '').strip()
    rec = {'id': lid, 'name': name, 'website': website, 'file_rows': 0,
           'fixed': 0, 'merged': 0, 'dropped': 0, 'kept_other': 0, 'final': 0,
           'dropped_samples': []}
    outp = OUT / f'{lid}.json'
    if not outp.exists():
        rec['status'] = 'no-file'
        return rec
    data = json.loads(outp.read_text())
    items = [list(it) + [''] * (8 - len(it)) for it in (data.get('items') or []) if isinstance(it, list)]
    base = (data.get('base') or origin(website) or '').rstrip('/') + '/'
    if not base or base == '/':
        rec['status'] = 'no-base'
        return rec
    file_items, other = [], []
    for it in items:
        if is_file_item(it[0], it[1]):
            file_items.append(it)
        else:
            other.append(it)
    rec['file_rows'] = len(file_items)
    rec['kept_other'] = len(other)
    if not file_items:
        rec['status'] = 'ok-clean'
        rec['final'] = len(items)
        return rec

    s = cr.Session()
    try:
        rules = load_robots(s, base)
        if rules.get('delay', 0) > MAX_CRAWL_DELAY:
            rec['status'] = 'robots-delay'
            rec['error'] = f'crawl-delay {rules["delay"]}s'
            return rec
        pages, imap = load_shop_sitemaps(s, base, rules)
        smap = shopify_image_map(s, base, rules)
        # group by resolved product page
        groups = {}  # norm path -> row
        order = []
        dropped = []
        for it in file_items:
            hit = lookup(it[1], it[0], imap, smap, base)
            if not hit:
                dropped.append(it)
                continue
            if isinstance(hit, tuple) and len(hit) >= 2:
                page, t, price, cur, img = (list(hit) + [''] * 5)[:5]
            else:
                page, t, price, cur, img = hit, '', '', '', ''
            path = rel(page, base) if page else ''
            if not path or is_asset_url(path):
                dropped.append(it)
                continue
            key = norm_url(path)
            # use the file URL as the product image when we have nothing else
            file_img = ''
            src = it[1] or ''
            if is_asset_url(src):
                file_img = img_compact(src if src.startswith('http') else urljoin(base, src))
            title = t or (it[0] if it[0] and not FILE_IN_TITLE.search(it[0]) else '')
            row = [title, path, 'p', '', img_compact(img, base) or file_img or img_compact(it[4] if len(it) > 4 else '', base), '',
                   price or (it[6] if len(it) > 6 else ''), cur or (it[7] if len(it) > 7 else '')]
            if key not in groups:
                groups[key] = row
                order.append(key)
            else:
                if score_row(row) > score_row(groups[key]):
                    # keep better image if the winner lacks one
                    if not row[4] and groups[key][4]:
                        row[4] = groups[key][4]
                    groups[key] = row
                else:
                    if not groups[key][4] and row[4]:
                        groups[key][4] = row[4]
        unique = [groups[k] for k in order]
        rec['fixed'] = len(file_items) - len(dropped)
        rec['merged'] = max(0, rec['fixed'] - len(unique))
        rec['dropped'] = len(dropped)
        rec['dropped_samples'] = [
            {'title': (it[0] or '')[:80], 'path': (it[1] or '')[:160]} for it in dropped[:8]
        ]

        # Enrich unique pages missing a title or price (bounded)
        to_enrich = [i for i, row in enumerate(unique) if not row[0] or not row[6]][:80]
        for i in to_enrich:
            row = unique[i]
            title, price, cur, img = enrich(s, base, rules, row[1], (row[0], row[6], row[7], row[4]))
            unique[i][0] = title or unique[i][0]
            if price:
                unique[i][6] = price
            if cur:
                unique[i][7] = cur
            if img:
                unique[i][4] = img

        # Drop still-unresolved titles that look like files
        resolved = []
        for row in unique:
            if not row[0]:
                t = seg_title(row[1])
                if t and ok_title(t) and not FILE_IN_TITLE.search(t):
                    row[0] = t
            if row[0] and FILE_IN_TITLE.search(row[0]) and row[1] and not is_asset_url(row[1]):
                t = seg_title(row[1])
                if t and ok_title(t) and not FILE_IN_TITLE.search(t):
                    row[0] = t
            if not row[1] or is_asset_url(row[1]) or (row[0] and FILE_IN_TITLE.search(row[0]) and is_asset_url(row[1] or '')):
                rec['dropped'] += 1
                continue
            if not row[0] or not ok_title(row[0]):
                rec['dropped'] += 1
                rec['dropped_samples'].append({'title': (row[0] or '')[:80], 'path': (row[1] or '')[:160]})
                continue
            resolved.append(row)

        # Keep non-file items, then resolved, then fill from sitemap product pages
        # if this shop was almost entirely file URLs (so the catalog is not left tiny).
        seen = set()
        final = []
        def push(row):
            k = norm_url(row[1])
            if not k or k in seen or is_asset_url(row[1] or ''):
                return
            if not row[0] or not ok_title(row[0]):
                return
            seen.add(k)
            final.append(row[:8])

        for row in resolved:
            push(row)
        for row in other:
            push(list(row) + [''] * (8 - len(row)))

        if rec['file_rows'] >= max(10, 0.5 * max(len(items), 1)) and len(final) < cap:
            added = 0
            for u in pages:
                if len(final) >= cap or added >= cap:
                    break
                if not is_product_url(u, from_product_sitemap=True):
                    continue
                path = rel(u, base)
                if norm_url(path) in seen or is_asset_url(path):
                    continue
                title = seg_title(path)
                if not title or not ok_title(title) or FILE_IN_TITLE.search(title):
                    continue
                push([title, path, 'p', '', '', '', '', ''])
                added += 1
            # enrich a batch of the newly added (no price yet)
            need = [i for i, row in enumerate(final) if not row[6]][:40]
            for i in need:
                if len(final[i]) < 8:
                    final[i] = (final[i] + [''] * 8)[:8]
                title, price, cur, img = enrich(s, base, rules, final[i][1], (final[i][0], final[i][6], final[i][7], final[i][4]))
                if title:
                    final[i][0] = title
                if price:
                    final[i][6] = price
                if cur:
                    final[i][7] = cur
                if img:
                    final[i][4] = img

        rec['final'] = len(final)
        rec['added_from_sitemap'] = max(0, rec['final'] - rec['kept_other'] - len(resolved))
        if not final:
            rec['status'] = 'empty-after-repair'
            # do not wipe a previous catalog to nothing if we somehow resolved zero
            # (should not happen often); still write only when we have items or we
            # dropped everything as files with no pages.
            if rec['dropped'] == rec['file_rows'] and not other:
                data['items'] = []
                data['src'] = data.get('src') or 'repaired'
                data['fetchedAt'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
                data['repair'] = {k: rec[k] for k in ('file_rows', 'fixed', 'merged', 'dropped')}
                tmp = outp.with_suffix('.json.tmp')
                tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
                tmp.replace(outp)
            return rec

        data['items'] = final[:cap]
        data['src'] = data.get('src') or 'repaired'
        if any(it[7] for it in final if len(it) > 7):
            data['currency'] = next((it[7] for it in final if len(it) > 7 and it[7]), data.get('currency') or '')
        data['fetchedAt'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        data['repair'] = {k: rec[k] for k in ('file_rows', 'fixed', 'merged', 'dropped')}
        tmp = outp.with_suffix('.json.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
        tmp.replace(outp)
        rec['status'] = 'ok'
        rec['final'] = len(final[:cap])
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
    shops, _vet = shop_list()
    by_id = {s['id']: s for s in shops}
    # all shops with at least one file-like row, plus the named sitemap catalogs
    named = {
        'Bitgild', 'Missprint', 'Porte Vinho', 'Snoepstunt', 'Slotnodig',
        'UK Fashion Shop', 'Bogucki', 'Bogucki Imaging & Photographic Services',
        'Istore', 'Fitnessfood', 'London Seed Centre', 'Libertas', 'Shirt tuning',
        'Combipower', 'Uhrzeit', 'Bitgolder', 'VoltVault', 'Atoms',
    }
    targets = []
    for s in shops:
        p = OUT / f"{s['id']}.json"
        has_file = False
        if p.exists():
            try:
                items = json.loads(p.read_text()).get('items') or []
            except Exception:
                items = []
            has_file = any(isinstance(it, list) and len(it) > 1 and is_file_item(it[0] if it else '', it[1] if len(it) > 1 else '') for it in items)
        if has_file or s.get('name') in named:
            targets.append(s)
    print(f'repair file-like products in {len(targets)} shops', flush=True)
    results = []
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(process_shop, s): s for s in targets}
        done = 0
        for fut in as_completed(futs):
            rec = fut.result()
            results.append(rec)
            done += 1
            print(f"  {done}/{len(targets)} {rec.get('status')} file={rec.get('file_rows',0)} fixed={rec.get('fixed',0)} merged={rec.get('merged',0)} dropped={rec.get('dropped',0)} final={rec.get('final',0)} {rec.get('name','')[:40]}", flush=True)
    results.sort(key=lambda r: (0 if r.get('file_rows') else 1, r.get('name') or ''))
    payload = {
        'finishedAt': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'shops': len(results),
        'totals': {
            'file_rows': sum(r.get('file_rows') or 0 for r in results),
            'fixed': sum(r.get('fixed') or 0 for r in results),
            'merged': sum(r.get('merged') or 0 for r in results),
            'dropped': sum(r.get('dropped') or 0 for r in results),
        },
        'results': results,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
    print('WROTE', REPORT, 'totals', payload['totals'], flush=True)


if __name__ == '__main__':
    main()
