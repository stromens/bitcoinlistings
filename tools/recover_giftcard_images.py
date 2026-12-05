#!/usr/bin/env python3
"""Replace branded fallback tiles with real logos, stored under public/gift-cards/.

Search order for a tile that has no working image:
  1. A working image already found for the same brand from any shop or country
  2. og:image / JSON-LD image on the shop's own product page
  3. Logo from the brand's official domain (Brand.url on a product page, never a guessed domain)

Only confirmed image bytes are saved. Tiles still without a real picture stay as the tile.
"""
from __future__ import annotations

import _paths  # noqa: E402
import hashlib
import io
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

from PIL import Image

ROOT = Path(_paths.ROOT_S)
sys.path.insert(0, str(ROOT / 'tools'))
import crawl_giftcards as cg  # noqa: E402

STATUS = ROOT / 'data' / 'giftcards-cache' / 'image-status.json'
GIFTJSON = ROOT / 'data' / 'giftcards.json'
PUBLIC = ROOT / 'app' / 'public' / 'gift-cards'
INDEX = ROOT / 'app' / 'data' / 'giftcards' / 'index.json'
WORKERS = 5
TIMEOUT = 18


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def load_status():
    return json.loads(STATUS.read_text()) if STATUS.exists() else {}


def save_status(s):
    tmp = STATUS.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(s, ensure_ascii=False, separators=(',', ':')))
    tmp.replace(STATUS)


def candidates(row):
    imgs = list(row.get('images') or [])
    if row.get('image') and row['image'] not in imgs:
        imgs.insert(0, row['image'])
    return [u for u in imgs if u]


def working(urls, status):
    return [u for u in urls if u.startswith('/gift-cards/') or status.get(u, {}).get('ok')]


def download_webp(sess, url, dest: Path) -> bool:
    try:
        r = sess.get(url, timeout=TIMEOUT, allow_redirects=True,
                     impersonate=os.environ.get('IMP', 'chrome'), max_redirects=5)
        if getattr(r, 'status_code', 0) not in (200, 206):
            return False
        ctype = (r.headers.get('content-type') or '').split(';')[0].strip().lower()
        body = r.content or b''
        if ctype.startswith('text/html') or len(body) < 32:
            return False
        im = Image.open(io.BytesIO(body))
        im = im.convert('RGBA') if im.mode in ('P', 'RGBA', 'LA') else im.convert('RGB')
        im.thumbnail((256, 256))
        dest.parent.mkdir(parents=True, exist_ok=True)
        # webp doesn't like some RGBA palettes; RGB if no alpha needed
        if im.mode == 'RGBA' and im.getextrema()[-1] == (255, 255):
            im = im.convert('RGB')
        im.save(dest, 'WEBP', quality=70, method=4)
        return dest.exists() and dest.stat().st_size > 32
    except Exception:
        return False


def parse_og_and_brand(html: str):
    img = ''
    brand_url = ''
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', html or '', re.I)
    if m:
        img = m.group(1)
    m = re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', html or '', re.I)
    if not img and m:
        img = m.group(1)
    # JSON-LD image + Brand.url
    for raw in re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html or '', re.I | re.S):
        try:
            data = json.loads(raw)
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            obj = stack.pop()
            if isinstance(obj, list):
                stack.extend(obj)
                continue
            if not isinstance(obj, dict):
                continue
            if '@graph' in obj:
                g = obj['@graph']
                stack.extend(g if isinstance(g, list) else [g])
                continue
            typ = obj.get('@type')
            typ_s = ' '.join(typ) if isinstance(typ, list) else (typ or '')
            if typ_s and 'Product' in typ_s:
                image = obj.get('image')
                if not img:
                    if isinstance(image, list) and image:
                        image = image[0]
                    if isinstance(image, dict):
                        img = image.get('url') or ''
                    elif isinstance(image, str):
                        img = image
                brand = obj.get('brand')
                if isinstance(brand, dict):
                    brand_url = brand.get('url') or brand_url
                elif isinstance(brand, str) and brand.startswith('http'):
                    brand_url = brand
    return img, brand_url


def official_logo(sess, page_url, html=None):
    """Logo from the brand's own domain: og:image, apple-touch-icon, or a large favicon."""
    if html is None:
        try:
            r = sess.get(page_url, timeout=TIMEOUT, allow_redirects=True,
                         impersonate=os.environ.get('IMP', 'chrome'), max_redirects=5,
                         headers={'Accept-Language': 'en-US,en;q=0.9'})
            if getattr(r, 'status_code', 0) != 200:
                return ''
            html = r.text or ''
        except Exception:
            return ''
    origin = f"{urlparse(page_url).scheme}://{urlparse(page_url).netloc}"
    hosts_ok = {urlparse(page_url).hostname or ''}
    cands = []
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', html, re.I)
    if m:
        cands.append(urljoin(page_url, m.group(1)))
    for pat in [
        r'<link[^>]+rel=["\']apple-touch-icon[^"\']*["\'][^>]+href=["\']([^"\']+)',
        r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\']apple-touch-icon[^"\']*["\']',
        r'<link[^>]+rel=["\']icon["\'][^>]+href=["\']([^"\']+)',
        r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\']icon["\']',
    ]:
        for href in re.findall(pat, html, re.I):
            cands.append(urljoin(page_url, href))
    # sizes preference is implicit in order
    # Prefer same-host assets, but an og:image the official page itself publishes
    # may live on the brand's CDN — that is still the brand's logo, not a guess.
    for u in cands:
        host = urlparse(u).hostname or ''
        if host in hosts_ok or host.endswith('.' + (urlparse(page_url).hostname or ' ')):
            return u
        if urlparse(u).netloc == urlparse(page_url).netloc:
            return u
    return cands[0] if cands else ''


def local_name(brand_key: str, src: str) -> str:
    key = re.sub(r'[^a-z0-9]+', '-', (brand_key or 'x').lower()).strip('-')[:80] or 'x'
    h = hashlib.sha1((src or key).encode()).hexdigest()[:10]
    return f'{key}-{h}.webp'


def recategorize(cards):
    n = 0
    for c in cards:
        if (c.get('category') or 'Other') != 'Other':
            continue
        cat = cg.categorize(c.get('brand') or '', c.get('title') or '', fallback='Other')
        if cat != 'Other':
            c['category'] = cat
            n += 1
    return n


def main():
    print('loading catalog + image status', flush=True)
    status = load_status()
    data = json.loads(GIFTJSON.read_text())
    cards = data['cards']
    index = json.loads(INDEX.read_text()) if INDEX.exists() else []

    other_before = sum(1 for c in cards if (c.get('category') or '') == 'Other')
    # Recategorize first so reports can share this pass.
    n_cat = recategorize(cards)
    other_after = sum(1 for c in cards if (c.get('category') or '') == 'Other')
    print(f'Other cards {other_before} -> {other_after} (moved {n_cat})', flush=True)

    # Rebuild brands after category change, we'll emit shards at the end anyway.
    # Map brandKey -> working remote URLs from any offer
    from collections import defaultdict
    brand_ok = defaultdict(list)
    for c in cards:
        bk = cg.norm_brand(c.get('brand') or '')
        u = c.get('image') or ''
        if bk and u and (u.startswith('/gift-cards/') or status.get(u, {}).get('ok')):
            if u not in brand_ok[bk]:
                brand_ok[bk].append(u)

    # Per index tile (brand+country)
    # Reconstruct keys from cards for offers
    groups = defaultdict(list)
    for c in cards:
        key = (cg.norm_brand(c.get('brand') or ''), (c.get('countryCode') or '').upper())
        groups[key].append(c)

    fallback_before = 0
    need_page = []  # (key, cards)
    assignments = {}  # key -> source url to localize

    for key, rows in groups.items():
        urls = []
        for r in rows:
            if r.get('image'):
                urls.append(r['image'])
        wok = working(urls, status)
        if wok:
            continue
        fallback_before += 1
        bk = key[0]
        # 1. other shop / other country working image
        alt = brand_ok.get(bk) or []
        if alt:
            assignments[key] = alt[0]
            continue
        need_page.append((key, rows))

    print(f'fallback tiles before recovery: {fallback_before}; reusable same-brand logos: {len(assignments)}; need product/official pages: {len(need_page)}', flush=True)

    # 2+3: fetch a product page per leftover brand (one offer URL)
    def fetch_page(item):
        key, rows = item
        # prefer a bitrefill / cryptorefills / coincards URL
        def rank(c):
            u = (c.get('productUrl') or '').lower()
            if 'bitrefill.com' in u: return 0
            if 'cryptorefills.com' in u: return 1
            if 'coincards.com' in u: return 2
            return 5
        rows_s = sorted(rows, key=rank)
        sess = cg.session()
        img_url, brand_url = '', ''
        for c in rows_s[:3]:
            page = c.get('productUrl') or ''
            if not page:
                continue
            try:
                r = sess.get(page, timeout=TIMEOUT, allow_redirects=True,
                             impersonate=os.environ.get('IMP', 'chrome'), max_redirects=5,
                             headers={'Accept-Language': 'en-US,en;q=0.9'})
                if getattr(r, 'status_code', 0) != 200:
                    continue
                img_url, brand_url = parse_og_and_brand(r.text or '')
                if img_url:
                    img_url = urljoin(page, img_url)
                    return key, img_url, brand_url, page
                if brand_url:
                    logo = official_logo(sess, brand_url)
                    if logo:
                        return key, logo, brand_url, page
            except Exception:
                continue
        # official site if we got a domain but no product image
        if brand_url:
            try:
                logo = official_logo(sess, brand_url)
                if logo:
                    return key, logo, brand_url, ''
            except Exception:
                pass
        return key, '', brand_url, ''

    found_page = 0
    official_n = 0
    if need_page:
        print(f'fetching product pages for {len(need_page)} leftover tiles with {WORKERS} workers', flush=True)
        done = 0
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(fetch_page, it) for it in need_page]
            for fut in as_completed(futs):
                key, img_url, brand_url, page = fut.result()
                done += 1
                if img_url:
                    assignments[key] = img_url
                    found_page += 1
                if done % 100 == 0 or done == len(need_page):
                    print(f'  product pages {done}/{len(need_page)}, recovered {found_page}', flush=True)

    # Download and store unique source URLs (parallel). Already-confirmed
    # remote URLs can be used immediately; we still copy them locally when
    # the download succeeds so the tile does not depend on a hotlinked CDN.
    PUBLIC.mkdir(parents=True, exist_ok=True)
    src_to_local = {}
    for key, src in list(assignments.items()):
        if src.startswith('/gift-cards/'):
            src_to_local[src] = src
        elif status.get(src, {}).get('ok'):
            src_to_local.setdefault(src, src)

    remote = [s for s in dict.fromkeys(assignments.values()) if not s.startswith('/')]
    print(f'downloading {len(remote)} unique logos as 256px webp with 8 workers', flush=True)

    src_brand = {}
    for key, s in assignments.items():
        src_brand.setdefault(s, key[0])

    def save_one(src):
        bk = src_brand.get(src) or 'x'
        name = local_name(bk, src)
        dest = PUBLIC / name
        local = f'/gift-cards/{name}'
        if dest.exists() and dest.stat().st_size > 32:
            return src, local, True, None
        sess = cg.session()
        ok = download_webp(sess, src, dest)
        return src, local if ok else '', ok, dest

    saved = sum(1 for src in remote if (PUBLIC / local_name(src_brand.get(src) or 'x', src)).exists())
    todo = [s for s in remote if not (PUBLIC / local_name(src_brand.get(s) or 'x', s)).exists()]
    done = 0
    ok_n = fail_n = 0
    if todo:
        with ThreadPoolExecutor(max_workers=8) as ex:
            futs = [ex.submit(save_one, s) for s in todo]
            for fut in as_completed(futs):
                src, local, ok, dest = fut.result()
                done += 1
                if ok and local:
                    src_to_local[src] = local
                    status[src] = {'ok': True, 'status': 200, 'type': 'image/webp', 'local': local, 'checkedAt': now()}
                    ok_n += 1
                    saved += 1
                else:
                    fail_n += 1
                    # keep a previously confirmed remote URL if we have one
                    if not src_to_local.get(src) and status.get(src, {}).get('ok'):
                        src_to_local[src] = src
                    elif not status.get(src, {}).get('ok'):
                        status[src] = {'ok': False, 'status': 0, 'type': '', 'checkedAt': now()}
                if done % 200 == 0 or done == len(todo):
                    save_status(status)
                    print(f'  logos {done}/{len(todo)} saved={ok_n} fail={fail_n}', flush=True)
    save_status(status)
    print(f'saved {saved} local webp files under {PUBLIC}', flush=True)

    # Apply local (or still-working remote) image onto every card in the group
    applied = 0
    for key, src in assignments.items():
        local = src_to_local.get(src)
        if not local:
            continue
        for c in groups[key]:
            c['image'] = local
            applied += 1

    # Recount fallback after apply (groups whose image is local or status-ok)
    fallback_after = 0
    for key, rows in groups.items():
        urls = [r.get('image') for r in rows if r.get('image')]
        if not working(urls, status) and not any((u or '').startswith('/gift-cards/') for u in urls):
            fallback_after += 1

    from collections import Counter
    brands = cg.dedupe_brands(cards)
    cat_c = Counter(c['category'] for c in cards)
    ctry_c = Counter((c.get('country') or c.get('countryCode') or 'Unknown') for c in cards)
    data['cards'] = cards
    data['brands'] = brands
    data['brandCount'] = len(brands)
    data['uniqueBrands'] = len({b['brandKey'] for b in brands})
    data['countsByCategory'] = dict(cat_c.most_common())
    data['countsByCountry'] = dict(ctry_c.most_common())
    data['generatedAt'] = cg.now_iso()
    data['generatedAtStockholm'] = cg.stockholm_now()
    data['imageRecovery'] = {
        'fallbackBefore': fallback_before,
        'fallbackAfter': fallback_after,
        'appliedCards': applied,
        'localFiles': saved,
        'fromSameBrand': fallback_before - len(need_page),
        'fromProductOrOfficial': found_page,
        'otherCardsBefore': other_before,
        'otherCardsAfter': other_after,
    }
    tmp = GIFTJSON.with_suffix('.json.tmp')
    with open(tmp, 'w') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
        f.write('\n')
    tmp.replace(GIFTJSON)
    print(f'wrote {GIFTJSON}', flush=True)
    cg.emit_shards(data)
    print(json.dumps(data['imageRecovery'] | {'otherIndexWillRefresh': True, 'countsByCategory': data['countsByCategory']}, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
