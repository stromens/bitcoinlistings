"""One shared source-text layer for facet extraction (browse facets, search facets, recall check). Zero AI.

Every product is described by the same sources:
  title          the search shard title (cut to 90 characters by tools/build_index.py)
  catalog_title  the shop catalog title (cut to 110 characters by the crawler; longer than the shard title)
  path           the product path (the shard stores it prefix-compressed: a leading digit indexes PREFIXES)
  brand_type     catalog field 3 (vendor + product type)
  tags           catalog field 5 (product type | tags)
  options        catalog field 9 (stated variant option values; option names are not stored)

The shard title -> catalog lookup misses when the catalog title is longer than 90 characters, so a miss falls
back to the decoded product path (accepted when the path is unique in the shop or the catalog title starts with
the shard title).
"""
from __future__ import annotations
import glob, json, os, re

PREFIXES = ['/products/', '/collections/', '/product/', '/product-category/', '/shop/', '/collections/all/products/',
            '/en/products/', '/produkt/', '/producto/', '/produit/']


def decode_path(p: str) -> str:
    p = p or ''
    if p[:1].isdigit() and int(p[0]) < len(PREFIXES):
        return PREFIXES[int(p[0])] + p[1:]
    return p


def norm_path(p: str) -> str:
    return decode_path(p).split('?')[0].split('#')[0].rstrip('/')


def path_text(p: str) -> str:
    """Decoded path as words. Hyphens between digits become '.' so a slug '3-5' stays the decimal 3.5 inch size."""
    p = norm_path(p)
    p = re.sub(r'\.(html?|php|aspx?)$', '', p)
    p = re.sub(r'(?<=\d)-(?=\d)', '.', p)
    return p.replace('/', ' ').replace('_', ' ').replace('-', ' ')


class Catalog:
    def __init__(self):
        self.by_title = {}   # sid -> {title: entry}
        self.by_path = {}    # sid -> {norm_path: [entries]}

    def add(self, sid, p):
        e = (p[0] or '', p[1] if len(p) > 1 else '', p[3] if len(p) > 3 else '', p[5] if len(p) > 5 else '',
             [str(x) for x in p[9]] if len(p) > 9 and isinstance(p[9], (list, tuple)) else [])
        self.by_title.setdefault(sid, {}).setdefault(e[0], e)
        if e[1]:
            self.by_path.setdefault(sid, {}).setdefault(norm_path(e[1]), []).append(e)

    def lookup(self, sid, shard_title, shard_path=''):
        """-> (entry or None, how) ; how in 'title', 'path', 'path-prefix', 'miss'."""
        bt = self.by_title.get(sid) or {}
        e = bt.get(shard_title)
        if e is not None:
            return e, 'title'
        if shard_path:
            c = (self.by_path.get(sid) or {}).get(norm_path(shard_path)) or []
            if c:
                if len({x[0] for x in c}) == 1:
                    return c[0], 'path'
                st = (shard_title or '').rstrip()
                ok = [x for x in c if st and (x[0] or '')[:len(st)].rstrip() == st]
                if len({x[0] for x in ok}) == 1:
                    return ok[0], 'path-prefix'
        return None, 'miss'


def load_catalog(crawl_dir):
    cat = Catalog()
    for f in glob.glob(os.path.join(crawl_dir, '*.json')):
        sid = os.path.basename(f)[:-5]
        try:
            d = json.load(open(f))
        except Exception:
            continue
        if not isinstance(d, dict):
            continue
        for p in d.get('items') or []:
            if isinstance(p, list) and len(p) > 2 and p[2] == 'p':
                cat.add(sid, p)
    return cat


def sources(shard_title, shard_path='', entry=None):
    """All stated text for one product as a dict of named sources."""
    e = entry or ('', '', '', '', [])
    return {
        'title': shard_title or '',
        'catalog_title': e[0] or '',
        'path': decode_path(shard_path or e[1] or ''),
        'brand_type': e[2] or '',
        'tags': e[3] or '',
        'options': list(e[4] or []),
    }


def best_title(src) -> str:
    """The longest stated title (catalog title unless the shard title is longer)."""
    a, b = src.get('title') or '', src.get('catalog_title') or ''
    return b if len(b) > len(a) else a


def full_text(src) -> str:
    """Every source joined with ' | ' (duplicates dropped)."""
    bits = []
    for s in [best_title(src), path_text(src.get('path') or ''), src.get('brand_type') or '',
              re.sub(r'[|,]', ' | ', src.get('tags') or ''), ' ; '.join(src.get('options') or [])]:
        s = (s or '').strip()
        if s and s not in bits:
            bits.append(s)
    return ' | '.join(bits)
