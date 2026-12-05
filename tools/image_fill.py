#!/usr/bin/env python3
"""Fill missing product photos from the shop itself (zero AI, polite, robots + crawl-delay honoured).

For every crawl/products/<id>.json item that links a page but has no image, in this order:
  1. Shopify  /products/<handle>.js  featured_image / images[0] (shopify-src shops, /products/ paths);
  2. WooCommerce Store API  /wp-json/wc/store/v1/products?slug=<slug>  images[0];
  3. the product page: JSON-LD Product.image, og:image, twitter:image, link rel=image_src, itemprop=image,
     then the first gallery <img>/srcset whose file name shares words with the product slug/title;
  4. pages behind a JS/WAF challenge are retried in a real browser (tools/waf_browser.py), serially.
The page probe also records the page kind: 'product' (JSON-LD Product, og:type product, product:price meta,
itemprop=price) or 'list' (CollectionPage / ItemList / category body class); catalog.py uses it to keep
listing pages out of the product grid. Only images the shop itself publishes are used; nothing is invented
or re-hosted. Shared URLs are dropped unless the items are variants of one product line (catalog.same_line).

Cache: data/image-fill-cache.json {shop: {path: [img, epoch, kind]}, '_ph': placeholders, '_imgcheck': hashes}.
Re-applied every run, so API rewrites keep the photos. Empty results are retried after 7 days.
Usage: image_fill.py [--per-shop N (0 = no cap)] [--budget SECONDS] [--shops id,id] [--apply-only] [--lock] [--no-browser]"""
from __future__ import annotations
import argparse, fcntl, hashlib, json, os, re, sys, time, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catalog import img_compact, same_line, nonproduct_path, seg_title, first_srcset_url
from refresh_products import load_robots, allowed, polite, MAX_CRAWL_DELAY

B = Path(__file__).resolve().parent.parent
OUT = B / 'crawl' / 'products'
CACHE = B / 'data' / 'image-fill-cache.json'
LOCK = B / 'logs' / '.pipeline.lock'
RETRY_NONE = 7 * 86400
SHOPIFY_API_EMPTY_RETRY = 20 * 3600
REFETCH = False
AVOID = False   # --avoid-generic: re-read pages whose photo turned out to be a site-wide promo, skipping it
RETRY_EMPTY = False   # --retry-empty: re-read pages cached without a photo (after a parser improvement)
BAD = re.compile(r'placeholder|no[-_]?image|noimage|default[-_]?(image|product)|logo|favicon|spinner|loading|blank\.(gif|png)|pixel\.gif|1x1|/icons?/|sprite|badge|flag|payment|banner|\.svg(\?|$)', re.I)
_lock = threading.Lock()
PRODIR = re.compile(r'/(images?_products?|products?_images?|product-images?|productimages|catalog/product|media/catalog|uploads/products?|img/p|produits?|produkte?|storage/\d+/conversions)/', re.I)

def bad_img(u, ctx=''):
    """Logo/icon/banner URL - but a 'logo' file is fine for a product that is itself a logo item."""
    if not BAD.search(u): return False
    if re.search(r'logo', u, re.I) and re.search(r'logo', ctx or '', re.I) and not BAD.search(re.sub(r'logo', '', u, flags=re.I)): return False
    return True

def _abs(u, base):
    u = (u or '').replace('&amp;', '&').strip()
    if not u or u.startswith('data:'): return ''
    return img_compact(u, base)

def page_kind(h: str) -> str:
    if re.search(r'"@type"\s*:\s*\[?\s*"(Product|ProductGroup)"', h) or re.search(r'property=["\']og:type["\'][^>]*content=["\']product', h, re.I) \
       or re.search(r'content=["\']product["\'][^>]*property=["\']og:type', h, re.I) or re.search(r'product:price:amount', h, re.I) \
       or re.search(r'itemprop=["\']price["\']', h, re.I) or re.search(r'itemtype=["\']https?://schema\.org/Product["\']', h, re.I):
        return 'product'
    if re.search(r'"@type"\s*:\s*"(CollectionPage|ItemList|OfferCatalog)"', h) or \
       re.search(r'<body[^>]+class=["\'][^"\']*(catalog-category-view|tax-product_cat|archive|collection-template|template-collection|category-page|page-category)', h, re.I):
        return 'list'
    return ''

def page_image(html: str, url: str, title: str = '', avoid=frozenset()) -> tuple[str, str]:
    """-> (image, kind). page_image.how = 'ld' | 'meta' | 'gallery' | 'dir' | ''."""
    page_image.how = ''
    h = html[:800000]
    kind = page_kind(h)
    ctx = urlparse(url).path + ' ' + (title or '')
    def meta(*names):
        for n in names:
            for pat in (rf'<meta[^>]+(?:property|name)=["\']{re.escape(n)}["\'][^>]*content=["\']([^"\']+)["\']',
                        rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\']{re.escape(n)}["\']'):
                m = re.search(pat, h, re.I)
                if m: return m.group(1)
        return ''
    cands = []   # (url, how)
    for blk in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', h, re.I | re.S):
        try: data = json.loads(blk.strip())
        except Exception: continue
        stack = [data]
        while stack:
            it = stack.pop()
            if isinstance(it, list): stack.extend(it); continue
            if not isinstance(it, dict): continue
            t = it.get('@type'); t = t if isinstance(t, list) else [t]
            if any(str(x).lower() in ('product', 'productgroup') for x in t if x):
                im = it.get('image')
                if isinstance(im, list): im = im[0] if im else ''
                if isinstance(im, dict): im = im.get('url') or im.get('contentUrl') or ''
                if im: cands.append((str(im), 'ld'))
            for k in ('@graph', 'mainEntity', 'itemListElement'):
                v = it.get(k)
                if isinstance(v, (list, dict)): stack.append(v)
    # og/twitter images on a page that is not a product page are usually the site banner
    if kind != 'list':
        cands += [(meta('og:image:secure_url', 'og:image'), 'meta'), (meta('twitter:image', 'twitter:image:src'), 'meta')]
        m = re.search(r'<link[^>]+rel=["\']image_src["\'][^>]*href=["\']([^"\']+)["\']', h, re.I)
        if m: cands.append((m.group(1), 'meta'))
        m = re.search(r'<img[^>]+itemprop=["\']image["\'][^>]*?(?:data-src|src)=["\']([^"\']+)["\']', h, re.I)
        if m: cands.append((m.group(1), 'meta'))
    for c, how in cands:
        u = _abs(c, url)
        if u and u not in avoid and not bad_img(u, ctx):
            page_image.how = how; return u, kind
    if kind == 'list': return '', kind
    # WooCommerce single-product gallery: the main photo is the first image inside the element whose class is
    # woocommerce-product-gallery (data-urls JSON / data-large_image / src). Shops whose photos live on an external
    # CDN (TECH24: assets.codeart.studio) publish no og:image, JSON-LD image or Store API image, only this.
    gm = re.search(r'<(?:div|figure)\b[^>]*class=["\'][^"\']*\bwoocommerce-product-gallery\b[^"\']*["\'][^>]*>', h, re.I)
    if gm and 'woocommerce-product-gallery--without-images' not in gm.group(0):
        seg = h[gm.start():gm.start() + 30000]
        gu = ''
        mu = re.search(r'\bdata-urls=["\'](\[[^"\']*\])["\']', gm.group(0), re.I)
        if mu:
            try:
                arr = json.loads(mu.group(1).replace('&quot;', '"').replace('\\/', '/'))
                gu = arr[0] if arr and isinstance(arr[0], str) else ''
            except Exception:
                gu = ''
        if not gu:
            for m in re.finditer(r'<img\b[^>]*>', seg, re.I):
                tag = m.group(0)
                for attr in ('data-large_image', 'data-zoom-image', 'data-src', 'src'):
                    mm = re.search(rf'\b{attr}=["\']([^"\']+)["\']', tag, re.I)
                    if mm and not mm.group(1).startswith('data:'):
                        gu = mm.group(1); break
                if gu: break
        u = _abs(gu, url) if gu else ''
        if u and u not in avoid and not bad_img(u, ctx) and re.search(r'\.(jpe?g|png|webp|avif|gif)(\?|$)', u, re.I):
            page_image.how = 'woo-gallery'; return u, kind
    # gallery fallback: an <img> whose file name shares >=2 words (or 1 long word) with the product slug/title
    want = {w for w in re.findall(r'[a-z0-9]{3,}', (unquote(urlparse(url).path) + ' ' + (title or '')).lower()) if not w.isdigit()}
    want_long = {w for w in want if len(w) >= 6}
    want -= {'html', 'htm', 'php', 'product', 'products', 'produkt', 'produit', 'producto', 'shop', 'www', 'com'}
    best = ('', 0); first_dir = ''
    for m in re.finditer(r'<img\b[^>]*>', h, re.I):
        tag = m.group(0)
        for attr in ('data-zoom-image', 'data-large_image', 'data-src', 'data-lazy-src', 'src', 'data-srcset', 'srcset'):
            mm = re.search(rf'\b{attr}=["\']([^"\']+)["\']', tag, re.I)
            if not mm: continue
            u = first_srcset_url(mm.group(1))
            u = _abs(u, url)
            if not u or u in avoid or bad_img(u, ctx) or not re.search(r'\.(jpe?g|png|webp|avif)(\?|$)', u, re.I) or 'review' in u.lower(): continue
            fw = set(re.findall(r'[a-z0-9]{3,}', unquote(urlparse(u).path.rsplit('/', 1)[-1]).lower()))
            sc = len(fw & want)
            if not best[0] and (sc >= 2 or fw & want_long): best = (u, sc)
            if not first_dir and PRODIR.search(urlparse(u).path): first_dir = u
            break
    # last resort: the first image stored in the shop's product-image folder (main photo comes first in the DOM)
    page_image.how = 'gallery' if best[0] else ('dir' if first_dir else '')
    return (best[0] or first_dir), kind

def suspect(it):
    im = str(it[4]) if len(it) > 4 and it[4] else ''
    return bool(im) and (not im.startswith('http') or '/media/catalog/product/cache/' in im)

def check_placeholders(s, sid, data, cache, stats, limit=400):
    base = data.get('base') or ''
    with _lock: chk = cache.setdefault('_imgcheck', {}).setdefault(sid, {})
    urls = []
    for it in data.get('items') or []:
        if isinstance(it, list) and suspect(it):
            u = img_compact(it[4], base)
            if u and u not in urls: urls.append(u)
    for u in urls[:limit]:
        if u in chk: continue
        try:
            r = s.get(u, timeout=15, headers={'Accept': 'image/*'})
            stats['imgchecked'] += 1
            chk[u] = hashlib.sha1(r.content).hexdigest()[:16] if r.status_code == 200 else 'http%d' % r.status_code
        except Exception:
            pass
    cnt = {}
    for u, h in chk.items(): cnt[h] = cnt.get(h, 0) + 1
    with _lock: cache.setdefault('_ph', {})[sid] = sorted(u for u, h in chk.items() if h.startswith('http') or cnt[h] >= 3)

def load_cache():
    try: return json.loads(CACHE.read_text())
    except Exception: return {}

def missing(items, ph=(), base=''):
    out = []
    for it in items:
        if not (isinstance(it, list) and len(it) > 4 and it[1] and it[2] != 'c'): continue
        if it[4] and ph and img_compact(it[4], base) in ph: it[4] = ''
        if not it[4]: out.append(it)
    return out

def is_challenge(html, status):
    try:
        from waf_browser import is_challenge as ic
        return ic(html, status)
    except Exception:
        return status in (403, 429, 503)

def api_image(s, src, base, path, rules):
    """Platform APIs first: cheap JSON, exact product image."""
    p = urlparse(path).path
    try:
        if src == 'shopify' and '/products/' in p:
            u = urljoin(base, p.rstrip('/') + '.js')
            r = polite(s, u, rules, accept_json=True, timeout=15)
            if getattr(r, 'status_code', 0) == 200:
                d = r.json()
                im = d.get('featured_image') or ((d.get('images') or [''])[0])
                return (_abs(im, base) if im else ''), 'product', True
            return '', '', False
        if src == 'woo':
            slug = [x for x in p.split('/') if x][-1:] or ['']
            u = urljoin(base, '/wp-json/wc/store/v1/products?slug=' + slug[0])
            r = polite(s, u, rules, accept_json=True, timeout=15)
            if getattr(r, 'status_code', 0) == 200:
                d = r.json()
                if isinstance(d, list) and d:
                    ims = d[0].get('images') or []
                    im = (ims[0].get('src') or ims[0].get('thumbnail')) if ims and isinstance(ims[0], dict) else ''
                    # An empty images[] is not proof of "no photo": shops that serve photos from an external CDN
                    # (TECH24) leave it empty but show the photo on the product page. Read the page then.
                    if im: return _abs(im, base), 'product', True
                    return '', '', False
    except Exception:
        pass
    return '', '', False

def fetch_shop(sid, data, cache, per_shop, deadline, stats, waf_q):
    from curl_cffi import requests as cr
    base = data.get('base') or ''
    src = data.get('src') or ''
    with _lock: c = cache.setdefault(sid, {})
    now = time.time()
    s = cr.Session(impersonate='chrome')
    try:
        if any(suspect(it) for it in data.get('items') or [] if isinstance(it, list)):
            check_placeholders(s, sid, data, cache, stats)
        ph = set(cache.get('_ph', {}).get(sid, []))
        gen = shop_generic(c, data)   # a cached site banner is no answer: ask the platform API / page again
        def done(p):
            v = c.get(p)
            if not v: return False
            if v[0]:
                if REFETCH and len(v) < 4: return False
                if v[0] in gen and AVOID: return False
                return v[0] not in gen or len(v) > 3
            # Woo Store API "no photo" answers cached before 2026-11-29 were not proof (external-CDN photos, TECH24):
            # read the product page once; its result is cached with its own tag.
            if src.startswith('woo') and len(v) > 3 and v[3] == 'api': return False
            # 2026-12-04: a Shopify /products/<h>.js "no photo" answer is not final either: shops publish new
            # products before uploading photos (Zentech: 370 items gained photos within a day). Retry after 20 h.
            if src.startswith('shopify') and len(v) > 3 and v[3] == 'api': return now - v[1] < SHOPIFY_API_EMPTY_RETRY
            if RETRY_EMPTY and not (len(v) > 3 and v[3] == 'api'): return False
            if REFETCH and len(v) < 4: return False
            return len(v) > 2 and now - v[1] < RETRY_NONE
        cand = missing(data.get('items') or [], ph, base)
        if REFETCH:   # also re-read pages whose photo came from an earlier, untagged fill
            oldvals = {v[0] for v in c.values() if v and v[0] and len(v) < 4}
            cand += [it for it in data.get('items') or [] if isinstance(it, list) and len(it) > 4 and it[1]
                     and it[4] and it[4] in oldvals and len(c.get(it[1]) or []) < 4]
        if AVOID:
            cand += [it for it in data.get('items') or [] if isinstance(it, list) and len(it) > 4 and it[1] and it[4] in gen]
            cand += [it for it in data.get('items') or [] if isinstance(it, list) and len(it) > 4 and it[1]
                     and (c.get(it[1]) or [''])[0] in gen and it not in cand]
        todo = list(dict.fromkeys((it[1], it[0]) for it in cand if not nonproduct_path(it[1]) and not done(it[1])))
        if per_shop: todo = todo[:per_shop]
        if not todo or not base: return
        rules = load_robots(s, base)
        if rules.get('delay', 0) > MAX_CRAWL_DELAY: stats['skipped_delay'] += 1; return
        st8 = {'fails': 0, 'api_empty': 0}
        # Large backlogs (a big new catalog) use a few threads; polite() still spaces requests per host
        # (robots Crawl-delay or 0.35 s), so this only overlaps the shop's slow page renders.
        nthreads = 3 if len(todo) > 50 else 1
        todo_it = iter(todo); it_lock = threading.Lock()
        def worker():
            ss = s if nthreads == 1 else cr.Session(impersonate='chrome')
            try:
                while True:
                    if time.time() > deadline or st8['fails'] >= 8: return
                    with it_lock:
                        try: path, title = next(todo_it)
                        except StopIteration: return
                    ok = False
                    if not (src.startswith('woo') and st8['api_empty'] >= 5):
                        img, kind, ok = api_image(ss, src, base, path, rules)
                        if ok:   # a photo from the platform API is authoritative
                            st8['api_empty'] = 0
                            c[path] = [img, time.time(), kind, 'api']
                            if img: stats['found'] += 1; stats['api'] += 1
                            continue
                        if src.startswith('woo'): st8['api_empty'] += 1
                    url = path if path.startswith('http') else urljoin(base, path)
                    if not allowed(rules, url): c[path] = ['', now, '']; continue
                    r = polite(ss, url, rules, timeout=20)
                    stats['fetched'] += 1
                    st = getattr(r, 'status_code', 0)
                    html = getattr(r, 'text', '') or '' if not isinstance(r, (str, Exception)) else ''
                    if st != 200 or is_challenge(html, st):
                        if html and is_challenge(html, st) or st in (403, 429, 503):
                            waf_q.append((sid, base, path, title)); continue
                        st8['fails'] += 1; continue
                    st8['fails'] = 0
                    img, kind = page_image(html, url, title, gen if AVOID else frozenset())
                    c[path] = [img, time.time(), kind, page_image.how or 'page']
                    if img: stats['found'] += 1
            finally:
                if ss is not s:
                    try: ss.close()
                    except Exception: pass
        if nthreads == 1: worker()
        else:
            ths = [threading.Thread(target=worker, daemon=True) for _ in range(nthreads)]
            for t in ths: t.start()
            for t in ths: t.join()
    finally:
        try: s.close()
        except Exception: pass

def browser_pass(waf_q, cache, deadline, stats):
    if not waf_q: return
    try:
        from waf_browser import BrowserSession
    except Exception as e:
        print('waf_browser unavailable', e, file=sys.stderr); return
    by = {}
    for sid, base, path, title in waf_q: by.setdefault(sid, []).append((base, path, title))
    with BrowserSession(timeout=45) as sess:
        if not getattr(sess, '_page', None): print('browser failed', getattr(sess, 'error', ''), file=sys.stderr); return
        for sid, rows in by.items():
            c = cache.setdefault(sid, {})
            fails = 0
            for base, path, title in rows:
                if time.time() > deadline or fails >= 5: break
                url = path if path.startswith('http') else urljoin(base, path)
                try: html = sess.get(url) or ''
                except Exception: html = ''
                stats['browser'] += 1
                if not html or is_challenge(html, 200): fails += 1; continue
                fails = 0
                img, kind = page_image(html, url, title)
                c[path] = [img, time.time(), kind, page_image.how or 'page']
                if img: stats['found'] += 1; stats['browser_found'] += 1
                time.sleep(1.0)

def shop_generic(c, data):
    titles = {}
    for it in data.get('items') or []:
        if isinstance(it, list) and len(it) > 1: titles[it[1]] = it[0] or seg_title(it[1])
    groups = {}; api = set()
    for p, v in c.items():
        if v and v[0]:
            groups.setdefault(v[0], []).append(titles.get(p, ''))
            if len(v) > 3 and v[3] == 'api': api.add(v[0])
    # Page-derived photos (og/JSON-LD/gallery) shared by >=3 pages are a site banner or promo, even when the
    # titles look alike (Bitgild's lunar-coin promo, DavidSW's share card). Platform-API photos may be
    # shared by variants of one product line.
    # 2026-12-04: page/gallery photos shared only by variants of one product line (TECH24 cable lengths,
    # laptop configurations) are that product's photo, not a banner. Allowed unless the URL looks like a
    # site card/icon/banner/logo or the image covers a large share of the shop (>= 10% of its items).
    n_items = max(1, len([it for it in data.get('items') or [] if isinstance(it, list)]))
    out = set()
    for u, ts in groups.items():
        if len(ts) < 3: continue
        if u in api and same_line(ts): continue
        if u not in api and variant_photo(u, ts, n_items): continue
        out.add(u)
    return out

SITE_CARD = re.compile(r'icon|share|banner|logo|placeholder|pwa|hero|(?:^|[/_.-])og[-_.]|social|default|favicon|thumb_default|no[-_]?image', re.I)

def variant_photo(u, titles, n_items):
    """Page-derived image shared by >=3 items that are variants of one product line, and not a site-wide card."""
    if not same_line(titles): return False
    fn = (u or '').split('?')[0].rstrip('/').rsplit('/', 1)[-1]
    if SITE_CARD.search(fn): return False
    if len(titles) >= 0.10 * n_items: return False
    return True

def apply(cache):
    changed = filled = 0
    for f in sorted(OUT.glob('*.json')):
        sid = f.stem
        c = cache.get(sid)
        if not c: continue
        try: data = json.loads(f.read_text())
        except Exception: continue
        generic = shop_generic(c, data)
        ph = set(cache.get('_ph', {}).get(sid, []))
        before = json.dumps(data.get('items'))
        n = 0
        missing(data.get('items') or [], ph, data.get('base') or '')   # clears known placeholders in place
        filled_vals = {v[0] for v in c.values() if v and v[0]}
        for it in data.get('items') or []:
            if not (isinstance(it, list) and len(it) > 4 and it[1] and it[2] != 'c'): continue
            v = c.get(it[1])
            if not v: continue
            # the cache is authoritative for photos it supplied earlier (a re-read may correct or drop them);
            # a photo that came from the shop's own API/crawl since then is never overwritten
            if it[4] and it[4] not in filled_vals: continue
            new = v[0] if v[0] and v[0] not in generic else ''
            if new != it[4]:
                it[4] = new
                if new: n += 1
        if n or json.dumps(data.get('items')) != before:
            tmp = f.with_suffix('.json.imgtmp'); tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':'))); tmp.replace(f)
            changed += 1; filled += n
    return changed, filled

def _merge_disk(cache):
    """Fold entries another image_fill run saved meanwhile into `cache` (newer epoch wins), so parallel runs
    (pipeline step + manual backfills) never overwrite each other's results."""
    try: disk = json.loads(CACHE.read_text())
    except Exception: return
    for shop, ent in disk.items():
        if not isinstance(ent, dict): continue
        mine = cache.setdefault(shop, {})
        if not isinstance(mine, dict): continue
        for k, v in ent.items():
            if k not in mine: mine[k] = v
            elif isinstance(v, list) and isinstance(mine[k], list) and len(v) > 1 and len(mine[k]) > 1:
                try:
                    if float(v[1]) > float(mine[k][1]): mine[k] = v
                except Exception: pass

def save(cache):
    with _lock:
        lf = open(str(CACHE) + '.lock', 'w')
        try:
            fcntl.flock(lf, fcntl.LOCK_EX)
            _merge_disk(cache)
            tmp = CACHE.with_suffix(f'.tmp{os.getpid()}'); tmp.write_text(json.dumps(cache, ensure_ascii=False, separators=(',', ':'))); tmp.replace(CACHE)
        finally:
            fcntl.flock(lf, fcntl.LOCK_UN); lf.close()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--per-shop', type=int, default=25)
    ap.add_argument('--budget', type=int, default=300)
    ap.add_argument('--shops', default='')
    ap.add_argument('--apply-only', action='store_true')
    ap.add_argument('--lock', action='store_true')
    ap.add_argument('--no-browser', action='store_true')
    ap.add_argument('--workers', type=int, default=12)
    ap.add_argument('--retry-empty', action='store_true')
    ap.add_argument('--avoid-generic', action='store_true')
    ap.add_argument('--refetch-pages', action='store_true', help='redo page results cached before source tagging')
    a = ap.parse_args()
    global RETRY_EMPTY, REFETCH, AVOID
    RETRY_EMPTY = a.retry_empty
    REFETCH = a.refetch_pages
    AVOID = a.avoid_generic
    cache = load_cache()
    stats = {k: 0 for k in ('fetched', 'found', 'imgchecked', 'api', 'browser', 'browser_found', 'skipped_delay')}
    if not a.apply_only:
        want = set(x for x in a.shops.split(',') if x)
        jobs = []
        for f in OUT.glob('*.json'):
            if want and f.stem not in want: continue
            try: data = json.loads(f.read_text())
            except Exception: continue
            items = data.get('items') or []
            if missing(items) or any(suspect(it) for it in items if isinstance(it, list)): jobs.append((f.stem, data))
        # Shops with few photo-less items first: on a short hourly budget, new products in many shops get
        # their photo within the hour instead of a few large catalogs holding every worker.
        jobs.sort(key=lambda j: len(missing(j[1].get('items') or [])))
        deadline = time.time() + a.budget
        waf_q = []
        stop = threading.Event()
        def saver():
            while not stop.wait(120): save(cache)
        th = threading.Thread(target=saver, daemon=True); th.start()
        with ThreadPoolExecutor(a.workers) as ex:
            for fu in [ex.submit(fetch_shop, sid, d, cache, a.per_shop, deadline, stats, waf_q) for sid, d in jobs]:
                try: fu.result()
                except Exception as e: print('shop error', type(e).__name__, e, file=sys.stderr)
        if not a.no_browser: browser_pass(waf_q, cache, deadline, stats)
        stop.set(); save(cache)
        stats['waf_queued'] = len(waf_q)
    lockf = None
    if a.lock:
        lockf = LOCK.open('w')
        for _ in range(720):
            try: fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB); break
            except BlockingIOError: time.sleep(5)
        else:
            print('lock busy; cache saved, not applied'); return
    changed, filled = apply(cache)
    stats.update({'placeholders': sum(len(v) for v in cache.get('_ph', {}).values()), 'files_changed': changed, 'items_filled': filled})
    print(json.dumps(stats))

if __name__ == '__main__':
    main()
