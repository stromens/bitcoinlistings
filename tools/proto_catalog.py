#!/usr/bin/env python3
"""Read-only catalog helper for the admin-only prototypes (comparison pages, price-drop alerts, extension).
Reads the product store written by tools/write_product_search.py (app/public/ps). Zero AI tokens."""
from __future__ import annotations
import datetime, json, re, urllib.request
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / 'app'
PS = APP / 'public' / 'ps'
UA = 'bitcoinlistings-prototypes/1.0'


def now_iso() -> str:
    return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def host_of(url: str) -> str:
    try:
        h = (urlparse(url if '://' in url else 'https://' + url).hostname or '').lower()
    except Exception:
        return ''
    return h[4:] if h.startswith('www.') else h


def _load(p: Path, default):
    try:
        return json.load(open(p))
    except Exception:
        return default


def _ids(obj) -> set:
    if isinstance(obj, list):
        return {str(x) for x in obj if isinstance(x, (str, int))}
    if isinstance(obj, dict):
        if isinstance(obj.get('ids'), list):
            return {str(x) for x in obj['ids']}
        return {str(k) for k in obj if isinstance(obj[k], (bool, int)) and obj[k]}
    return set()


def fetch_rates() -> dict:
    """BTC per 1 unit of fiat, from mempool.space, then CoinGecko, then open.er-api cross rates."""
    rates: dict[str, float] = {}
    src = []
    try:
        req = urllib.request.Request('https://mempool.space/api/v1/prices', headers={'User-Agent': UA})
        d = json.load(urllib.request.urlopen(req, timeout=15))
        for k, v in d.items():
            if k == 'time' or not isinstance(v, (int, float)) or v <= 0:
                continue
            rates[k.upper()] = 1.0 / float(v)
        if rates:
            src.append('mempool.space')
    except Exception:
        pass
    if 'USD' not in rates:
        try:
            req = urllib.request.Request('https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd', headers={'User-Agent': UA})
            usd = json.load(urllib.request.urlopen(req, timeout=15))['bitcoin']['usd']
            rates['USD'] = 1.0 / float(usd)
            src.append('coingecko')
        except Exception:
            pass
    try:
        req = urllib.request.Request('https://open.er-api.com/v6/latest/USD', headers={'User-Agent': UA})
        fx = json.load(urllib.request.urlopen(req, timeout=15)).get('rates') or {}
        if 'USD' in rates:
            added = False
            for k, v in fx.items():
                if k.upper() not in rates and isinstance(v, (int, float)) and v > 0:
                    rates[k.upper()] = rates['USD'] * float(v)
                    added = True
            if added:
                src.append('er-api')
    except Exception:
        pass
    usd = 1.0 / rates['USD'] if rates.get('USD') else 0
    return {'rates': rates, 'usd': round(usd, 2), 'source': '+'.join(src) or 'none'}


def sats_of(amount, cur: str, rates: dict) -> float | None:
    if amount is None or not cur:
        return None
    r = rates.get(cur.upper())
    if not r:
        return None
    return float(amount) * float(r) * 1e8


class Catalog:
    def __init__(self):
        self.meta = _load(PS / 'meta.json', {})
        self.prefixes = self.meta.get('prefixes') or []
        self.shops = self.meta.get('shops') or []
        self.shop_idx = {s['id']: i for i, s in enumerate(self.shops)}
        size = int(self.meta.get('shardSize') or 2500)
        self.size = size
        self.recs: list = []
        for n in range(int(self.meta.get('shardCount') or 0)):
            self.recs.extend(_load(PS / 'p' / f'{n}.json', []))
        money = _load(PS / 'money.json', {})
        self.m_curs = money.get('currencies') or []
        self.m_price = money.get('price') or []
        self.m_cur = money.get('cur') or []
        self.nodes = _load(PS / 'nodes.json', {})
        idx = _load(APP / 'data' / 'search-index.json', {})
        self.docs = {d['id']: d for d in (idx.get('docs') or [])}
        self.slugs = _load(APP / 'data' / 'shop-slugs.json', {})
        self.vet = _load(APP / 'data' / 'vet-status.json', {})
        excl = _ids(_load(ROOT / 'data' / 'excluded_ids.json', [])) | _ids(_load(ROOT / 'data' / 'excluded_unconfirmed_ids.json', {}))
        excl |= _ids(_load(ROOT / 'data' / 'adult_shop_ids.json', []))
        self.excluded = excl
        self.adult_node = set(self.nodes.get('0') or [])
        self._keys = None
        self._shop_title = None

    # ---- shops
    def shop(self, sid: str) -> dict:
        i = self.shop_idx.get(sid)
        return self.shops[i] if i is not None else {}

    def shop_ok(self, sid: str) -> bool:
        if sid in self.excluded:
            return False
        s = self.shop(sid)
        d = self.docs.get(sid) or {}
        if s.get('adult') or d.get('adult'):
            return False
        if (s.get('category') or d.get('category') or '').strip().lower() == 'adult':
            return False
        return True

    def shop_slug(self, sid: str) -> str:
        return self.slugs.get(sid) or sid

    def vet_status(self, sid: str) -> str:
        v = self.vet.get(sid)
        return (v.get('status') if isinstance(v, dict) else v) or ''

    def domains(self, sid: str) -> set:
        out = set()
        for u in (self.shop(sid).get('base'), (self.docs.get(sid) or {}).get('website')):
            h = host_of(u or '')
            if h:
                out.add(h)
        return out

    # ---- products
    def rec(self, gid: int):
        return (list(self.recs[gid]) + ['', '', '', '', '', '', 0, -1, 0])[:9]

    def shop_id_of(self, gid: int) -> str:
        return self.shops[self.rec(gid)[6]]['id']

    def amount(self, gid: int):
        if gid < len(self.m_price):
            v = self.m_price[gid]
            if isinstance(v, (int, float)) and v > 0:
                return v
        try:
            return float(str(self.rec(gid)[3]).replace(',', ''))
        except Exception:
            return None

    def currency(self, gid: int) -> str:
        if gid < len(self.m_cur):
            ci = self.m_cur[gid]
            if isinstance(ci, int) and 0 <= ci < len(self.m_curs):
                return self.m_curs[ci]
        return self.rec(gid)[4] or ''

    def product_url(self, gid: int) -> str:
        r = self.rec(gid)
        p = r[1] or ''
        m = re.match(r'^(\d)(.*)$', p)
        if m and int(m.group(1)) < len(self.prefixes):
            p = self.prefixes[int(m.group(1))] + m.group(2)
        if re.match(r'^https?://', p):
            return p
        base = (self.shops[r[6]].get('base') or '').rstrip('/')
        return base + (p if p.startswith('/') else '/' + p) if p else ''

    def image_url(self, gid: int) -> str:
        r = self.rec(gid)
        img = r[2] or ''
        if not img:
            return ''
        if re.match(r'^https?://', img):
            return img
        pre = self.shops[r[6]].get('imgp') or ''
        return pre + img

    def node_gids(self, node: int) -> list[int]:
        return list(self.nodes.get(str(node)) or [])

    def brand_rows(self, brand: str) -> list[dict]:
        return _load(PS / 'b' / f'{brand}.json', [])

    def _build_keys(self):
        keys, st = {}, {}
        for gid, rec in enumerate(self.recs):
            r = (list(rec) + [''] * 9)[:9]
            sid = self.shops[r[6]]['id']
            keys.setdefault((sid, r[1] or '', r[0] or ''), gid)
            st.setdefault((sid, r[0] or ''), []).append(gid)
        self._keys, self._shop_title = keys, st

    def gid_for(self, sid: str, path: str, title: str) -> int | None:
        if self._keys is None:
            self._build_keys()
        if path:
            g = self._keys.get((sid, path, title)) if title else None
            if g is None:
                hits = [g for (s, p, t), g in self._keys.items() if s == sid and p == path]
                if len(hits) == 1:
                    return hits[0]
                if title:
                    hits = [g for g in hits if (self.recs[g][0] or '') == title]
                if len(hits) == 1:
                    return hits[0]
                return None
            return g
        hits = self._shop_title.get((sid, title or ''), [])
        return hits[0] if len(hits) == 1 else None

    def item(self, gid: int) -> dict:
        r = self.rec(gid)
        sid = self.shops[r[6]]['id']
        return {'shop': sid, 'shopSlug': self.shop_slug(sid), 'title': r[0] or '', 'path': r[1] or '',
                'img': self.image_url(gid), 'price': r[3] or '', 'cur': self.currency(gid), 'stock': r[5] or ''}


if __name__ == '__main__':
    c = Catalog()
    ri = fetch_rates()
    print('records', len(c.recs), 'shops', len(c.shops), 'USD', ri['usd'], 'rates', len(ri['rates']), ri['source'])
