#!/usr/bin/env python3
"""Export a sharded, CDN-hosted product search index.

Catalogs are too large to import into the Next.js serverless bundle once
shops are uncapped (some already have 20k–25k products). This writes:

  app/public/ps/meta.json          shops, shard layout, counts
  app/public/ps/p/{n}.json         compact product shards
  app/public/ps/inv/{prefix}.json  inverted title index (stemmed tokens + bigrams)
  app/public/ps/nodes.json         taxonomy node -> product ids (broad browse)
  app/public/ps/money.json         numeric prices + currency for sort/filter
  app/public/ps/browse.json       shop-interleaved browse order (quality first)
  app/data/featured-pool.json      scored homepage mix pool (bundled; daily rotation in the app)

eSIM data plans (tools/esim.py, deterministic) are written to a second store with the
same layout, app/public/es/ (served on /esims, like gift cards on /gift-cards), and are
left out of /ps. Their shops stay listed everywhere; meta.json of /es also lists
`esimShops` (every indexed shop whose own name/description mentions eSIM).

Then it strips bulky catalog arrays from the shop docs so search-index.json
stays small. Tokenization matches app/lib/search/engine.ts. Zero AI tokens.
"""
from __future__ import annotations

import _paths  # noqa: E402
import json, os, re, shutil, time, unicodedata, collections, random
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urljoin

import regex as rx
from catalog import drop_catalog_row, NONPROD_TITLE
from affiliates import sync_app_copy
import prodcat
import xterms
import esim as esimcls
import product_category as pcat_mod
import featured_mix
import esim_coverage
import base64
import facet_sources as fsrc
import facet_units as fu

_FSRC_CAT = None
def _catalog_extra_text(sid: str, title: str, path: str) -> str:
    """Extra searchable text from the shared facet sources: the full catalog title when the shard title is cut, and the
    stated variant option values when they state a cable length (Rokform PowerTrip: 0.5 m / 1 m / 2 m)."""
    global _FSRC_CAT
    if _FSRC_CAT is None:
        _FSRC_CAT = fsrc.load_catalog(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'crawl', 'products'))
    e, _how = _FSRC_CAT.lookup(sid, title, path)
    if not e:
        return ''
    parts = []
    if e[0] and len(e[0]) > len(title or ''):
        parts.append(e[0])
    opts = e[4] or []
    if opts:
        allt = (title or '') + ' | ' + (e[0] or '')
        if fu.CABLE_WORD.search(allt) and not fu.NOT_CABLE.search(title or '') and fu.option_lengths_m(opts):
            parts.append(' ; '.join(opts))
    return ' | '.join(parts)

B = Path(_paths.ROOT_S)
PUB = B / 'app' / 'public' / 'ps'
ES_PUB = B / 'app' / 'public' / 'es'
FEAT = B / 'app' / 'data' / 'featured-pool.json'
SHARD_SIZE = 2500
PREVIEW_N = 8

# --- Adult default-feed filter (the maintainer 2026-11-30 ). Zero AI, recomputed on every build. ---
# The product node 'adult' (tools/prodcat.py + build_index.cat_field) is the main signal. On top of it:
#  * a shop is adult when its business category is Adult, it is listed in data/adult_shop_ids.json, or at
#    least half of its (>=5) products are adult; then every product of that shop is filed under adult;
#  * a few strong title phrases prodcat misses are filed under adult too (narrow on purpose:
#    concrete vibrators, chain lube, 'Escort' car parts, 'sexy' perfumes etc. are NOT matched here).
# The app hides adult shops/products from default feeds; adult-intent searches and the Adult category show them.
_TAXO = sorted(prodcat.NODES)
ADULT_NODE = _TAXO.index('adult')


def _taxo_name(node) -> str:
    return _TAXO[node % 100] if isinstance(node, int) and node >= 0 else ''
ADULT_SHOPS_FILE = B / 'data' / 'adult_shop_ids.json'
ADULT_EXTRA_TITLE = re.compile(
    r"\b(vibrating (?:egg|bullet|panties)|intimate lube|pornhub|nubiles|brazzers|erotic tarot|erotik orakel"
    r"|kama ?sutra (?:spiel\w*|cards?|karten|kocke|dice|w\u00fcrfel)|fake penis|silikon penis|sex ?toys?|sextoys?|dildos?|butt ?plugs?|masturbat\w*)\b"
    r"|\(\+18\)", re.I)


def _adult_shop_ids() -> set:
    try:
        d = json.loads(ADULT_SHOPS_FILE.read_text())
        ids = d.get('ids') if isinstance(d, dict) else d
        return set(ids or [])
    except Exception:
        return set()


def adult_shop(d: dict, nodes: list, catn: int, listed: set) -> bool:
    if (d.get('category') or '').strip().lower() == 'adult' or d.get('id') in listed:
        return True
    prod = [n for n in nodes[catn:] if n is not None]
    if len(prod) < 5:
        return False
    a = sum(1 for n in prod if isinstance(n, int) and n >= 0 and n % 100 == ADULT_NODE)
    return a >= 0.5 * len(prod)

# Same punctuation / stem rules as engine.ts
_AR_DROP = rx.compile(r'[\u0640\u064B-\u065F\u0670\u06D6-\u06ED]')
_LATIN = rx.compile(r'[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]+')
_MARKS = rx.compile(r'[\u0300-\u036f]')
_SPLIT = rx.compile(r'[^\p{L}\p{N}\p{M}]+')
_STEM_KEEP = rx.compile(r'(ss|us|is|os)$')
_STEM_ES = rx.compile(r'(xes|ches|shes|sses|zes)$')
_ASCII = rx.compile(r'^[a-z0-9]+$')
_DIM = rx.compile(r'(^| )(2|3|4|two|three|four) d(?= |$)')
_RES = rx.compile(r'(^| )(2|4|5|8) k(?= |$)')
_DIM_WORD = {'two': '2', 'three': '3', 'four': '4'}


def normalize(s: str) -> str:
    t = unicodedata.normalize('NFC', s or '')
    t = _AR_DROP.sub('', t)
    t = (t.replace('إ', 'ا').replace('أ', 'ا').replace('آ', 'ا').replace('ٱ', 'ا')
           .replace('ى', 'ي').replace('ؤ', 'و').replace('ئ', 'ي'))
    t = t.lower()

    def fold(m):
        w = unicodedata.normalize('NFKD', m.group(0))
        return _MARKS.sub('', w)

    t = _LATIN.sub(fold, t)
    t = rx.sub(r"[’'`´]", '', t)
    t = t.replace('&', ' and ')
    t = _SPLIT.sub(' ', t).strip()
    # '3-D', '3 D', 'three d' -> '3d' (same for 2d/4d); mirrors engine.ts normalize
    t = _DIM.sub(lambda m: m.group(1) + _DIM_WORD.get(m.group(2), m.group(2)) + 'd', t)
    t = _RES.sub(r'\1\2k', t)  # '4 K' -> '4k'
    return t


def stem(w: str) -> str:
    if not _ASCII.match(w):
        return w
    if len(w) <= 3 or w[0].isdigit():
        return w
    if w.endswith('ies') and len(w) > 4:
        return w[:-3] + 'y'
    if _STEM_KEEP.search(w):
        return w
    if _STEM_ES.search(w):
        return w[:-2]
    if w.endswith('s') and not w.endswith('ss'):
        return w[:-1]
    return w


def tokens(s: str) -> list[str]:
    return [stem(w) for w in normalize(s).split(' ') if w]


def grams(toks: list[str]) -> list[str]:
    out = list(toks)
    for i in range(len(toks) - 1):
        out.append(toks[i] + ' ' + toks[i + 1])
    return out


def shard_name(term: str) -> str:
    p = (term[:2] if len(term) >= 2 else (term or '_'))
    safe = rx.sub(r'[^a-z0-9]+', '_', p)
    if not safe or safe == '_':
        # keep a single first-char bucket for non-ascii / punctuation
        ch = term[:1] if term else '_'
        hx = '_u' + '_'.join(f'{ord(c):x}' for c in ch)
        return hx[:40]
    return safe


def parse_amount(s: str):
    if not s:
        return None
    t = str(s).strip()
    if not t:
        return None
    t = t.replace(' ', '').replace('\xa0', '')
    # 1.234,56 vs 1,234.56
    if t.count(',') == 1 and t.count('.') == 0:
        t = t.replace(',', '.')
    elif t.count(',') == 1 and t.rfind(',') > t.rfind('.'):
        t = t.replace('.', '').replace(',', '.')
    else:
        t = t.replace(',', '')
    t = rx.sub(r'[^0-9.+-]', '', t)
    if not t or t in '+-.':
        return None
    try:
        return float(Decimal(t))
    except (InvalidOperation, ValueError):
        return None



BROWSE_SEED = 20261126


def _is_browse_junk(title: str, path: str, price: str, flags: int, shop_base: str) -> bool:
    """Collections, blog/legal/info pages, and checkout add-ons are not browse products."""
    if not path or (flags & 2):
        return True
    if title and NONPROD_TITLE.match(title.strip()):
        return True
    url = urljoin(shop_base or 'https://invalid.example/', path)
    try:
        return bool(drop_catalog_row(url, price=price or ''))
    except Exception:
        return bool(drop_catalog_row(path, price=price or ''))


def interleave_shop_ids(shop_to_ids: dict, rng: random.Random) -> list:
    """Round-robin one id per shop so a screen shows many shops, not one catalog."""
    shops = [s for s, ids in shop_to_ids.items() if ids]
    rng.shuffle(shops)
    queues = []
    for s in shops:
        ids = list(shop_to_ids[s])
        rng.shuffle(ids)
        queues.append(ids)
    out = []
    while queues:
        nxt = []
        for q in queues:
            if not q:
                continue
            out.append(q.pop(0))
            if q:
                nxt.append(q)
        queues = nxt
    return out


def build_browse_order(records: list, shops: list, built_at: str) -> dict:
    """Quality-first, shop-interleaved id list for no-query /search relevance.

    Tier 0: image + price + currency + known in-stock (or preorder)
    Tier 1: image + price + currency (stock unknown, not sold out)
    Tier 2: image, not sold out
    Tier 3: other real product URLs, not sold out
    Then sold-out real products, so a deep scroll can still reach them.
    Junk (collections, blog/legal/info, non-product titles) is excluded.
    """
    bases = [(s.get('base') or '') for s in shops]
    tiers = [collections.defaultdict(list) for _ in range(4)]
    soldout = collections.defaultdict(list)
    junk = 0
    for gid, rec in enumerate(records):
        title, path, img, price, currency, stock, si, _node, flags = (list(rec) + ['', '', '', '', '', '', 0, -1, 0])[:9]
        si = int(si or 0)
        flags = int(flags or 0)
        base = bases[si] if 0 <= si < len(bases) else ''
        if _is_browse_junk(title or '', path or '', price or '', flags, base):
            junk += 1
            continue
        if (stock or '') == 'out':
            soldout[si].append(gid)
            continue
        has_img = bool(img)
        has_money = bool(price and currency)
        known_in = (stock or '') in ('in', 'preorder')
        if has_img and has_money and known_in:
            tiers[0][si].append(gid)
        elif has_img and has_money:
            tiers[1][si].append(gid)
        elif has_img:
            tiers[2][si].append(gid)
        else:
            tiers[3][si].append(gid)

    rng = random.Random(BROWSE_SEED)
    ids: list[int] = []
    quality_count = 0
    for i, tier in enumerate(tiers):
        ids.extend(interleave_shop_ids(tier, rng))
        if i == 1:
            quality_count = len(ids)
    ids.extend(interleave_shop_ids(soldout, rng))
    return {
        'builtAt': built_at,
        'qualityCount': quality_count,
        'ids': ids,
        'junkExcluded': junk,
        'soldOut': sum(len(v) for v in soldout.values()),
        'tier0': sum(len(v) for v in tiers[0].values()),
        'tier1': sum(len(v) for v in tiers[1].values()),
        'tier2': sum(len(v) for v in tiers[2].values()),
        'tier3': sum(len(v) for v in tiers[3].values()),
    }


def write_browse_order(records: list, shops: list, built_at: str, pub: Path = PUB) -> dict:
    browse = build_browse_order(records, shops, built_at)
    payload = {k: browse[k] for k in ('builtAt', 'qualityCount', 'ids')}
    (pub / 'browse.json').write_text(json.dumps(payload, separators=(',', ':')))
    return browse


def export_browse_from_pub() -> int:
    """Rebuild only browse.json from the shards already on disk. Does not wipe /ps."""
    meta = json.loads((PUB / 'meta.json').read_text())
    records = []
    for i in range(int(meta.get('shardCount') or 0)):
        records.extend(json.loads((PUB / 'p' / f'{i}.json').read_text()))
    built_at = meta.get('builtAt') or time.strftime('%Y-%m-%dT%H:%M:%S%z')
    browse = write_browse_order(records, meta.get('shops') or [], built_at)
    stats = {k: browse[k] for k in browse if k != 'ids'}
    stats['ids'] = len(browse['ids'])
    stats['bytes'] = (PUB / 'browse.json').stat().st_size
    print('browse-order', json.dumps(stats), flush=True)
    return 0


class _Store:
    """One sharded search store (the main /ps or the eSIM /es): same file layout for both."""

    def __init__(self, pub: Path):
        self.pub = pub
        self.shops: list = []
        self.records: list = []
        self.inv = collections.defaultdict(list)
        self.nodes = collections.defaultdict(list)
        self.pcat: list = []   # product-level filter category per record (tools/product_category.py), main store only
        self.money_price: list = []
        self.money_cur: list = []
        self.currencies: list[str] = []
        self.cur_i: dict = {}

    def cur_id(self, code: str) -> int:
        c = (code or '').upper()
        if not c:
            return -1
        if c not in self.cur_i:
            self.cur_i[c] = len(self.currencies)
            self.currencies.append(c)
        return self.cur_i[c]

    def add(self, rec: list, pcat: str | None = None, extra_text: str = '') -> int:
        gid = len(self.records)
        self.records.append(rec)
        if pcat is not None:
            self.pcat.append(pcat)
        self.money_price.append(parse_amount(rec[3]))
        self.money_cur.append(self.cur_id(rec[4]))
        _tt = tokens(rec[0] or '')
        # other-language / compound / spec / model-code terms (tools/xterms.py, zero AI): 'schroeven' finds 'screws'
        extra = set()
        if extra_text:
            # stated variant lengths / full catalog title (tools/facet_sources.py): '1m' finds a cable sold in 0.5 m / 1 m / 2 m
            extra = xterms.spec_terms(extra_text) | set(tokens(extra_text))
        for g in set(grams(_tt)) | xterms.index_terms(rec[0] or '', _tt) | extra:
            if g:
                self.inv[g].append(gid)
        node = rec[7]
        if isinstance(node, int) and node >= 0:
            self.nodes[str(node % 100)].append(gid)
        return gid

    def write(self, prefixes: list, built_at: str, extra_meta: dict | None = None) -> dict:
        pub = self.pub
        if pub.exists():
            shutil.rmtree(pub)
        (pub / 'p').mkdir(parents=True)
        (pub / 'inv').mkdir(parents=True)
        records = self.records
        shard_count = (len(records) + SHARD_SIZE - 1) // SHARD_SIZE if records else 0
        for i in range(shard_count):
            chunk = records[i * SHARD_SIZE:(i + 1) * SHARD_SIZE]
            (pub / 'p' / f'{i}.json').write_text(json.dumps(chunk, ensure_ascii=False, separators=(',', ':')))
        by_shard = collections.defaultdict(dict)
        for term, ids in self.inv.items():
            uniq = []
            last = -1
            for x in ids:
                if x != last:
                    uniq.append(x)
                    last = x
            by_shard[shard_name(term)][term] = uniq
        for name, payload in by_shard.items():
            (pub / 'inv' / f'{name}.json').write_text(json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
        if self.pcat and len(self.pcat) == len(records):
            cats = sorted(set(self.pcat))
            ci = {c: i for i, c in enumerate(cats)}
            (pub / 'pcat.json').write_text(json.dumps({'builtAt': built_at, 'n': len(records), 'cats': cats, 'b64': base64.b64encode(bytes(ci[c] for c in self.pcat)).decode()}, separators=(',', ':')))
        (pub / 'nodes.json').write_text(json.dumps(self.nodes, ensure_ascii=False, separators=(',', ':')))
        (pub / 'money.json').write_text(json.dumps({
            'currencies': self.currencies,
            'price': self.money_price,
            'cur': self.money_cur,
        }, ensure_ascii=False, separators=(',', ':')))
        meta = {
            'builtAt': built_at,
            'productCount': len(records),
            'shopCount': len(self.shops),
            'shardSize': SHARD_SIZE,
            'shardCount': shard_count,
            'invShards': len(by_shard),
            'prefixes': prefixes,
            'shops': self.shops,
            **(extra_meta or {}),
        }
        (pub / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, separators=(',', ':')))
        browse = write_browse_order(records, self.shops, built_at, pub)
        return {'products': len(records), 'shops': len(self.shops), 'invTerms': len(self.inv),
                'invShards': len(by_shard), 'shardCount': shard_count, 'browse': browse}


def _shop_entry(d: dict, imgp: str, start: int, count: int, catn: int, is_adult_shop: bool) -> dict:
    return {
        'id': d['id'],
        'name': (d.get('name') or '').strip(),
        'base': d.get('base') or '',
        'imgp': imgp,
        'start': start,
        'count': count,
        'catn': catn,
        'priceCheckedAt': d.get('priceCheckedAt') or '',
        'catalogSrc': d.get('catalogSrc') or '',
        'fav': d.get('fav') or '',
        'category': d.get('category') or '',
        'shipsTo': d.get('shipsTo') or '',
        'createdAt': d.get('createdAt') or '',
        'countryId': (d.get('country') or {}).get('id') if isinstance(d.get('country'), dict) else '',
        'countryCode': (d.get('country') or {}).get('code') if isinstance(d.get('country'), dict) else '',
        **({'adult': 1} if is_adult_shop else {}),
    }


def export_product_search(docs: list, prefixes: list, built_at: str) -> dict:
    """Write shards (main /ps + eSIM /es), strip bulky arrays from docs in place, return stats."""
    # Keep app/data/affiliate_links.json in sync. Stored paths and catalogs stay raw.
    sync_app_copy()
    main = _Store(PUB)
    es = _Store(ES_PUB)
    featured_candidates = []
    esim_shop_ids = []
    esim_stats = {'shops': {}, 'products': 0, 'samples': {}}

    adult_listed = _adult_shop_ids()
    adult_stats = {'shops': [], 'products': 0, 'extraTitle': 0}
    for si, d in enumerate(docs):
        cat = d.get('cat') or []
        catp = d.get('catp') or []
        cati = d.get('cati') or []
        price = d.get('catPrice') or []
        cur = d.get('catCur') or []
        stock = d.get('catStock') or []
        catc = list(d.get('catc') or [])
        is_adult_shop = adult_shop(d, catc, int(d.get('catn') or 0), adult_listed)
        _pn = [(_taxo_name(x), x // 100) for x in catc[int(d.get('catn') or 0):] if isinstance(x, int) and x >= 0]
        techy = pcat_mod.shop_is_techy(d.get('category') or '', [a for a, _ in _pn] + [''] * (len(catc[int(d.get('catn') or 0):]) - len(_pn)), [b for _, b in _pn] + [-1] * (len(catc[int(d.get('catn') or 0):]) - len(_pn)))
        if is_adult_shop:
            d['adult'] = 1
            adult_stats['shops'].append(d.get('name') or d['id'])
        else:
            d.pop('adult', None)
        # eSIM split (tools/esim.py): deterministic, recomputed on every build
        sname, sdesc, sweb = d.get('name') or '', d.get('description') or '', d.get('website') or ''
        if esimcls.shop_mentions_esim(sname, sdesc, sweb):
            esim_shop_ids.append(d['id'])
        dedicated = esimcls.dedicated_shop(d['id'], sname, sweb)
        ptypes = esimcls.shop_types(d['id']) if (cat and esimcls.needs_types(cat, sname, sdesc, sweb)) else None
        cata = set(d.get('cata') or [])
        catn = int(d.get('catn') or 0)
        imgp = d.get('imgp') or ''
        start = len(main.records)
        es_start = len(es.records)
        es_catn = 0
        for i, title in enumerate(cat):
            path = catp[i] if i < len(catp) else ''
            is_col = i < catn
            flags = 0
            if i in cata:
                flags |= 1
            if is_col:
                flags |= 2
            node = catc[i] if i < len(catc) else -1
            if node is None:
                node = -1
            if is_adult_shop:
                if not (isinstance(node, int) and node >= 0 and node % 100 == ADULT_NODE):
                    node = ADULT_NODE + 100  # source 1 = shop type
            elif not (isinstance(node, int) and node >= 0 and node % 100 == ADULT_NODE) and title and ADULT_EXTRA_TITLE.search(title):
                node = ADULT_NODE
                adult_stats['extraTitle'] += 1
            item_adult = isinstance(node, int) and node >= 0 and node % 100 == ADULT_NODE
            img_s = cati[i] if i < len(cati) else ''
            pr = price[i] if i < len(price) else ''
            cu = cur[i] if i < len(cur) else ''
            st = stock[i] if i < len(stock) else ''
            rec = [title or '', path or '', img_s or '', pr or '', cu or '', st or '', 0, int(node), flags]
            is_es = ptypes is not None and esimcls.is_esim_product(
                d['id'], title or '', ptypes.get(esimcls.norm_title(title)) or '', dedicated)
            if is_es:
                rec[6] = len(es.shops)  # this shop's index in the eSIM store (appended below)
                es.add(rec)
                if is_col:
                    es_catn += 1
                else:
                    esim_stats['products'] += 1
                    smp = esim_stats['samples'].setdefault(d.get('name') or d['id'], [])
                    if len(smp) < 5:
                        smp.append(title)
                continue
            rec[6] = si
            if item_adult and not is_col:
                adult_stats['products'] += 1
            main.add(rec, pcat_mod.product_category(title or '', _taxo_name(node), (node // 100) if isinstance(node, int) and node >= 0 else -1, d.get('category') or '', d['id'], techy),
                     _catalog_extra_text(d['id'], title or '', path or '') if not is_col else '')
            # homepage mix candidates: scored later (appealing products only)
            if path and img_s and not is_col and not item_adult and not is_adult_shop:
                featured_candidates.append({
                    'title': title,
                    'path': path,
                    'img': (imgp + img_s) if img_s else '',
                    'price': pr or '',
                    'currency': cu or '',
                    'stock': st or '',
                    'shopId': d['id'],
                    'node': _taxo_name(node),
                    'flags': flags,
                    'shopCategory': d.get('category') or '',
                    'shopName': d.get('name') or '',
                    'shopSells': d.get('sells') or '',
                    'adult': False,
                    'adultShop': False,
                })

        count = len(main.records) - start
        es_count = len(es.records) - es_start
        main_catn = catn - es_catn
        # slim preview stays on the shop doc for snippets
        preview_idx = [i for i in range(len(cat)) if (catp[i] if i < len(catp) else '') and i >= catn][:PREVIEW_N]
        main.shops.append(_shop_entry(d, imgp, start, count, main_catn, is_adult_shop))
        if es_count:
            es.shops.append(_shop_entry(d, imgp, es_start, es_count, es_catn, is_adult_shop))
            esim_stats['shops'][d.get('name') or d['id']] = es_count - es_catn
            d['esimCount'] = es_count - es_catn
        else:
            d.pop('esimCount', None)

        # strip bulky arrays; keep a short preview in `cat`/`catp` for suggest chips
        d['catCount'] = count + es_count
        d['cat'] = [cat[i] for i in preview_idx]
        d['catp'] = [catp[i] for i in preview_idx]
        if cati:
            d['cati'] = [cati[i] if i < len(cati) else '' for i in preview_idx]
        else:
            d.pop('cati', None)
        if price:
            d['catPrice'] = [price[i] if i < len(price) else '' for i in preview_idx]
        else:
            d.pop('catPrice', None)
        if cur:
            d['catCur'] = [cur[i] if i < len(cur) else '' for i in preview_idx]
        else:
            d.pop('catCur', None)
        if stock:
            d['catStock'] = [stock[i] if i < len(stock) else '' for i in preview_idx]
        else:
            d.pop('catStock', None)
        d.pop('catc', None)
        d.pop('cata', None)

    ms = main.write(prefixes, built_at)
    try:
        _pc = collections.Counter(main.pcat)
        (B / 'app' / 'data' / 'product-categories.json').write_text(json.dumps({'builtAt': built_at, 'cats': dict(sorted(_pc.items()))}, ensure_ascii=False, separators=(',', ':')))
    except Exception:
        pass
    ess = es.write(prefixes, built_at, {'esimShops': esim_shop_ids, 'esimProductCount': esim_stats['products']})
    try:
        cov = esim_coverage.build_and_write(built_at)
        ess['esimCoverage'] = cov.get('stats') or {}
    except Exception as e:
        print('esim-coverage failed:', e, flush=True)
        ess['esimCoverage'] = {'error': str(e)}
    featured = featured_mix.build_featured_pool(featured_candidates, built_at)
    featured_mix.write_pool(featured, built_at, FEAT, eu_items=featured_mix.build_eu_reserve(featured_candidates, featured))
    browse = ms['browse']

    def sz(path: Path) -> int:
        if path.is_file():
            return path.stat().st_size
        return sum(f.stat().st_size for f in path.rglob('*') if f.is_file())

    stats = {
        'products': ms['products'],
        'shops': ms['shops'],
        'invTerms': ms['invTerms'],
        'invShards': ms['invShards'],
        'shardCount': ms['shardCount'],
        'featured': len(featured),
        'browse': len(browse['ids']),
        'browseQuality': browse['qualityCount'],
        'browseJunk': browse['junkExcluded'],
        'bytesPublic': sz(PUB),
        'bytesFeatured': sz(FEAT),
        'bytesBrowse': sz(PUB / 'browse.json'),
        'adultShops': len(adult_stats['shops']),
        'adultProducts': adult_stats['products'],
        'adultExtraTitle': adult_stats['extraTitle'],
        'esimProducts': esim_stats['products'],
        'esimRows': ess['products'],
        'esimStoreShops': ess['shops'],
        'esimShopsListed': len(esim_shop_ids),
        'bytesEsim': sz(ES_PUB),
    }
    try:
        (B / 'logs' / 'adult_feed_filter.json').write_text(json.dumps({'builtAt': built_at, **adult_stats}, ensure_ascii=False, indent=1))
    except Exception:
        pass
    try:
        (B / 'logs' / 'esim_split.json').write_text(json.dumps({'builtAt': built_at, 'esimShopsListed': len(esim_shop_ids), **esim_stats}, ensure_ascii=False, indent=1))
    except Exception:
        pass
    print('product-search', json.dumps(stats), flush=True)
    return stats


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--from-pub', action='store_true', help='Rebuild browse.json from existing /ps shards only')
    args = ap.parse_args()
    if args.from_pub:
        raise SystemExit(export_browse_from_pub())
    raise SystemExit('called from build_index.py (or pass --from-pub)')
