#!/usr/bin/env python3
"""Product titles WITH their real URLs (Shopify handles, Woo permalinks, sitemap product URLs).
Writes crawl/products/<id>.json = {base, src, items:[[title, path, kind, extra, image, 'product_type|tag,tag' (shop's own categories)]]}
kind p=product c=collection/category s=sitemap product URL. Only URLs the site itself returned; nothing constructed
except Shopify's own /products/<handle> and /collections/<handle> from the handles it returns.
Usage: crawl_products.py [--refresh] [ids...]   (default: only shops without a products file)"""
import _paths  # noqa: E402
import json, re, sys, os
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
from curl_cffi import requests as cr
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crawl import get, clean, sitemap, slugwords
from size_options import shopify_sizes, woo_sizes, attach_sizes
B = _paths.ROOT_S
OUT = f'{B}/crawl/products'
os.makedirs(OUT, exist_ok=True)
def txt(h): return clean(BeautifulSoup(h or '', 'html.parser').get_text())[:110]
def rel(u, base):
    pu, pb = urlparse(u), urlparse(base)
    if pu.netloc.replace('www.', '') == pb.netloc.replace('www.', ''):
        return pu.path + (('?' + pu.query) if pu.query else '')
    return u
def shop(s, base):
    items = []
    for page in range(1, 5):
        r = get(s, urljoin(base, f'/products.json?limit=250&page={page}'), accept_json=True)
        if isinstance(r, Exception) or r.status_code != 200: break
        try: ps = r.json().get('products') or []
        except Exception: break
        for p in ps:
            if p.get('handle') and p.get('title'):
                extra = ' '.join(x for x in [clean(p.get('vendor') or ''), clean(p.get('product_type') or '')] if x)
                im = (p.get('images') or [{}])[0].get('src') or (p.get('image') or {}).get('src') or ''
                tg = p.get('tags') or []
                if isinstance(tg, str): tg = [t.strip() for t in tg.split(',')]
                cats = clean(p.get('product_type') or '')[:60] + '|' + ','.join(clean(t)[:30] for t in tg[:12] if t)[:160]
                items.append(attach_sizes([clean(p['title'])[:110], '/products/' + p['handle'], 'p', extra[:80], im, cats], shopify_sizes(p)))
        if len(ps) < 250: break
    r = get(s, urljoin(base, '/collections.json?limit=250'), accept_json=True)
    if not isinstance(r, Exception) and r.status_code == 200:
        try:
            for c in r.json().get('collections', []):
                if c.get('handle') and c.get('title') and c['handle'] not in ('frontpage', 'all'):
                    items.append([clean(c['title'])[:80], '/collections/' + c['handle'], 'c', '', (c.get('image') or {}).get('src') or ''])
        except Exception: pass
    return items
def woo(s, base):
    items = []
    for path in ['/wp-json/wc/store/v1/products?per_page=100', '/wp-json/wc/store/products?per_page=100']:
        got = False
        for page in range(1, 4):
            r = get(s, urljoin(base, path + f'&page={page}'), accept_json=True)
            if isinstance(r, Exception) or r.status_code != 200: break
            try: j = r.json()
            except Exception: break
            if not isinstance(j, list) or not j: break
            got = True
            for p in j:
                if isinstance(p, dict) and p.get('permalink') and p.get('name'):
                    cats = ' '.join(txt(c.get('name')) for c in p.get('categories', [])[:3])
                    im = (p.get('images') or [{}])[0]
                    im = (im.get('thumbnail') or im.get('src') or '') if isinstance(im, dict) else ''
                    cl = [txt(c.get('name')) for c in p.get('categories', [])[:6]]
                    tl = [txt(t.get('name')) for t in (p.get('tags') or [])[:8] if isinstance(t, dict)]
                    items.append(attach_sizes([txt(p['name']), rel(p['permalink'], base), 'p', cats[:80], im, (cl[0] if cl else '')[:60] + '|' + ','.join(cl[1:] + tl)[:160]], woo_sizes(p)))
            if len(j) < 100: break
        if got: break
    r = get(s, urljoin(base, '/wp-json/wc/store/v1/products/categories?per_page=100'), accept_json=True)
    if not isinstance(r, Exception) and r.status_code == 200:
        try:
            for c in r.json():
                if c.get('permalink') and c.get('name') and c.get('count', 1):
                    im = c.get('image') if isinstance(c.get('image'), dict) else {}
                    items.append([txt(c['name'])[:80], rel(c['permalink'], base), 'c', '', (im or {}).get('thumbnail') or (im or {}).get('src') or ''])
        except Exception: pass
    return items
PROD = re.compile(r'/(products?|produkt|produkte|produit|produits|producto|productos|prodotto|prodotti|item|p|shop|store|collections?|categor[a-z]*|product-category|kategorie|tienda|winkel)/[^/]+', re.I)
def sitemap_imgs(s, base):
    """Like crawl.sitemap() but also returns the first <image:loc> listed for each URL (Woo/Shopify/Yoast add these)."""
    import gzip, xml.etree.ElementTree as ET
    out = []; cand = [urljoin(base, '/sitemap.xml'), urljoin(base, '/sitemap_index.xml'), urljoin(base, '/wp-sitemap.xml')]
    r = get(s, urljoin(base, '/robots.txt'), timeout=10)
    if not isinstance(r, Exception) and r.status_code == 200:
        for line in r.text.splitlines()[:200]:
            if line.lower().startswith('sitemap:'): cand.insert(0, line.split(':', 1)[1].strip())
    seen = set(); queue = list(dict.fromkeys(cand)); fetched = 0
    while queue and fetched < 8 and len(out) < 1500:
        sm = queue.pop(0)
        if sm in seen: continue
        seen.add(sm); fetched += 1
        r = get(s, sm, timeout=15)
        if isinstance(r, Exception) or r.status_code != 200: continue
        content = r.content
        if sm.endswith('.gz'):
            try: content = gzip.decompress(content)
            except Exception: pass
        try: root = ET.fromstring(content)
        except Exception: continue
        if root.tag.endswith('sitemapindex'):
            locs = [e.text.strip() for e in root.iter() if e.tag.endswith('loc') and e.text]
            locs.sort(key=lambda x: (0 if re.search(r'product|categor|collection|shop', x, re.I) else 1 if not re.search(r'post|blog|page|author|tag|image', x, re.I) else 2))
            queue = locs[:10] + queue
            continue
        for url in root:
            if not url.tag.endswith('url'): continue
            loc = ''; im = ''
            for e in url.iter():
                if e.tag.endswith('}loc') or e.tag == 'loc':
                    if e.text and not loc and not any(p.tag.endswith('image') for p in []): loc = e.text.strip()
            # image:loc lives inside <image:image>
            for e in url:
                if e.tag.endswith('image'):
                    for x in e:
                        if x.tag.endswith('loc') and x.text: im = im or x.text.strip()
            for e in url:
                if e.tag.endswith('loc') and e.text: loc = e.text.strip()
            if loc: out.append((loc, im))
    return out[:1500]

OG = re.compile(r'<meta[^>]+(?:property|name)=["\'](?:og:image|og:image:secure_url|twitter:image)["\'][^>]*>', re.I)
def og_image(s, url):
    r = get(s, url, timeout=15)
    if isinstance(r, Exception) or r.status_code != 200: return ''
    m = OG.search(r.text[:300000])
    if not m: return ''
    c = re.search(r'content=["\']([^"\']+)', m.group(0))
    return urljoin(str(r.url), c.group(1).strip()) if c else ''

def one(d):
    c = json.load(open(f"{B}/crawl/digests/{d}.json"))
    if c.get('status') != 'ok' or not c.get('final_url'): return None
    base = f"{urlparse(c['final_url']).scheme}://{urlparse(c['final_url']).netloc}/"
    s = cr.Session(); items = []; src = ''
    if c.get('shopify'): items = shop(s, base); src = 'shopify'
    if not items and c.get('woo'): items = woo(s, base); src = 'woo'
    if not items and (c.get('sitemap') or {}).get('n_prod_like', 0) > 3:
        for u, im in sitemap_imgs(s, base):
            if PROD.search(urlparse(u).path) and not re.search(r'\.(jpe?g|png|webp|gif|pdf)$', u, re.I):
                t = slugwords(u)
                if t and len(t) > 2 and not re.fullmatch(r'[\d ]+', t): items.append([t, rel(u, base), 's', '', im])
        src = 'sitemap'
    if src == 'sitemap':
        n = 0
        for it in items:
            if n >= 40: break
            if not it[4]:
                u = it[1] if it[1].startswith('http') else urljoin(base, it[1])
                it[4] = og_image(s, u); n += 1
    seen = set(); out = []
    for it in items:
        if it[1] in seen or not it[0]: continue
        seen.add(it[1]); out.append(it)
    return {'base': base, 'src': src if out else '', 'items': out[:1200]}
if __name__ == '__main__':
    args = sys.argv[1:]; refresh = '--refresh' in args; ids = [a for a in args if not a.startswith('--')]
    order = json.load(open(f'{B}/data/index_order.json'))
    excl = set(json.load(open(f'{B}/data/excluded_ids.json')))
    todo = [d for d in (ids or order) if d not in excl and os.path.exists(f'{B}/crawl/digests/{d}.json') and (refresh or ids or not os.path.exists(f'{OUT}/{d}.json'))]
    print('todo', len(todo), flush=True); n = 0
    with ThreadPoolExecutor(8) as ex:
        fs = {ex.submit(one, d): d for d in todo}
        for f in as_completed(fs):
            d = fs[f]
            try: res = f.result()
            except Exception as e: res = {'error': str(e)[:200], 'items': []}
            res = res or {'items': []}
            # A catalog written by refresh_products.py (has fetchedAt) is never replaced by this older,
            # capped, priceless crawler (2026-11-30 incident). Use refresh_products.py <id> instead.
            try:
                _old = json.load(open(f'{OUT}/{d}.json')) if os.path.exists(f'{OUT}/{d}.json') else {}
            except Exception:
                _old = {}
            if (_old.get('fetchedAt') or len(_old.get('items') or []) > len(res.get('items') or [])) and '--force-legacy' not in args:
                n += 1; print(n, d, 'kept existing catalog (refresh_products owns it)', flush=True); continue
            tmp = f'{OUT}/{d}.json.tmp'; json.dump(res, open(tmp, 'w'), ensure_ascii=False); os.replace(tmp, f'{OUT}/{d}.json')
            n += 1; print(n, d, res.get('src'), len(res.get('items', [])), flush=True)
