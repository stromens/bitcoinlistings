#!/usr/bin/env python3
"""Deep-crawl every listing: homepage + key pages + platform product feeds. Writes compact digests."""
import _paths  # noqa: E402
import json, re, sys, os, time, gzip, random
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from curl_cffi import requests as cr
from bs4 import BeautifulSoup
import xml.etree.ElementTree as ET

OUT = os.environ.get('CRAWL_OUT', (_paths.ROOT_S + '/crawl/digests'))
os.makedirs(OUT, exist_ok=True)
T = 20
UA_IMP = os.environ.get('IMP','chrome')

HONEST_UA = 'BitcoinListingsBot/1.0 (+https://bitcoinlistings.org/bot)'
_HONEST_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'crawl_honest_fetch.json')
_HONEST_HOSTS = None

def honest_fetch_host(url):
    # BL-80: hosts whose WAF challenges a browser-impersonated TLS/UA request but serves the public
    # JSON/HTML to an openly identified bot. We then identify ourselves instead of impersonating a browser.
    # Never a bypass: a host that challenges the honest UA too stays out of this list.
    global _HONEST_HOSTS
    if _HONEST_HOSTS is None:
        hs = set()
        try:
            for h in json.load(open(_HONEST_PATH)).get('hosts') or []:
                h = (h or '').strip().lower()
                if h:
                    hs.add(h); hs.add(h[4:] if h.startswith('www.') else 'www.' + h)
        except Exception:
            pass
        _HONEST_HOSTS = hs
    try:
        return urlparse(url).netloc.lower() in _HONEST_HOSTS
    except Exception:
        return False

import threading as _thr
_hs_local = _thr.local()
def _honest_session():
    import requests as _rq
    hs = getattr(_hs_local, 's', None)
    if hs is None:
        hs = _rq.Session(); hs.max_redirects = 8; _hs_local.s = hs
    return hs

def get(s, url, timeout=T, accept_json=False, headers=None):
    try:
        h = {'Accept-Language': 'en-US,en;q=0.9'}
        if accept_json: h['Accept'] = 'application/json'
        if headers:
            h.update({k: v for k, v in headers.items() if v is not None})
        if honest_fetch_host(url):
            # Plain python-requests (no curl_cffi TLS stack at all): some Cloudflare setups challenge any
            # curl_cffi handshake but serve an identified bot over a normal client (cornerekszer.hu, BL-80).
            h['User-Agent'] = HONEST_UA
            return _honest_session().get(url, timeout=(15, max(timeout, 90)), allow_redirects=True, headers=h)
        r = s.get(url, timeout=timeout, allow_redirects=True, headers=h, impersonate=UA_IMP, max_redirects=8)
        return r
    except Exception as e:
        return e

def post(s, url, data=None, timeout=T, accept_json=True, headers=None):
    try:
        h = {'Accept-Language': 'en-US,en;q=0.9'}
        if accept_json:
            h['Accept'] = 'application/json'
            h.setdefault('Content-Type', 'application/json')
        if headers:
            h.update({k: v for k, v in headers.items() if v is not None})
        r = s.post(url, data=data, timeout=timeout, allow_redirects=True, headers=h, impersonate=UA_IMP, max_redirects=8)
        return r
    except Exception as e:
        return e

def clean(t): return re.sub(r'\s+', ' ', t or '').strip()

def parse_html(html, base):
    soup = BeautifulSoup(html, 'html.parser')
    d = {}
    d['title'] = clean(soup.title.string if soup.title and soup.title.string else '')[:200]
    def meta(n):
        m = soup.find('meta', attrs={'name': n}) or soup.find('meta', attrs={'property': n})
        return clean(m.get('content')) if m and m.get('content') else ''
    d['meta'] = meta('description')[:400] or meta('og:description')[:400]
    d['keywords_meta'] = meta('keywords')[:300]
    d['og_site'] = meta('og:site_name')[:100]
    html_tag = soup.find('html'); d['lang'] = (html_tag.get('lang') if html_tag else '') or ''
    # JSON-LD products/org
    ld = []
    for sc in soup.find_all('script', type='application/ld+json'):
        try:
            j = json.loads(sc.string or '')
            items = j if isinstance(j, list) else (j.get('@graph', [j]) if isinstance(j, dict) else [])
            if not isinstance(items, list): items = [items]
            for it in items:
                if isinstance(it, dict):
                    t = it.get('@type'); n = it.get('name')
                    if n and isinstance(n, str): ld.append(f"{t}:{n}"[:120])
                    for k in ('itemListElement',):
                        for e in it.get(k, []) if isinstance(it.get(k), list) else []:
                            if isinstance(e, dict):
                                nm = e.get('name') or (e.get('item') or {}).get('name') if isinstance(e.get('item'), dict) else e.get('name')
                                if nm: ld.append(str(nm)[:100])
        except Exception: pass
    d['jsonld'] = ld[:40]
    for t in soup(['script', 'style', 'noscript', 'svg', 'iframe']): t.decompose()
    d['h'] = [clean(x.get_text(' '))[:120] for x in soup.find_all(['h1', 'h2', 'h3'])][:40]
    navs = []
    for n in soup.find_all(['nav', 'header']):
        for a in n.find_all('a'):
            tx = clean(a.get_text(' '))
            if 1 < len(tx) < 50: navs.append(tx)
    d['nav'] = list(dict.fromkeys(navs))[:80]
    links = []
    host = urlparse(base).netloc
    for a in soup.find_all('a', href=True):
        u = urljoin(base, a['href']).split('#')[0]
        if urlparse(u).netloc.replace('www.', '') == host.replace('www.', ''):
            links.append((u, clean(a.get_text(' '))[:60]))
    d['_links'] = links
    body = soup.body or soup
    d['text'] = clean(body.get_text(' '))[:3500]
    return d

KEYPATH = re.compile(r'/(shop|store|products?|collections?|categor|catalog|menu|services?|about|over-ons|uber-uns|ueber-uns|a-propos|tienda|winkel|boutique|produkte|produits|productos|prodotti|sortiment|webshop|range|our-|pricing|plans|hosting|tours|rooms|wines?|coffee)', re.I)

def shopify(s, base):
    prods, types, vendors, tags = [], set(), set(), {}
    for page in range(1, 5):
        r = get(s, urljoin(base, f'/products.json?limit=250&page={page}'), accept_json=True)
        if isinstance(r, Exception) or r.status_code != 200: break
        try: j = r.json()
        except Exception: break
        ps = j.get('products') or []
        if not ps: break
        for p in ps:
            prods.append(clean(p.get('title'))[:100])
            if p.get('product_type'): types.add(clean(p['product_type'])[:60])
            if p.get('vendor'): vendors.add(clean(p['vendor'])[:60])
            tg = p.get('tags') or []
            if isinstance(tg, str): tg = tg.split(',')
            for t in tg:
                t = clean(t)[:40]
                if t: tags[t] = tags.get(t, 0) + 1
        if len(ps) < 250: break
    cols = []
    r = get(s, urljoin(base, '/collections.json?limit=250'), accept_json=True)
    if not isinstance(r, Exception) and r.status_code == 200:
        try: cols = [clean(c.get('title'))[:60] for c in r.json().get('collections', [])]
        except Exception: pass
    if not prods and not cols: return None
    toptags = [t for t, _ in sorted(tags.items(), key=lambda x: -x[1])][:80]
    return {'products': prods[:600], 'n_products': len(prods), 'types': sorted(types)[:80], 'vendors': sorted(vendors)[:60], 'tags': toptags, 'collections': cols[:120]}

def woo(s, base):
    out = []; cats = set()
    for path in ['/wp-json/wc/store/v1/products?per_page=100', '/wp-json/wc/store/products?per_page=100']:
        r = get(s, urljoin(base, path), accept_json=True)
        if isinstance(r, Exception) or r.status_code != 200: continue
        try: j = r.json()
        except Exception: continue
        if not isinstance(j, list) or not j: continue
        for p in j:
            out.append(clean(BeautifulSoup(p.get('name', ''), 'html.parser').get_text())[:100])
            for c in p.get('categories', []): cats.add(clean(BeautifulSoup(c.get('name', ''), 'html.parser').get_text())[:60])
        # second page
        r2 = get(s, urljoin(base, path + '&page=2'), accept_json=True)
        try:
            if not isinstance(r2, Exception) and r2.status_code == 200:
                for p in r2.json():
                    out.append(clean(BeautifulSoup(p.get('name', ''), 'html.parser').get_text())[:100])
                    for c in p.get('categories', []): cats.add(clean(BeautifulSoup(c.get('name', ''), 'html.parser').get_text())[:60])
        except Exception: pass
        break
    r = get(s, urljoin(base, '/wp-json/wc/store/v1/products/categories?per_page=100'), accept_json=True)
    if not isinstance(r, Exception) and r.status_code == 200:
        try:
            for c in r.json(): cats.add(clean(BeautifulSoup(c.get('name', ''), 'html.parser').get_text())[:60])
        except Exception: pass
    if not out and not cats: return None
    return {'products': out[:400], 'categories': sorted(cats)[:120]}

def slugwords(u):
    p = urlparse(u).path.strip('/').split('/')
    last = p[-1] if p else ''
    last = re.sub(r'\.(html?|php|aspx)$', '', last)
    last = re.sub(r'[-_]+', ' ', last)
    last = re.sub(r'\b\d{4,}\b', '', last)
    return clean(last)[:80]

# Asset / file URLs must never be treated as product pages.
ASSET_URL = re.compile(
    r'\.(jpe?g|png|webp|gif|svg|pdf|avif|jfif)(\?|#|$)|'
    r'/wp-content/uploads/|/media/catalog/product|/pub/media/catalog/'
    r'|/cdn\.myshoptet\.com/.*/user/shop/(?:big|orig|detail)/|/assets/products/',
    re.I,
)

def is_asset_url(u: str) -> bool:
    if not u:
        return False
    return bool(ASSET_URL.search(u) or ASSET_URL.search(urlparse(u).path or ''))

def _tag_local(tag: str) -> str:
    return tag.split('}')[-1] if tag else ''

def _tag_ns(tag: str) -> str:
    return tag[1:].split('}')[0] if tag and tag.startswith('{') else ''

def _is_page_loc_el(el) -> bool:
    if _tag_local(el.tag) != 'loc' or not (el.text or '').strip():
        return False
    ns = _tag_ns(el.tag).lower()
    if any(x in ns for x in ('sitemap-image', 'sitemap-video', 'sitemap-news', 'sitemap-mobile')):
        return False
    return True

def parse_sitemap_xml(content, base=''):
    """Return (page_urls, image_url -> page_url). Ignores image:loc as pages."""
    pages, image_to_page, child_sitemaps = [], {}, []
    try:
        root = ET.fromstring(content)
    except Exception:
        return pages, image_to_page, child_sitemaps
    if _tag_local(root.tag) == 'sitemapindex':
        for el in root.iter():
            if _is_page_loc_el(el):
                child_sitemaps.append(el.text.strip())
        return pages, image_to_page, child_sitemaps
    for el in root.iter():
        if _tag_local(el.tag) != 'url':
            continue
        page, images = '', []
        for child in list(el):
            if _is_page_loc_el(child):
                page = child.text.strip()
            locname = _tag_local(child.tag)
            ns = _tag_ns(child.tag).lower()
            if locname in ('image',) or 'sitemap-image' in ns:
                for sub in child.iter():
                    if _tag_local(sub.tag) == 'loc' and sub.text:
                        images.append(sub.text.strip())
        if not page or is_asset_url(page):
            continue
        pages.append(page)
        for im in images:
            key = im.split('?')[0].rstrip('/').lower()
            if key and key not in image_to_page:
                image_to_page[key] = page
            # also by filename
            fn = urlparse(im).path.rsplit('/', 1)[-1].lower()
            if fn and fn not in image_to_page:
                image_to_page['fn:' + fn] = page
    return pages, image_to_page, child_sitemaps

def sitemap(s, base):
    urls = []
    cand = [urljoin(base, '/sitemap.xml'), urljoin(base, '/sitemap_index.xml'), urljoin(base, '/wp-sitemap.xml')]
    r = get(s, urljoin(base, '/robots.txt'), timeout=10)
    if not isinstance(r, Exception) and r.status_code == 200:
        for line in r.text.splitlines()[:200]:
            if line.lower().startswith('sitemap:'):
                cand.insert(0, line.split(':', 1)[1].strip())
    seen = set(); queue = list(dict.fromkeys(cand)); fetched = 0
    while queue and fetched < 8 and len(urls) < 1500:
        sm = queue.pop(0)
        if sm in seen: continue
        seen.add(sm); fetched += 1
        r = get(s, sm, timeout=15)
        if isinstance(r, Exception) or r.status_code != 200: continue
        content = r.content
        if sm.endswith('.gz'):
            try: content = gzip.decompress(content)
            except Exception: pass
        pages, _imap, children = parse_sitemap_xml(content, base)
        if children:
            # prioritise product/category sitemaps; never prefer image sitemaps
            children.sort(key=lambda x: (0 if re.search(r'product|categor|collection|shop', x, re.I) and not re.search(r'image|video', x, re.I) else 1 if not re.search(r'post|blog|page|author|tag|image', x, re.I) else 2))
            queue = children[:10] + queue
        else:
            urls += [u for u in pages if not is_asset_url(u)]
    return urls[:1500]

def crawl_one(L):
    lid = L['id']; url = L['website'].strip()
    if not re.match(r'^https?://', url): url = 'https://' + url
    s = cr.Session()
    res = {'id': lid, 'name': L['name'], 'url': url, 'ts': time.strftime('%Y-%m-%dT%H:%M:%S')}
    r = get(s, url)
    if isinstance(r, Exception) or r.status_code >= 400:
        # retry bare domain / http
        pu = urlparse(url); alt = f"https://{pu.netloc}/"
        r2 = get(s, alt) if alt != url else r
        if isinstance(r2, Exception) or r2.status_code >= 400:
            r3 = get(s, f"http://{pu.netloc}/")
            if isinstance(r3, Exception) or r3.status_code >= 400:
                res['status'] = 'dead'
                res['error'] = (str(r)[:200] if isinstance(r, Exception) else f'HTTP {r.status_code}')
                res['error_bare'] = (str(r3)[:200] if isinstance(r3, Exception) else f'HTTP {r3.status_code}')
                return res
            r = r3
        else: r = r2
    final = str(r.url); res['final_url'] = final; res['http'] = r.status_code
    html = r.text[:2_000_000]
    low = html.lower()
    res['platform'] = 'shopify' if ('cdn.shopify.com' in low or 'shopify.theme' in low) else 'woocommerce' if 'woocommerce' in low else 'wordpress' if 'wp-content' in low else 'wix' if 'wix.com' in low else 'squarespace' if 'squarespace' in low else ''
    try: home = parse_html(html, final)
    except Exception as e: home = {'text': '', '_links': []}; res['parse_err'] = str(e)[:100]
    if len(home.get('text', '')) < 200 and ('cf-chl' in low or 'just a moment' in low or 'challenge-platform' in low):
        res['blocked'] = True
    links = home.pop('_links', [])
    res['home'] = home
    base = f"{urlparse(final).scheme}://{urlparse(final).netloc}/"
    # platform feeds (try shopify regardless; cheap)
    sp = shopify(s, base)
    if sp: res['shopify'] = sp; res['platform'] = 'shopify'
    else:
        w = woo(s, base)
        if w: res['woo'] = w; res['platform'] = res['platform'] or 'woocommerce'
    # sitemap slugs
    try:
        sm = sitemap(s, base)
    except Exception: sm = []
    prod_like = [u for u in sm if re.search(r'/(products?|produkt|produit|producto|prodotto|item|p|shop|store|collections?|categor|product-category|kategorie)/', u, re.I)]
    pool = prod_like if len(prod_like) > 20 else sm
    slugs = list(dict.fromkeys(filter(None, (slugwords(u) for u in pool))))
    res['sitemap'] = {'n_urls': len(sm), 'n_prod_like': len(prod_like), 'slugs': slugs[:500]}
    # key subpages (max 4)
    seen = {final}; picks = []
    for u, tx in links:
        if u in seen or len(picks) >= 4: continue
        if KEYPATH.search(urlparse(u).path) or re.search(r'shop|store|products|menu|services|about|catalog|collection', tx, re.I):
            if re.search(r'\.(jpg|png|pdf|zip|webp)$|/cart|/account|/login|/checkout|/wp-admin', u, re.I): continue
            seen.add(u); picks.append(u)
    subs = []
    for u in picks:
        r = get(s, u, timeout=15)
        if isinstance(r, Exception) or r.status_code >= 400: continue
        try:
            d = parse_html(r.text[:1_500_000], str(r.url)); d.pop('_links', None)
            subs.append({'url': str(r.url), 'title': d['title'], 'h': d['h'][:25], 'text': d['text'][:1500]})
        except Exception: pass
    res['subpages'] = subs
    res['status'] = 'ok'
    return res

def main():
    L = json.load(open((_paths.ROOT_S + '/data/listings_snapshot.json')))['businesses']
    only = set(sys.argv[1:])
    todo = [x for x in L if (not only or x['id'] in only) and (only or not os.path.exists(f"{OUT}/{x['id']}.json"))]
    print('todo', len(todo), flush=True)
    random.shuffle(todo)
    done = 0
    with ThreadPoolExecutor(8) as ex:
        futs = {ex.submit(crawl_one, x): x for x in todo}
        for f in as_completed(futs):
            x = futs[f]
            try: res = f.result()
            except Exception as e: res = {'id': x['id'], 'name': x['name'], 'url': x['website'], 'status': 'error', 'error': str(e)[:300]}
            json.dump(res, open(f"{OUT}/{x['id']}.json", 'w'), ensure_ascii=False)
            done += 1
            print(done, res.get('status'), res.get('platform', ''), x['website'], flush=True)

if __name__ == '__main__': main()
