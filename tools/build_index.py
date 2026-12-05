#!/usr/bin/env python3
"""Build app/data/search-index.json from the listings snapshot + crawl digests + curated overrides.
Every tag comes from text found on the listing's own site (or its existing directory description).
Also writes the sharded product search files under app/public/ps/ (see write_product_search.py)
so catalogs are not bundled into the serverless function.
"""
import _paths  # noqa: E402
import json, os, re, sys, unicodedata, time, collections
sys.path.insert(0, os.path.dirname(__file__))
from taxonomy import CONCEPTS, BRANDS
from digest import auto_terms, load
from catalog import catalog, GIFT, is_accessory, accessory_shop
from write_product_search import export_product_search
from affiliates import sync_app_copy
import prodcat
TAXO = sorted(prodcat.NODES)
TAXI = {n: i for i, n in enumerate(TAXO)}
FAV = json.load(open((_paths.ROOT_S + '/data/favicons.json'))) if os.path.exists((_paths.ROOT_S + '/data/favicons.json')) else {}
ICONS = json.load(open((_paths.ROOT_S + '/data/shop-icons.json'))) if os.path.exists((_paths.ROOT_S + '/data/shop-icons.json')) else {}

def fav_for(lid):
    rec = ICONS.get(lid) or {}
    path = rec.get('path')
    if rec.get('status') == 'ok' and path:
        return {'fav': path}
    # Prefer the local map. Do not fall back to favicons.json s2 URLs — those
    # were not checked for Google's generic globe.
    prev = FAV.get(lid) or {}
    url, src = prev.get('url'), prev.get('src')
    if url and src != 's2':
        return {'fav': url}
    return {}


B = _paths.ROOT_S
_snap = json.load(open(f'{B}/data/listings_snapshot.json'))
L = list(_snap['businesses'])
SNAP_AT = _snap.get('fetchedAt', '2026-11-24')
_extra_path = f'{B}/data/extra_confirmed_listings.json'
if os.path.exists(_extra_path):
    _extra = json.load(open(_extra_path))
    _have = {x['id'] for x in L}
    for b in _extra.get('businesses') or []:
        if b.get('id') and b['id'] not in _have:
            L.append(b); _have.add(b['id'])
CUR = {}
cdir = f'{B}/data/curated'
for fn in sorted(os.listdir(cdir)) if os.path.isdir(cdir) else []:
    if fn.endswith('.jsonl'):
        for line in open(f'{cdir}/{fn}'):
            line = line.strip()
            if line: o = json.loads(line); CUR[o['id']] = {**CUR.get(o['id'], {}), **o}

def norm(s):
    s = unicodedata.normalize('NFKD', (s or '').lower())
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace('&', ' and ').replace("'", '').replace('’', '')
    return ' ' + re.sub(r'[^a-z0-9]+', ' ', s).strip() + ' '

AMBIG = set('app node tool tools tv ram art cap caps ring rings watch pan pans rent tax ride pen pens ink pos tor secure learn event events media news sport sports car cars auto travel gifts pet bag bags table chair print prints menu cafe tour tours rooms card cards ticket tickets fish salt pepper beans paper notebook notebooks api record records film films drive mouse cd security privacy exchange p2p training classes workshop school course courses lens frames vest hat hats tee shirt shirts glasses bath beard cable wifi internet seed seeds plant plants battery batteries garden kitchen handy gaming console audio speaker computer computers monitor keyboard dog cat dogs cats baby kids children activities experiences adventure guided transfer transfers miner miners hosting domains domain gold silver gun music album albums book books meat cheese butter eggs fruit bread cake cakes coffee tea wine beer gin rum honey med candy nuts chips rice pasta flour oats canned produce sauce rub mustard vin vini thee kava cafe solar apparel fashion clothing drinks juice soda dress wallet wallets purse tote fitness weights bike bikes scooter boat boats marine fishing pilot taxi ferry salon spa nails tattoo massage therapy medical clinic doctor dental audit property properties realty consulting branding advertising translation moving tank coils pod vape lube collar leash toy toys puzzle dice gallery drawing canvas poster posters sculpture handmade artisan crafts yarn pottery ceramics stickers sticker decal printing banners flowers gift beauty serum lotion balm makeup soap shampoo deodorant toothpaste shaving cleaning laundry cleaner detergent lamp lamps lighting rug rugs mirror cushion sofa decor furniture bedding sheets pillow blanket linen candle candles tealight mattress tent outdoor camping hiking survival flashlight blade knife knives edc hunting optics scopes tactical golf tennis football soccer basketball baseball hockey cricket rugby boxing surf ski skateboard cycling mtb exhaust wheels tires tyres detailing vehicle vehicles motorcycle motorcycles yacht sailing aviation aircraft flight flights airline hotel hotels resort villa villas apartments suites cabin cabins lodge safari diving tour excursion cruise shuttle limousine chauffeur lawyer attorney notary accounting accountant bookkeeping payroll consultant marketing design donate donation charity foundation nonprofit fundraising lending loans remittance encryption encrypted anonymous broadband fiber fibre telecom isp filament stationery planner journals toner protein collagen vitamin vitamins supplement supplements capsules magnesium zinc minerals nutrition hydration'.split())
DEVICE = re.compile(r' (iphone|ipad|macbook|smartphone|smartphones|laptop|laptops|pixel|galaxy|phone|phones)( [a-z0-9]+){0,3}? (case|cases|cover|covers|protector|protectors|charger|chargers|cable|cables|holder|holders|mount|mounts|skin|skins|strap|straps|glass|sleeve|sleeves|stand|stands|pouch|wallet|grip|lens|adapter|dock|bag|bags) ')

# precompile triggers
TRIG = {}
for label, trigs in CONCEPTS.items():
    TRIG[label] = [(t, re.compile(r' ' + re.escape(norm(t).strip()) + r'(s|es)? '), (norm(t).strip() in AMBIG)) for t in trigs]
BRAND_RE = [(b, re.compile(r' ' + re.escape(norm(b).strip()) + r' ')) for b in BRANDS]

def count(rx, text, cap=6):
    return min(cap, len(rx.findall(text)))

IDENTITY_ONLY = {'gift cards & vouchers'}

# path compression: a leading digit = index into PREFIXES (expanded in app/lib/listings.ts)
PREFIXES = ['/products/', '/collections/', '/product/', '/product-category/', '/shop/', '/collections/all/products/', '/en/products/', '/produkt/', '/producto/', '/produit/']
def enc_path(p):
    if not p: return ''
    best = max((i for i, x in enumerate(PREFIXES) if p.startswith(x)), key=lambda i: len(PREFIXES[i]), default=None)
    return p if best is None else str(best) + p[len(PREFIXES[best]):]

def img_fields(imgs):
    """Images stored as one per-shop prefix ('imgp') + a suffix per catalog item ('cati'); omitted when a shop has none."""
    have = [i for i in imgs if i]
    if not have: return {}
    pre = os.path.commonprefix(have); pre = pre[:pre.rfind('/') + 1] if '/' in pre[8:] else ''
    return {'imgp': pre, 'cati': [i[len(pre):] if i else '' for i in imgs]}

import product_category as _pcm
def _canon_cat(c):
    """Shop business category: one label per kind (Electronics -> Tech, spelling variants)."""
    return _pcm.canon(c) if c else c

def cat_field(cat, tags, sells, category, shop='', website='', description=''):
    """Per catalog item: taxonomy node ('catc' = index + 100 x source: 0 title, 1 shop type/tags, 2 inferred; -1 none)."""
    if not cat: return {}
    titles = [t for t, *_rest in cat]
    if prodcat.is_adult_shop(shop, sells, None, description, website, category, titles):
        return {'catc': [TAXI['adult'] + 100] * len(cat)}  # source 1 = dedicated adult shop
    xi = getattr(catalog, 'last_cats', {}) or {}
    acc_shop = accessory_shop(tags, sells)
    nodes, srcs, orig = [], [], []
    # what the shop says it sells; the shop's name is only stripped from titles when the title would otherwise land
    # somewhere else ("Toth Lamb" paintings -> not meat; "Castle Hill Gin" gin stays gin)
    self_n = prodcat.match(sells.split(',')[0]) or prodcat.match(category)
    for t, pth, *_rest in cat:
        k = re.sub(r'[^a-z0-9]+', ' ', t.lower()).strip()
        ptype, _, tg = (xi.get(k) or '|').partition('|')
        # the shop's own name is not the product ("Toth Lamb" artists, "Kettle Fish"); classify without it first
        n, src = prodcat.classify_src(t, ptype, tg); o = n
        if n and self_n and n.split('/')[0] != self_n.split('/')[0] and shop:
            n2, s2 = prodcat.classify_src(prodcat.strip_name(t, shop), ptype, tg)
            if n2 != n: n, src = n2, s2
        # "Blood Orange & Raspberry 5cl" at a gin maker is gin, not fruit
        if n == 'food/produce' and re.search(r'\b\d+(?:[.,]\d+)?\s?(?:cl|ml|ltr|l)\b', t.lower()): n, src, o = '', -1, ''
        if is_accessory(t) or (acc_shop and (not n or n.startswith('electronics'))):
            if not n or n.startswith('electronics'): n = 'electronics/accessories'; src = max(src, 0)
        nodes.append(n); srcs.append(src); orig.append(o)
    # fallback: the shop's dominant category (or its own description) for items nothing matched
    have = [n for n in nodes if n]
    dom = ''
    if len(have) >= 3:
        c = collections.Counter(have); top = collections.Counter(n.split('/')[0] for n in have).most_common(1)[0]
        if top[1] >= 0.5 * len(have): dom = [n for n, _ in c.most_common() if n.split('/')[0] == top[0]][0]
    if not dom: dom = prodcat.match(sells.split(',')[0]) or prodcat.match(' '.join((tags or [])[:3])) or prodcat.match(category)
    out = []
    for n, sr, o, (t, *_) in zip(nodes, srcs, orig, cat):
        if not n and o and (not dom or dom.split('/')[0] == o.split('/')[0]): n, sr = o, 0   # "Satoshi Coffee Dark Roast"
        if n: out.append(TAXI[n] + 100 * sr)
        else:
            # never guess the shop's category for an item whose title names another kind of thing
            f = prodcat.format_node(t)
            out.append(TAXI[f] if f else (TAXI[dom] + 200 if dom else -1))
    return {'catc': out} if any(x >= 0 for x in out) else {}

def acc_field(cat, tags=None, sells=''):
    """Indices of catalog items that are accessories (title / vendor / product type cues) -> 'cata'."""
    xi = getattr(catalog, 'last_extra', {}) or {}
    if accessory_shop(tags, sells):
        acc = [i for i, it in enumerate(cat) if it[1]]
        return {'cata': acc} if acc else {}
    acc = [i for i, it in enumerate(cat) if it[1] and is_accessory(it[0], xi.get(re.sub(r'[^a-z0-9]+', ' ', it[0].lower()).strip(), ''))]
    return {'cata': acc} if acc else {}

def build_one(l):
    c = load(l['id'])
    cur = CUR.get(l['id'], {})
    status = 'unknown'
    if c: status = c.get('status', 'unknown')
    if c and c.get('dead_now'): status = 'dead'   # re-index found it unreachable this week (old content kept)
    if cur.get('status'): status = cur['status']
    t1 = []; t2 = [l['name'], l.get('description') or '']; t3 = []; t4 = []
    if c and c.get('status') == 'ok':
        h = c.get('home') or {}
        sp = c.get('shopify') or {}; w = c.get('woo') or {}
        t1 += sp.get('products', []) + sp.get('types', []) + sp.get('collections', []) + w.get('products', []) + w.get('categories', [])
        sm = c.get('sitemap') or {}
        if sm.get('n_prod_like', 0) > 5: t1 += sm.get('slugs', [])[:300]
        if c.get('manual'): t1.append(c['manual'])
        t2 += [h.get('title', ''), h.get('meta', ''), h.get('og_site', ''), h.get('keywords_meta', '')]
        t3 += h.get('h', []) + h.get('nav', []) + [x.split(':', 1)[-1] for x in h.get('jsonld', [])] + sp.get('tags', [])[:40]
        for s in c.get('subpages', []): t3 += [s.get('title', '')] + s.get('h', [])
        t4 += [h.get('text', '')] + [s.get('text', '') for s in c.get('subpages', [])]
        rd = c.get('reader') or {}
        if rd.get('ok'):
            lines = rd['text'].splitlines()
            t3 += [x for x in lines if x.strip().startswith(('#', '*', '-', '['))][:200]
            t4 += [rd['text'][:6000]]
    if cur.get('sells'): t2.append(cur['sells'])
    T1 = norm(' | '.join(t1)); T2 = norm(' | '.join(t2)); T3 = norm(' | '.join(t3)); T4 = norm(' | '.join(t4))
    # remove accessory phrases from device matching
    def dev_strip(T): return DEVICE.sub(' accessory ', T)
    D1, D2, D3 = dev_strip(T1), dev_strip(T2), dev_strip(T3)
    scores = {}; hits = collections.defaultdict(set)
    for label, trigs in TRIG.items():
        s = 0.0
        device_label = label in ('smartphones', 'iPhone', 'Samsung Galaxy', 'Google Pixel', 'laptops', 'MacBook / Apple', 'tablets')
        for t, rx, amb in trigs:
            a, b2, c3 = (D1, D2, D3) if device_label else (T1, T2, T3)
            n1, n2, n3 = count(rx, a), count(rx, b2, 3), count(rx, c3, 4)
            n4 = 0 if amb else count(rx, T4, 4)
            if label in IDENTITY_ONLY:  # e.g. most shops sell their own store gift card; only count it when the shop says so itself
                n1 = n3 = n4 = 0
            w = 0.5 if amb else 1.0
            v = w * (3 * min(n1, 4) + 3 * n2 + 1 * n3) + 0.4 * n4
            if v > 0:
                s += v
                if n1 or n2: hits[label].add(t)
        if s >= 3: scores[label] = s
    top = max(scores.values()) if scores else 0
    scores = {k: v for k, v in scores.items() if v >= max(3, 0.12 * top)}
    concepts = sorted(scores, key=lambda k: -scores[k])
    # brands only from catalog / identity text
    brands = [b for b, rx in BRAND_RE if rx.search(T1) or rx.search(T2)]
    rm = {t.lower() for t in cur.get('remove', [])}
    strong = [k for k in concepts if scores[k] >= 0.3 * top and k.lower() not in rm]
    weak = [k for k in concepts if k not in strong and k.lower() not in rm]
    tags = []
    for k in strong:
        tags.append(k)
        for t in sorted(hits[k]):
            if t not in tags and len(t) > 2: tags.append(t)
    removed_hits = set()
    for k in concepts:
        if k.lower() in rm: removed_hits |= {h.lower() for h in hits[k]}
    for b in brands:
        if b not in tags and b.lower() not in removed_hits: tags.append(b)
    for t in cur.get('tags', []):
        if t not in tags: tags.insert(0, t)
    tags = [x for x in tags if x.lower() not in rm]
    generic = {'privacy & security', 'software & apps', 'bitcoin merch', 'courses & education', 'events & tickets', 'news, media & podcasts', 'payments & bitcoin services', 'gift cards & vouchers', 'crafts & handmade', 'flowers & gifts'}
    main = [k for k in strong if k not in generic][:4] or strong[:3]
    sells = cur.get('sells') or (l.get('sells') or '') or (', '.join(main[:5]) if main else '')
    if sells and not cur.get('sells') and not l.get('sells'): sells = sells[0].upper() + sells[1:]
    gift_shop = 'gift cards & vouchers' in tags
    base, cat = catalog(l['id'], gift_shop)
    # BL-80: an old digest dead_now (e.g. a 403 from 2026-11-30) must not wipe a catalog
    # we have successfully refreshed since. Wayland, Corner, Seed Vault were showing 0 products
    # live while crawl/products held 52,227 / 3,393 / 32. Only trust dead_now when there is no
    # fresh catalog (fetched within 72 h).
    if status == 'dead' and cat and getattr(catalog, 'last_fetched', ''):
        try:
            import datetime as _dt
            _ft = _dt.datetime.fromisoformat(catalog.last_fetched.replace('Z', '+00:00'))
            if (_dt.datetime.now(_dt.timezone.utc) - _ft).total_seconds() < 72 * 3600:
                status = 'ok'
        except Exception:
            status = 'ok' if cat else status
    if status == 'dead': cat = []
    catkeys = {re.sub(r'[^a-z0-9]+', ' ', t.lower()).strip() for t, *_r in cat}
    site_terms = [t for t in (auto_terms(c) if c else []) if re.sub(r'[^a-z0-9]+', ' ', t.lower()).strip() not in catkeys]
    if not gift_shop: site_terms = [t for t in site_terms if not GIFT.search(t)]
    products = weak + site_terms[:160]
    return {
        'id': l['id'], 'name': l['name'].strip(), 'website': l.get('website'), 'category': _canon_cat(cur.get('category') or l.get('category')),
        'description': l.get('description'), 'lightningAccepted': l['lightningAccepted'], 'createdAt': l.get('createdAt'),
        'country': l.get('country') or None, 'sells': sells, 'tags': tags[:60], 'products': products,
        **ship_field(l['id'], l.get('shipsTo')),
        'cat': [it[0][:90] for it in cat], 'catp': [enc_path(it[1]) for it in cat], 'base': base if any(it[1] for it in cat) else '',
        **img_fields([it[2] if len(it)>2 else '' for it in cat]),
        **({'catPrice': [it[3] if len(it)>3 else '' for it in cat], 'catCur': [it[4] if len(it)>4 else '' for it in cat]} if any(len(it)>3 and it[3] for it in cat) else {}),
        **({'catStock': [it[5] if len(it)>5 else '' for it in cat]} if any(len(it)>5 and it[5] for it in cat) else {}),
        **({'priceCheckedAt': catalog.last_fetched} if getattr(catalog, 'last_fetched', '') else {}),
        **({'catalogSrc': catalog.last_src} if getattr(catalog, 'last_src', '') else {}),
        **({'catn': catalog.last_ncol} if getattr(catalog, 'last_ncol', 0) else {}),
        **acc_field(cat, tags, sells),
        **cat_field(cat, tags, sells, cur.get('category') or l.get('category') or '', l.get('name') or '', l.get('website') or '', l.get('description') or ''),
        **fav_for(l['id']),
        'siteStatus': status if status in ('ok', 'dead', 'blocked') else 'unknown',
        '_scores': {k: round(scores[k], 1) for k in concepts[:8]},
    }

_SHIP = None
_SHIP_OVERRIDES = None
def _ship_overrides():
    """Manual ships-to overrides (data/shipping_overrides.json) win over probes."""
    global _SHIP_OVERRIDES
    if _SHIP_OVERRIDES is None:
        try:
            raw = json.load(open(f'{B}/data/shipping_overrides.json'))
            _SHIP_OVERRIDES = (raw.get('shops') if isinstance(raw, dict) else None) or {}
        except Exception:
            _SHIP_OVERRIDES = {}
    return _SHIP_OVERRIDES

_TEXT_SHIP_SOURCES = {'policy-text', 'listing', 'shop-address'}
def ship_field(sid, listing_ships_to=''):
    """Per-country shipping evidence from data/shipping_countries.json (tools/ship_countries.py, zero AI).
    RULE (2026-12-02, the maintainer): countries come ONLY from a real checkout / cart country list or a platform
    shipping-zone API (source checkout / woo-checkout / woo-rates / shopify-zones) or a manual override. A record
    whose source is text (policy-text, listing, shop-address) is ignored here even if one is still in the file, and the
    listing's free-text shipsTo is NOT emitted for such shops (it is where a wrong 'Netherlands, Belgium' came from).
    Unknown = no 'ship' field, no 'shipsTo' text: the site then matches the shop's home country only (app/lib/ships.ts).
    Digital goods/services keep their listing text ('Worldwide (digital delivery)'), they ship nothing."""
    global _SHIP
    if _SHIP is None:
        try:
            _SHIP = json.load(open(f'{B}/data/shipping_countries.json'))
        except Exception:
            _SHIP = {}
    r = dict(_SHIP.get(sid) or {})
    ov = _ship_overrides().get(sid)
    if isinstance(ov, dict):
        for k in ('countries', 'regions', 'worldwide', 'except', 'level', 'url', 'evidence'):
            if k in ov:
                r[k] = ov[k]
        r['source'] = 'manual-override'
    if r.get('source') in _TEXT_SHIP_SOURCES:
        r = {}
    # gift cards / eSIMs the listing itself calls digital delivery: nothing is shipped, keep that one phrase
    digital_txt = {'shipsTo': listing_ships_to} if (listing_ships_to and re.search(r'\(digital delivery\)', listing_ships_to, re.I)) else {}
    if not r or r.get('level') in (None, 'none'):
        return dict(digital_txt)
    digital = (r.get('source') or '').startswith('digital')
    o = {'l': r['level'], 's': r.get('source') or ''}
    if r.get('countries'): o['c'] = r['countries']
    if r.get('regions'): o['r'] = r['regions']
    if r.get('worldwide'): o['w'] = 1
    if r.get('except'): o['x'] = r['except']
    if r.get('url'): o['u'] = r['url']
    if r.get('at'): o['at'] = r['at'][:10]
    return {**digital_txt, 'ship': o}

def load_excluded_ids() -> set:
    """Ids hidden from the public index. Reloaded from disk; do not cache at import time."""
    ids = set()
    path = f'{B}/data/excluded_ids.json'
    ids |= set(json.load(open(path)))
    unconf = f'{B}/data/excluded_unconfirmed_ids.json'
    if os.path.exists(unconf):
        data = json.load(open(unconf))
        ids |= set(data['ids'] if isinstance(data, dict) else data)
    return ids


def write_app_excluded(ids: set) -> None:
    """Ship the hide list with the app so the site can also drop a shop at request time."""
    os.makedirs(f'{B}/app/data', exist_ok=True)
    out = sorted(str(i) for i in ids)
    json.dump(out, open(f'{B}/app/data/excluded-ids.json', 'w'), separators=(',', ':'))


if __name__ == '__main__':
    # dead listings the maintainer approved removing (2026-11-24), plus Qerko: left out of the index entirely
    EXCL = load_excluded_ids()
    # duplicate shops (data/dedupe_merges.json, alias hosts, exact-host duplicates): dropped from the index, see tools/dedupe_guard.py
    try:
        sys.path.insert(0, f'{B}/tools')
        import dedupe_guard
        DUP = dedupe_guard.blocked([l for l in L if l['id'] not in EXCL])
    except Exception as _e:
        print('dedupe_guard failed, no duplicates dropped:', _e); DUP = {}
    print('duplicate listings dropped from the index:', len(DUP))
    EXCL |= set(DUP)
    docs = [build_one(l) for l in L if l['id'] not in EXCL]
    # Reload the hide list immediately before writing. A shop added to
    # excluded_ids.json during this long build must still be left out of
    # search-index.json and the product shards — otherwise a mid-pass hide
    # can ship live (BodyKits, 3 Dec 2026: EXCL was loaded at 18:55, the id
    # was added at 19:00, and the 19:04 index still included it).
    EXCL |= load_excluded_ids()
    dropped = [d['id'] for d in docs if d['id'] in EXCL]
    if dropped:
        docs = [d for d in docs if d['id'] not in EXCL]
        print('dropped', len(dropped), 'listing(s) added to the hide list during this build:', ', '.join(dropped))
    write_app_excluded(EXCL)
    sync_app_copy()
    dbg = {d['id']: d.pop('_scores') for d in docs}
    built_at = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    ps = export_product_search(docs, PREFIXES, built_at)
    out = {'builtAt': built_at, 'snapshotAt': SNAP_AT, 'count': len(docs), 'prefixes': PREFIXES,
           'taxo': TAXO, 'taxoLabel': [prodcat.NODES[n] for n in TAXO], 'broad': prodcat.BROAD, 'broadGeneric': sorted(prodcat.GENERIC), 'broadLead': prodcat.LEAD, 'hero': prodcat.HERO,
           'productCount': ps.get('products', 0), 'docs': docs}
    os.makedirs(f'{B}/app/data', exist_ok=True)
    json.dump(out, open(f'{B}/app/data/search-index.json', 'w'), ensure_ascii=False, separators=(',', ':'))
    json.dump(dbg, open(f'/tmp/bls/scores.json', 'w'))
    print('docs', len(docs), 'size', os.path.getsize(f'{B}/app/data/search-index.json'), 'products', ps.get('products'), 'psBytes', ps.get('bytesPublic'))
    print(collections.Counter(d['siteStatus'] for d in docs))
    print('no tags:', sum(1 for d in docs if not d['tags']))
