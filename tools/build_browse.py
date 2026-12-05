#!/usr/bin/env python3
"""Admin browse test (/admin/browse): classify every listable product into the
browse_tree departments with deterministic rules (zero AI) and write
app/public/ps/c/tree.json + one compact JSON per tree node with direct items.
Run after build_index (write_product_search wipes public/ps). Non-fatal in pipeline."""
import _paths  # noqa: E402
import json, sys, os, base64, time, collections, random, shutil
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import browse_tree as bt, prodcat
import tile_fit as _tile_fit
from write_product_search import _is_browse_junk
B = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app')
PS = os.path.join(B, 'public', 'ps')
STOCK = {'in': 0, 'preorder': 1, '': 2, 'out': 3}
TAXO = sorted(prodcat.NODES)
_SH = None
_CACHE = {}
CACHE_F = os.environ.get('BROWSE_CACHE') or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs', 'browse_cache.pkl')

def _rules_sig():
    import hashlib, glob
    h = hashlib.sha1()
    for f in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'browse_*.py'))):
        h.update(open(f, 'rb').read())
    return h.hexdigest()

def _work(sh):
    meta, ok, pcb, cats, ids = _SH
    size = meta['shardSize']; out = []; new = {}
    rows = json.load(open(f'{PS}/p/{sh}.json'))
    for k, r in enumerate(rows):
        g = sh * size + k
        title, path, img, price, cur, stock, si, node, flags = (list(r) + ['', '', '', '', '', '', 0, -1, 0])[:9]
        if not ok[si]:
            continue
        flags = int(flags or 0)
        if _is_browse_junk(title, path, price, flags, meta['shops'][si].get('base') or ''):
            continue
        hasn = isinstance(node, int) and node >= 0
        nn = TAXO[node % 100] if hasn else ''
        ck = (title, nn, node // 100 if hasn else -1, cats[pcb[g]] if g < len(pcb) else '', ids[si])
        key = _CACHE.get(ck, 0)
        if key == 0:
            key = bt.classify2(*ck)
            new[ck] = key
        key, how = key
        if key is None:
            continue
        try:
            p = round(float(price), 2) if price not in (None, '') else None
        except Exception:
            p = None
        out.append((key, g, si, p, cur or '', STOCK.get(stock, 2), title, how, img or ''))
    return out, new

def main():
    global _SH
    t0 = time.time()
    meta = json.load(open(f'{PS}/meta.json'))
    docs = {d['id']: d for d in json.load(open(f'{B}/data/search-index.json'))['docs']}
    pc = json.load(open(f'{PS}/pcat.json')); pcb = base64.b64decode(pc['b64']); cats = pc['cats']
    ok, ids = [], []
    for s in meta['shops']:
        d = docs.get(s['id']); ids.append(s['id'])
        ok.append(bool(d and d.get('siteStatus') != 'dead' and not d.get('adult')
                       and (d.get('category') or '').strip().lower() != 'adult'))
    _SH = (meta, ok, pcb, cats, ids)
    import pickle
    sig = _rules_sig()
    try:
        c = pickle.load(open(CACHE_F, 'rb'))
        if c.get('sig') == sig:
            _CACHE.update(c['m'])
    except Exception:
        pass
    with Pool(min(8, os.cpu_count() or 2)) as pool:
        parts = pool.map(_work, range(meta['shardCount']), chunksize=4)
    items = [x for p, _ in parts for x in p]
    m = dict(_CACHE)
    for _, n in parts:
        m.update(n)
    live = {it[6] for it in items}
    m = {k: v for k, v in m.items() if k[0] in live or v[0] is None}
    try:
        pickle.dump({'sig': sig, 'm': m}, open(CACHE_F + '.tmp', 'wb'), protocol=4); os.replace(CACHE_F + '.tmp', CACHE_F)
    except Exception as e:
        print('browse cache write failed', e)
    # an image suffix reused by many products of one shop is a placeholder/logo, not a product photo
    imgc = collections.Counter((it[2], it[8]) for it in items if it[8])
    # 2026-12-04: shops whose image host blocks hotlinking / is dead (403 challenge, 403, self-signed TLS, bot-wall 455).
    # Their products keep a stored image URL but the photo never loads, so they go to the later "no photo" band (never hidden).
    # Checked 2026-12-04 with 4 sampled product images per host.
    BAD_IMG_HOSTS = {'bitcoin-shop.si', 'biodegradablelife.co.uk', 'thebbqexperts.co.uk', 'combipower.nl', 'scorevivo.com',
                     'janneterink.nl', 'drivewaytyres.co.za', 'www.strongfirst.cz', 'www.kb5.cz', 'www.bramleigh.co.za'}
    from urllib.parse import urlparse as _up
    def _img_host(si, img):
        u = img if img.startswith('http') else (meta['shops'][si].get('imgp') or '') + img
        try:
            return (_up(u).hostname or '').lower()
        except Exception:
            return ''
    bad_img = {}
    def _bad(it):
        k = (it[2], it[8])
        v = bad_img.get(k)
        if v is None:
            v = _img_host(it[2], it[8]) in BAD_IMG_HOSTS
            bad_img[k] = v
        return v
    good = lambda it: bool(it[8]) and imgc[(it[2], it[8])] <= 3 and not _bad(it)
    by = collections.defaultdict(list)
    for it in items:
        by[it[0]].append(it)
    curs = sorted({it[4] for it in items})
    ci = {c: i for i, c in enumerate(curs)}
    od = os.environ.get('BROWSE_OUT') or os.path.join(PS, 'c'); tmp = od + '.tmp'
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    rnd = random.Random(7)
    for key, lst in by.items():
        # default order: stock state, then shops interleaved (round robin) so one shop can't fill page 1
        lst.sort(key=lambda x: (x[5] >= 3, not good(x), x[2], x[1]))
        q = collections.defaultdict(list); order = []
        for x in lst:
            if x[2] not in q: order.append(x[2])
            q[x[2]].append(x)
        res = []
        bandof = lambda x: 3 if x[5] >= 3 else (0 if good(x) and x[7] == 'r' else 1 if good(x) else 2)
        for band in (0, 1, 2, 3):
            qs = [[x for x in q[s] if bandof(x) == band] for s in order]
            qs = [z for z in qs if z]; rnd.shuffle(qs); i = 0
            while qs:
                nq = []
                for z in qs:
                    if i < len(z): res.append(z[i])
                    if i + 1 < len(z): nq.append(z)
                qs = nq; i += 1
        json.dump({'g': [x[1] for x in res], 's': [x[2] for x in res], 'p': [x[3] for x in res],
                   'c': [ci[x[4]] for x in res], 'o': [x[5] for x in res], 'i': [2 if good(x) and x[7]=='r' else 1 if good(x) else 0 for x in res]},
                  open(os.path.join(tmp, key.replace('/', '~') + '.json'), 'w'), separators=(',', ':'))
    direct = collections.Counter({k: len(v) for k, v in by.items()})
    TREE_ORDER = [k for k, *_ in bt.all_nodes()]
    # tile photo + popular row: title-rule products, in stock, with a real photo; spread over subcategories and shops
    import re as _re
    MERCH = _re.compile(r'\b(t-?shirts?|tee|tank|hoodie|sweatshirt|longsleeve|long\s+sleeve|hat|cap|beanie|sticker|decal|mug|poster|print|notebook|journal|tote|socks?|apparel|unisex)\b', _re.I)
    SHOW = {
            'tech': ['tech/tv/tvs', 'tech/phones/smartphones', 'tech/computers/laptops', 'tech/gaming/consoles', 'tech/audio/headphones',
                     'tech/cameras/cameras', 'tech/tablets/tablets', 'tech/phones/smartwatches', 'tech/computers/monitors', 'tech/audio/speakers'],
            'home': ['home/furniture/sofas', 'home/kitchen/coffee-machines', 'home/furniture/chairs', 'home/decor/lighting', 'home/appliances/vacuums', 'home/kitchen/cookware', 'home/furniture/tables', 'home/garden/grills', 'home/kitchen/kitchen-appliances'],
            'sports': ['sports/cycling', 'sports/fitness', 'sports/team-sports', 'sports/outdoor', 'sports/water-sports'],
            'auto': ['auto/tyres', 'auto/moto', 'auto/car-parts', 'auto/car-accessories'],
            'travel': ['travel/travel-gear', 'travel/trips'],
            'media': ['media/books', 'media/music', 'media/movies', 'media/art', 'media/instruments'],
            'office': ['office'],
            'other': ['other'],
            'fashion': ['fashion/clothing/tops', 'fashion/shoes/sneakers', 'fashion/bags/handbags', 'fashion/accessories/hats', 'fashion/accessories/sunglasses'],
        }
    BRAND = _re.compile(r"\b(apple|iphone|ipad|macbook|airpods|samsung|galaxy|sony|playstation|ps5|nintendo|xbox|lg|philips|bose|jbl|sennheiser|sonos|dyson|lenovo|dell|asus|logitech|garmin|canon|nikon|fujifilm|gopro|dji|lego|playmobil|barbie|hot\s+wheels|pok[eé]mon|rolex|omega|tag\s+heuer|seiko|casio|tissot|cartier|pandora|swarovski|nike|adidas|puma|new\s+balance|north\s+face|patagonia|levi'?s|ray-?ban|gucci|prada|louis\s+vuitton|ralph\s+lauren|tommy\s+hilfiger|calvin\s+klein|ugg|converse|vans|timberland|dr\.?\s*martens|weber|kitchenaid|nespresso|de'?longhi|smeg|bosch|miele|le\s+creuset|l'?or[eé]al|nivea|clinique|dior|chanel|lanc[oô]me|est[eé]e\s+lauder|yeti|stanley|trezor|ledger|coldcard|bitbox|makita|dewalt|milwaukee|shimano|specialized|trek|thule|samsonite|rimowa|nerf|disney|marvel|star\s+wars|harry\s+potter)\b", _re.I)
    _B = lambda w: _re.compile(r"\b(" + w + r")\b", _re.I)
    BRANDS = {
        'tech': _B(r"apple|iphone|ipad|macbook|airpods|samsung|galaxy|sony|playstation|ps5|nintendo|xbox|lg|philips|bose|jbl|sennheiser|sonos|lenovo|dell|asus|logitech|garmin|canon|nikon|fujifilm|gopro|dji|trezor|ledger|coldcard|bitbox"),
        'fashion': _B(r"nike|adidas|puma|new\s+balance|north\s+face|patagonia|columbia|levi'?s|ray-?ban|gucci|prada|louis\s+vuitton|dior|ralph\s+lauren|tommy\s+hilfiger|calvin\s+klein|ugg|converse|vans|timberland|dr\.?\s*martens"),
        'jewelry': _B(r"rolex|omega|tag\s+heuer|seiko|casio|tissot|cartier|pandora|swarovski|maple\s+leaf|krugerrand|philharmoniker|britannia|pamp|valcambi"),
        'home': _B(r"dyson|kitchenaid|nespresso|de'?longhi|smeg|bosch|miele|le\s+creuset|weber|philips|ikea|roborock|ecovacs|irobot|makita|dewalt"),
        'toys': _B(r"lego|playmobil|barbie|hot\s+wheels|pok[eé]mon|nerf|funko|hasbro|mattel|ravensburger"),
        'beauty': _B(r"l'?or[eé]al|nivea|clinique|dior|chanel|lanc[oô]me|est[eé]e\s+lauder|olaplex|cerave|la\s+roche"),
        'sports': _B(r"shimano|specialized|trek|garmin|nike|adidas|wilson|yeti|stanley|thule|osprey"),
    }
    NOTTOY = _re.compile(r"\b(funko|pop!|board\s*game|card\s*game|wargam\w*|miniatures?|figure|figurine|captain'?s\s+chair|duty\s+and\s+honor)\b", _re.I)
    TILE_PREF = {
        'sports': _re.compile(r'\b(bike|bicycle|fahrrad|cykel|velo|racer|mtb|mountain\s*bike|running\s+shoes?|laufschuhe?|football|soccer|basketball|tennis\s+racket)\b', _re.I),
        'auto': _re.compile(r'\b(\d+/\d+r\d+|tyres?|tires?|reifen|banden|pneus?|helmet|helm|casque|casco|brake\s+(pads?|discs?)|turbo|exhaust)\b', _re.I),
        'travel': _re.compile(r'\b(suitcase|koffer|trolley|cabin\s+bag|reisekoffer|luggage\s+(set|bag|case)|hotel|flight|flug|airline|boarding|helicopter)\b', _re.I),
        'media': _re.compile(r'\b(paperback|hardcover|hardback|isbn|vinyl|lp\b|album|dvd|blu-?ray|novel|taschenbuch)\b', _re.I),
        'office': _re.compile(r'\b(notebook|notepad|pen\b|pencil|stapler|folder|envelope|highlighter|whiteboard|calculator|binder|diary|planner)\b', _re.I),
        'other': _re.compile(r'.', _re.I),
        'sports/water-sports': _re.compile(r'\b(surfboard|paddle\s*board|sup\s+board|kayak|kajak|packraft|wetsuit|snowboard|ski\s+poles?|skis?\b|ice\s+skates?|snowshoe|tauchcomputer|diving)\b', _re.I),
    }
    PICKVETO = _re.compile(r"\b(compatible|replacement|ersatz|remplacement|spare|refill|olympic|incline|bench\s+press|hps|grow|verrou|attache|parts?|sticker|holographic|kate\s+spade|case-?mate|otterbox|spigen|casetify|template|sample\s+pack|expansion|presets?|samples|loops)\b", _re.I)
    CASESHOP = [bool(_re.search(r'\b(case|cases|cover|covers|skins?)\b', s_.get('name') or '', _re.I)) for s_ in meta['shops']]
    def picks(key, n):
        top = key.split('/')[0]
        show = [k for k in SHOW.get(key, []) if k in by]
        # tree order: the first child of a category is its main product (smartphones, laptops, TVs, consoles ...)
        if show:
            leaves = show
        else:
            kids = [k for k in TREE_ORDER if k in by and (k == key or k.startswith(key + '/')) and (k != 'tech/gaming/digital' or k == key)]
            # prefer real subcategories; keep the node itself when it has no children (Office, Other, a category like Accessories)
            deep = [k for k in kids if k.count('/') >= (2 if 'accessor' in key else 1)]
            leaves = deep or [k for k in kids if k == key] or kids
        def ok(x, hows):
            return x[7] in hows and x[5] == 0 and good(x) and x[3] and (top == 'fashion' or not MERCH.search(x[6])) and (top == 'toys' or not NOTTOY.search(x[6])) and not PICKVETO.search(x[6]) and not CASESHOP[x[2]]
        hows = ('r', 'n', 'o') if top in ('office', 'other') or key in ('office', 'other') else ('r',)
        pools = [[x for x in by[k] if ok(x, hows)] for k in leaves]
        # 2026-12-04 the maintainer (silver coin on the Gold tile): the photo must come from a product whose title fits its node
        _fp = [[x for x in p_ if _tile_fit.fits(k, x[6])] for k, p_ in zip(leaves, pools)]
        if any(_fp):
            pools = _fp
        # well-known brands first (stable: keeps the shop-interleaved featured order inside each group)
        brx = BRANDS.get(top)
        pref = TILE_PREF.get(key) or TILE_PREF.get(top)
        def rank(x):
            return (0 if brx is not None and brx.search(x[6]) else 1,
                    0 if pref is not None and pref.search(x[6]) else 1)
        pools = [sorted(p_, key=rank) for p_ in pools]
        pools = [p_ for p_ in pools if p_]
        if not pools and top in ('other', 'office'):
            pools = [[x for x in by[k] if x[5]==0 and good(x) and x[3]] for k in leaves]
            pools = [p_ for p_ in pools if p_]
        out, shops, i = [], set(), 0
        while len(out) < n and any(i < len(p_) for p_ in pools):
            for p_ in pools:
                if i < len(p_) and p_[i][2] not in shops and len(out) < n:
                    out.append(p_[i][1]); shops.add(p_[i][2])
            i += 1
        return out
    nodes = []
    for key, label, level, parent in bt.all_nodes():
        tot = sum(v for k, v in direct.items() if k == key or k.startswith(key + '/'))
        nd = {'k': key, 'l': label, 'd': level, 'p': parent, 'n': tot, 'own': direct.get(key, 0)}
        if tot:
            pk = picks(key, 12 if level == 1 else 4)
            if pk:
                nd['pg'] = pk[0]
                nd['pgs'] = pk[:4]
                if level == 1:
                    nd['top'] = pk
        nodes.append(nd)
    total = len(items)
    tree = {'built': meta.get('built'), 'total': total, 'curs': curs, 'nodes': nodes}
    json.dump(tree, open(os.path.join(tmp, 'tree.json'), 'w'), separators=(',', ':'))
    shutil.rmtree(od, ignore_errors=True); os.rename(tmp, od)
    dept = collections.Counter(it[0].split('/')[0] for it in items)
    print(f'browse: {total} products, classified {100*(total-dept["other"])/max(total,1):.1f}% , {time.time()-t0:.0f}s')
    print(' '.join(f'{k}={v}' for k, v in dept.most_common()))
    if '--sample' in sys.argv:
        with open((_paths.WORK_S + '/browse-work/sample.txt'), 'w') as f:
            for key in sorted(by):
                f.write(f'## {key} {len(by[key])}\n')
                for x in rnd.sample(by[key], min(15, len(by[key]))):
                    f.write(f'   {meta["shops"][x[2]].get("id","")[:6]} {x[6][:90]}\n')

if __name__ == '__main__':
    main()
