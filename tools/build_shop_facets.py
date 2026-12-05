#!/usr/bin/env python3
"""Precompute per-shop filter data for the public /shop/<slug> pages (zero AI, deterministic).

Runs after build_browse.py (reads app/public/ps/c/*.json + tree.json) and writes sharded files
  app/public/ps/sf/<k>.json      k = crc32(shopId) % SHARDS
      {"v":1, "shops": {shopId: ShopFile}}
ShopFile (column arrays, one entry per listable product of the shop, in catalog order; main store first,
then the shop's eSIM plans):
  n      product count
  st     store per item: 0 = ps (main), 1 = es (eSIM)
  g      global id per item within its store
  o      stock code: 0 in, 1 preorder, 2 unknown, 3 explicit sold out
  p      price in the shop currency (null if unknown / other currency)
  cur    shop currency
  c      category index per item (-1 = unclassified) into "cats"
  cats   [[key, label], ...]  browse leaf (or the node itself when items sit directly on a parent)
  f      [{"k","l","vals":[..],"a":[..per item..],"unit"?,"imp"?,"ia"?}]
         a[i] = value index | [value indexes] | -1 (not stated); ia[i] = imperial bucket index | -1
Only stated values (title, shop-assigned product categories/tags, option sizes) are used. Floor rules
(coverage share, >= 3 per value) are applied at request time by the shop filter API on the shop's catalog.
Non-fatal: any error leaves the previous app/public/ps/sf untouched.
"""
import json, os, sys, time, glob, shutil, re, zlib, collections
from multiprocessing import Pool
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_facets as bf
import shop_facet_rules as sr

ROOT = bf.ROOT
APP = bf.APP
PS = bf.PS
C_DIR = bf.C_DIR
ES = os.path.join(APP, 'public', 'es')
SF_DIR = os.environ.get('SHOP_FACETS_OUT') or os.path.join(PS, 'sf')
SHARDS = 32
STOCK = {'in': 0, 'preorder': 1, '': 2, 'out': 3}

SHOP_FACETS = {
    'cat': ('Category', True, None),
    'metal': ('Metal', True, ['Gold', 'Silver', 'Platinum', 'Palladium']),
    'bullion_form': ('Type', True, ['Coin', 'Bar', 'Round', 'Granules', 'Jewellery']),
    'bullion_weight': ('Weight', False, [x[0] for x in sr.BW_M]),
    'purity': ('Purity', True, sr.PURITY_ORDER),
    'year': ('Year', True, None),
    'mint': ('Mint / refinery', True, None),
    'esim_country': ('Country / region', True, None),
    'esim_data': ('Data', False, None),
    'esim_days': ('Validity', False, None),
}
SHOP_SINGLE_OK = {'metal', 'bullion_form', 'purity', 'mint', 'esim_country', 'esim_data'}
ORDER = ['cat', 'metal', 'bullion_form', 'bullion_weight', 'purity', 'year', 'mint', 'esim_country', 'esim_data', 'esim_days']

_AUX = {}
_LEAF = {}


def _init(aux, leaf):
    global _AUX, _LEAF
    _AUX = aux
    _LEAF = leaf
    bf._AUX = aux


def _price(x):
    try:
        v = float(str(x).replace(',', '.'))
        return v if v > 0 else None
    except Exception:
        return None


def load_store_ranges(root):
    """shop id -> (start, end) gid range, and shop index -> id."""
    meta = json.load(open(os.path.join(root, 'meta.json')))
    rng = {}
    for s in meta['shops']:
        rng[s['id']] = (s['start'], s['start'] + s['count'])
    return meta, rng


def stream_store(root, want=None):
    """Yield (shopId, [(gid, row), ...]) shop by shop, reading product shards sequentially.
    Rows without a product path (category rows) are skipped. Shops are contiguous gid ranges."""
    meta = json.load(open(os.path.join(root, 'meta.json')))
    ss = meta['shardSize']
    ranges = []
    for s in meta['shops']:
        if want is None or s['id'] in want:
            ranges.append((s['start'], s['start'] + s['count'], s['id']))
    ranges.sort()
    cur_shard, shard_rows = -1, []
    for start, end, sid in ranges:
        rows = []
        for g in range(start, end):
            sh, k = divmod(g, ss)
            if sh != cur_shard:
                try:
                    shard_rows = json.load(open(os.path.join(root, 'p', f'{sh}.json')))
                except Exception:
                    shard_rows = []
                cur_shard = sh
            if k >= len(shard_rows):
                continue
            r = shard_rows[k]
            if not r or not r[1]:
                continue
            rows.append((g, r))
        yield sid, rows


def load_shop_aux(sid):
    """title -> (path, brand_field, tags, option_sizes) for one shop's raw catalog."""
    f = os.path.join(bf.CRAWL, sid + '.json')
    m = {}
    try:
        d = json.load(open(f))
    except Exception:
        return m
    if not isinstance(d, dict):
        return m
    for p in d.get('items') or []:
        if isinstance(p, list) and len(p) > 2 and p[2] == 'p':
            m[p[0]] = (p[1] if len(p) > 1 else '', p[3] if len(p) > 3 else '', p[5] if len(p) > 5 else '',
                       p[9] if len(p) > 9 and isinstance(p[9], (list, tuple)) else [])
    return m


BULLION_CTX = re.compile(r'\b(?:bullion|coins?|bars?|granules?|ingots?|mint|refinery)\b|\b(?:gold|silver|platinum)\s+rounds?\b|\brounds?\s+(?:of\s+)?(?:gold|silver)\b', re.I)
METAL_FORM = re.compile(r'\b(?:gold|silver|platinum|palladium)\s+(?:bullion|coins?|bars?|rounds?|granules?|ingots?)\b', re.I)
JEWEL_ITEM = re.compile(r'\b(?:diamonds?|earrings?|rings?|pendants?|necklaces?|bracelets?|watch(?:es)?|studs?|charms?|cts?|carats?\s+diamond)\b', re.I)
APPAREL = re.compile(r'\b(?:t-?shirts?|shirts?|tee|hoodies?|jackets?|belts?|hats?|caps?|snapback|sunglasses|scar(?:f|ves)|headbands?|dress(?:es)?|socks?|jerseys?|sweatshirts?)\b', re.I)
NOT_BULLION = re.compile(r'\b(?:candy|candies|sweets?|diamonds?|ceramic|trinkets?|replica|game\s+pieces?|\d+\s*bar|ammunition|ammo|cartridges?|jhp|fmj|bthp|hollow\s+point|magazines?|colou?r|plated|chocolate|coin\s*purse|stainless)\b', re.I)


BULLION_CAT = re.compile(r'\b(?:gold|silver|platinum|palladium)\s+(?:bullion|coins?|bars?|rounds?|granules?|ingots?)\b|\bbullion\b', re.I)
BULLION_FORM_T = re.compile(r'\b(?:bullion|coins?|bars?|granules?|ingots?)\b|\b(?:gold|silver|platinum)\s+rounds?\b|\brounds?\s+(?:of\s+)?(?:gold|silver)\b', re.I)
JEWEL_PIECE = re.compile(r'\b(?:bracelets?|earrings?|rings?|pendants?|necklaces?|chokers?|anklets?|belly\s+bar|watches|watch|studs?|charms?|diamante|cubic\s+zirconia)\b', re.I)


def bullion_ctx(leaf, title, tags, brand_field):
    """Bullion / precious-metal product? Only stated signals: browse bullion leaf, 'bullion' in the title,
    a shop-assigned category like 'Gold Coins' / 'Gold Bars', or a title with metal + coin/bar/round/granule
    that is not a jewellery piece (bracelet, ring, necklace ...)."""
    t = title or ''
    if NOT_BULLION.search(t) or APPAREL.search(t):
        return False
    if (leaf or '').startswith('jewelry/bullion'):
        return True
    if re.search(r'\bbullion\b', t, re.I):
        return True
    cats = (brand_field or '') + ' | ' + (tags or '')
    cat_bullion = bool(BULLION_CAT.search(cats))
    dept = (leaf or '').split('/')[0]
    if JEWEL_PIECE.search(t) and not cat_bullion:
        return False
    if cat_bullion and dept in ('jewelry', 'other', 'food', ''):
        return True
    if dept not in ('jewelry', 'other', 'food', ''):
        return False
    return bool(re.search(r'\b(?:gold|silver|platinum|palladium)\b', t, re.I) and BULLION_FORM_T.search(t))


def item_facets(store, leaf, title, path, sid):
    a = bf.aux_lookup(sid, title, path) or ('', '', '', '', [])
    brand_field, tags = a[2] or '', a[3] or ''
    fx = {}
    canon = {}
    if store == 0 and leaf:
        ex = bf.extract(leaf, title, a[1] or bf.fsrc.decode_path(path), brand_field, tags, a[4] if len(a) > 4 else [],
                        catalog_title=a[0] or None)
        c = ex.pop('__canon', None) or {}
        for k, v in ex.items():
            if v:
                fx[k] = list(v) if isinstance(v, (list, tuple)) else [v]
        canon.update(c)
    tagtext = (brand_field + ' | ' + tags).replace(',', ' | ')
    if store == 1 or sr._ESIM.search(title or ''):
        for k, fn in (('esim_country', sr.esim_country), ('esim_data', sr.esim_data), ('esim_days', sr.esim_days)):
            v = fn(title)
            if v:
                fx[k] = v
    elif bullion_ctx(leaf, title, tags, brand_field):
        txt = (title or '') + ' | ' + tagtext
        m = sr.metals(txt)
        if m:
            fx['metal'] = m
        f = sr.forms(title, tagtext)
        if f:
            fx['bullion_form'] = f
        w = sr.bullion_weight_g(title)
        if w is not None:
            fx['bullion_weight'] = [sr.BW_M[sr.nearest(sr.BW_M, w)][0]]
            canon['bullion_weight'] = w
        p = sr.purity(title)
        if p:
            fx['purity'] = p
        y = sr.years(title)
        if y:
            fx['year'] = y
        mi = sr.mints(txt)
        if mi:
            fx['mint'] = mi
    return fx, canon


def _shop_job(job):
    sid, main_rows, es_rows = job
    items = []
    for store, rows in ((0, main_rows), (1, es_rows)):
        for g, r in rows:
            title = r[0] or ''
            leaf = _LEAF.get(g) if store == 0 else 'esim'
            fx, canon = item_facets(store, leaf, title, r[1], sid)
            items.append({'st': store, 'g': g, 'o': STOCK.get(r[5] or '', 2), 'p': _price(r[3]), 'cur': (r[4] or '').upper(),
                          'leaf': leaf if store == 0 else None, 'title': title, 'fx': fx, 'canon': canon,
                          'im': 1 if (len(r) > 2 and r[2]) else 0})
    return sid, items


def category_of(leaf, labels):
    """Category value for an item: its browse leaf, labelled by the tree (skip 'other')."""
    if not leaf or leaf == 'other':
        return None
    return (leaf, labels.get(leaf) or leaf.split('/')[-1].replace('-', ' ').capitalize())


def assemble(sid, items, labels):
    n = len(items)
    if not n:
        return None
    curc = collections.Counter(it['cur'] for it in items if it['cur'] and it['p'] is not None)
    cur = curc.most_common(1)[0][0] if curc else ''
    cats, cidx = [], {}
    cat = []
    for it in items:
        c = category_of(it['leaf'], labels)
        if c is None:
            cat.append(-1); continue
        if c[0] not in cidx:
            cidx[c[0]] = len(cats); cats.append([c[0], c[1]])
        cat.append(cidx[c[0]])
    out = {'n': n, 'st': [it['st'] for it in items], 'g': [it['g'] for it in items], 'o': [it['o'] for it in items],
           'p': [it['p'] if (it['p'] is not None and (not cur or it['cur'] == cur)) else None for it in items],
           'cur': cur, 'c': cat, 'cats': cats,
           # 2026-12-04: 1 = the product has an image. The shop page puts products without one after those with
           # one (never hidden).
           'im': [it.get('im', 1) for it in items]}
    if all(s == 0 for s in out['st']):
        del out['st']
    # facet values per item
    per = collections.defaultdict(list)   # fk -> list per item of value lists
    for i, it in enumerate(items):
        for fk, vals in it['fx'].items():
            per[fk].append((i, vals))
    # category facet from browse leaves (only when the shop spans more than one)
    if cats:
        per['cat'] = [(i, [cats[c][1]]) for i, c in enumerate(cat) if c >= 0]
    # precision gate: drop a facet value when it is hidden for the item's own browse node
    for fk in list(per):
        if fk == 'cat':
            continue
        per[fk] = [(i, vs) for i, vs in per[fk] if not bf.precision_hidden(items[i].get('leaf') or '', fk)]
        if not per[fk]:
            del per[fk]
    facets = []
    keys = [k for k in ORDER if k in per] + [k for k in bf.FACETS if k in per and k not in ORDER]
    for fk in keys:
        label, multi, order = SHOP_FACETS.get(fk) or bf.FACETS[fk]
        counts = collections.Counter(v for _, vals in per[fk] for v in set(vals))
        vals = [v for v in counts if counts[v] >= 1]
        if fk == 'year':
            vals.sort(key=lambda v: -int(v))
        elif fk in ('esim_data', 'esim_days'):
            vals.sort(key=_esim_num)
        elif order:
            vals.sort(key=lambda v: order.index(v) if v in order else 99)
        elif fk == 'cat':
            vals.sort(key=lambda v: (-counts[v], v.lower()))
        elif fk in bf.FACETS:
            ov = bf._ordered_vals(fk, counts)
            pos = {v: i for i, v in enumerate(ov)}
            vals.sort(key=lambda v: pos.get(v, len(pos)))
        else:
            vals.sort(key=lambda v: (-counts[v], v.lower()))
        # Single-value facet: keep it only when it splits the shop (some items lack the value), and never for
        # generic facets like brand/color. Bullion shops such as Gold with Coin then still get Metal = Gold.
        if len(vals) < 2 and fk not in SHOP_SINGLE_OK:
            continue
        if len(vals) < 2 and len(per[fk]) >= n:
            continue
        vi = {v: i for i, v in enumerate(vals)}
        a = [-1] * n
        for i, vs in per[fk]:
            ix = sorted({vi[v] for v in vs if v in vi})
            if ix:
                a[i] = ix[0] if len(ix) == 1 else ix
        fac = {'k': fk, 'l': label, 'vals': vals, 'a': a}
        if multi:
            fac['multi'] = 1
        if fk == 'bullion_weight':
            imp = [x[0] for x in sr.BW_I]
            ia = [-1] * n
            for i, it in enumerate(items):
                x = it['canon'].get(fk)
                if x is not None:
                    ia[i] = sr.nearest(sr.BW_I, x)
            fac['unit'] = 'weight'; fac['imp'] = imp; fac['ia'] = ia
        elif fk in bf.UNIT_KIND:
            kind = bf.UNIT_KIND[fk]
            imp = [lab for lab, _ in bf.fu.UNITS[kind]['i']]
            ia = [-1] * n
            for i, it in enumerate(items):
                x = it['canon'].get(fk)
                ix = bf.imperial_idxs(kind, x, imp)
                if ix:
                    ia[i] = ix[0] if len(ix) == 1 else ix
            fac['unit'] = kind; fac['imp'] = imp; fac['ia'] = ia
        facets.append(fac)
    out['f'] = facets
    return out


def _esim_num(v):
    if v == 'Unlimited':
        return 1e9
    m = re.match(r'([\d.]+)\s*(MB|GB|day)', v)
    if not m:
        return 0
    x = float(m.group(1))
    return x / 1024 if m.group(2) == 'MB' else x


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--shops', default='', help='comma-separated shop ids (default: all)')
    args = ap.parse_args()
    want = {x.strip() for x in args.shops.split(',') if x.strip()} or None
    t0 = time.time()
    tree = json.load(open(os.path.join(C_DIR, 'tree.json')))
    labels = {nd['k']: nd['l'] for nd in tree['nodes']}
    leaf = {}
    for f in glob.glob(os.path.join(C_DIR, '*.json')):
        name = os.path.basename(f)[:-5]
        if name == 'tree':
            continue
        lk = name.replace('~', '/')
        for g in json.load(open(f)).get('g') or []:
            leaf[g] = lk
    global _LEAF
    _LEAF = leaf
    # stream shop by shop (one process): main store first, then the shop's eSIM plans
    main_rows = dict(stream_store(PS, want))
    es_rows = dict(stream_store(ES, want)) if os.path.exists(os.path.join(ES, 'meta.json')) else {}
    shards = collections.defaultdict(dict)
    order = list(main_rows) + [s for s in es_rows if s not in main_rows]
    for sid in order:
        global _AUX
        _AUX = {sid: load_shop_aux(sid)}
        bf._AUX = _AUX
        # shared catalog lookup with decoded-path fallback (tools/facet_sources.py)
        cat = bf.fsrc.Catalog()
        try:
            d = json.load(open(os.path.join(bf.CRAWL, sid + '.json')))
            for p in (d.get('items') or []) if isinstance(d, dict) else []:
                if isinstance(p, list) and len(p) > 2 and p[2] == 'p':
                    cat.add(sid, p)
        except Exception:
            pass
        bf._CAT = cat
        _, items = _shop_job((sid, main_rows.get(sid) or [], es_rows.get(sid) or []))
        sf = assemble(sid, items, labels)
        main_rows.pop(sid, None); es_rows.pop(sid, None)
        if not sf:
            continue
        k = zlib.crc32(sid.encode()) % SHARDS
        shards[k][sid] = sf
    tmp = SF_DIR + '.tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    total = 0
    for k, d in shards.items():
        s = json.dumps({'v': 1, 'shards': SHARDS, 'shops': d}, separators=(',', ':'), ensure_ascii=False)
        open(os.path.join(tmp, f'{k}.json'), 'w').write(s)
        total += len(s)
    json.dump({'v': 1, 'shards': SHARDS, 'built': time.strftime('%Y-%m-%dT%H:%M:%S%z')}, open(os.path.join(tmp, 'meta.json'), 'w'))
    if want is None:
        old = SF_DIR + '.old'
        shutil.rmtree(old, ignore_errors=True)
        if os.path.exists(SF_DIR):
            os.rename(SF_DIR, old)
        os.rename(tmp, SF_DIR)
        shutil.rmtree(old, ignore_errors=True)
    nshops = sum(len(d) for d in shards.values())
    print(f'shop facets: {nshops} shops, {len(shards)} shards, {total / 1e6:.1f} MB -> {SF_DIR if want is None else tmp} ({time.time() - t0:.0f}s)')


if __name__ == '__main__':
    main()
