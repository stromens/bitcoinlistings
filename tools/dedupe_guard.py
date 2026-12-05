#!/usr/bin/env python3
"""Duplicate-shop guard (zero AI, no network unless final_host() is called).

the maintainer's standing rule (2 Dec 2026): duplicate shop listings are merged without asking.
A "duplicate" is the same storefront listed twice: the same normalized host, an alias host
recorded in data/dedupe_merges.json (e.g. gifts.angel.com for shop.angel.com, lnvpn.net for
nadanada.me), or the same Shopify store behind two domains with the same language and currency.
Genuinely different regional stores (separate catalogs and currencies, e.g. Lexir .be/.de/.com,
lumorax .de/.ch, protestkit .pl/.eu) are NOT duplicates; they are listed under regionalKept.

Used by:
  tools/build_index.py   drops duplicate ids from the index (also catches a duplicate that comes back from the DB feed)
  tools/shop_slugs.py    drops the duplicate's slug and 301s its old /shop/<slug> and /shop/<id> to the primary
  growth/add_shops.py    refuses to add a shop that is already listed (host, alias host, registrable domain, redirect target)
  tools/submissions.py   prints which listed shop a submission duplicates

CLI:
  python3 tools/dedupe_guard.py check <url>     is this URL already listed? (exit 1 if yes)
  python3 tools/dedupe_guard.py audit           list every duplicate group in the live index
"""
from __future__ import annotations
import _paths  # noqa: E402
import json, os, re, sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(_paths.ROOT_S)
DATA = ROOT / 'data'
MERGES = DATA / 'dedupe_merges.json'

# Hosts that carry many unrelated shops: never merge two listings just because the host matches.
SHARED_HOSTS = {
    'etsy.com', 'amazon.com', 'ebay.com', 'facebook.com', 'instagram.com', 'linktr.ee', 't.me', 'github.com',
    'x.com', 'twitter.com', 'substack.com', 'patreon.com', 'gumroad.com', 'ko-fi.com', 'shopify.com',
    'tinyurl.com', 'bit.ly', 'linktree.com', 'wa.me', 'bsky.app', 'youtube.com', 'tiktok.com',
}
MULTI_SUFFIX = (
    'co.uk', 'org.uk', 'me.uk', 'ac.uk', 'com.au', 'net.au', 'org.au', 'co.nz', 'co.za', 'co.jp', 'co.in', 'co.kr',
    'com.br', 'com.mx', 'com.ar', 'com.tr', 'com.tw', 'com.sg', 'com.hk', 'com.cn', 'co.id', 'co.il', 'co.th',
    'com.py', 'com.co', 'com.pe', 'com.ph', 'com.ng', 'co.ke',
)
PLATFORM_SUFFIX = ('myshopify.com', 'github.io', 'netlify.app', 'webflow.io', 'wixsite.com', 'wordpress.com',
                   'blogspot.com', 'herokuapp.com', 'vercel.app', 'azurewebsites.net', 'pages.dev')


def host(url: str) -> str:
    raw = (url or '').strip()
    if not raw:
        return ''
    if not re.match(r'^[a-z][a-z0-9+.-]*://', raw, re.I):
        raw = 'https://' + raw
    try:
        h = (urlparse(raw).hostname or '').lower().rstrip('.')
    except Exception:
        return ''
    return h[4:] if h.startswith('www.') else h


def path_of(url: str) -> str:
    raw = (url or '').strip()
    if not re.match(r'^[a-z][a-z0-9+.-]*://', raw, re.I):
        raw = 'https://' + raw
    try:
        return (urlparse(raw).path or '').rstrip('/')
    except Exception:
        return ''


def registrable(url_or_host: str) -> str:
    """angel.com for shop.angel.com; full host for platform subdomains (foo.myshopify.com)."""
    h = host(url_or_host) if ('/' in url_or_host or ':' in url_or_host) else (url_or_host or '').lower()
    if h.startswith('www.'):
        h = h[4:]
    for suf in PLATFORM_SUFFIX:
        if h == suf or h.endswith('.' + suf):
            return h
    for suf in MULTI_SUFFIX:
        if h.endswith('.' + suf):
            return h[: -(len(suf) + 1)].rsplit('.', 1)[-1] + '.' + suf
    p = h.split('.')
    return '.'.join(p[-2:]) if len(p) >= 2 else h


def load_merges() -> dict:
    try:
        d = json.loads(MERGES.read_text())
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {'merges': [], 'aliasHosts': {}, 'regionalKept': []}


def explicit_blocked() -> dict[str, str]:
    """dup id -> primary id, from data/dedupe_merges.json."""
    return {m['dup']: m['primary'] for m in load_merges().get('merges', []) if m.get('dup') and m.get('primary')}


def alias_primary(url: str) -> str | None:
    """Primary shop id if this URL's host is a recorded alias host of a merged shop."""
    return (load_merges().get('aliasHosts') or {}).get(host(url))


def _products(sid: str) -> int:
    try:
        return len(json.loads((ROOT / 'crawl' / 'products' / f'{sid}.json').read_text()).get('items') or [])
    except Exception:
        return 0


def auto_blocked(rows: list[dict], already: dict[str, str] | None = None) -> dict[str, str]:
    """Exact normalized-host duplicates among live rows (not shared platforms). Winner: an existing
    explicit primary, else the one with more products, else the older, else the lower id."""
    already = already or {}
    primaries = set(explicit_blocked().values())
    groups: dict[str, list[dict]] = {}
    for r in rows:
        if not r.get('id') or r['id'] in already:
            continue
        h = host(r.get('website') or '')
        if not h or h in SHARED_HOSTS or registrable(h) in SHARED_HOSTS:
            continue
        groups.setdefault(h, []).append(r)
    out: dict[str, str] = {}
    for h, g in groups.items():
        if len(g) < 2:
            continue
        # two different non-root paths on the same host are different listings (marketplace-style); skip
        paths = {path_of(r.get('website') or '') for r in g}
        non_root = {p for p in paths if p}
        if len(non_root) >= 2:
            continue
        g = sorted(g, key=lambda r: (r['id'] not in primaries, -_products(r['id']), r.get('createdAt') or '9999', r['id']))
        for r in g[1:]:
            out[r['id']] = g[0]['id']
    return out


def blocked(rows: list[dict]) -> dict[str, str]:
    """dup id -> primary id for everything that must not be listed: recorded merges, listings whose
    host is a recorded alias host of another shop, and exact-host duplicates."""
    m = load_merges()
    out = dict(explicit_blocked())
    alias = m.get('aliasHosts') or {}
    for r in rows:
        sid = r.get('id')
        if not sid or sid in out:
            continue
        p = alias.get(host(r.get('website') or ''))
        if p and p != sid:
            out[sid] = p
    live = [r for r in rows if r.get('id') not in out]
    out.update(auto_blocked(live))
    return out


def live_rows() -> list[dict]:
    """Rows as build_index sees them (snapshot + extra), minus the two exclusion files."""
    excl: set[str] = set()
    for name in ('excluded_ids.json', 'excluded_unconfirmed_ids.json'):
        try:
            d = json.loads((DATA / name).read_text())
            excl |= set(d['ids'] if isinstance(d, dict) else d)
        except Exception:
            pass
    rows: dict[str, dict] = {}
    for fn in ('listings_snapshot.json', 'extra_confirmed_listings.json'):
        try:
            for b in json.loads((DATA / fn).read_text()).get('businesses') or []:
                if b.get('id') and b['id'] not in excl and (b.get('status') or 'approved') == 'approved':
                    rows.setdefault(b['id'], b)
        except Exception:
            pass
    return list(rows.values())


def final_host(url: str, timeout: int = 8) -> str:
    """Host the URL redirects to (GET, follows redirects). '' on any error. A 403 challenge page is not a redirect."""
    try:
        from urllib.request import Request, urlopen
        raw = url if re.match(r'^[a-z]+://', url, re.I) else 'https://' + url
        with urlopen(Request(raw, headers={'User-Agent': 'Mozilla/5.0'}), timeout=timeout) as r:
            return host(r.geturl())
    except Exception as e:  # HTTPError keeps the final URL
        try:
            return host(e.geturl())  # type: ignore[attr-defined]
        except Exception:
            return ''


def listed_match(url: str, rows: list[dict] | None = None, follow_redirects: bool = False) -> dict | None:
    """First live shop that `url` duplicates (same host, alias host, same registrable domain, or redirect target)."""
    rows = rows if rows is not None else live_rows()
    h = host(url)
    if not h:
        return None
    ap = alias_primary(url)
    by_id = {r['id']: r for r in rows}
    if ap and ap in by_id:
        return {'id': ap, 'name': by_id[ap].get('name'), 'website': by_id[ap].get('website'), 'why': f'alias host {h}'}
    hosts = {r['id']: host(r.get('website') or '') for r in rows}
    for sid, rh in hosts.items():
        if rh and rh == h:
            return {'id': sid, 'name': by_id[sid].get('name'), 'website': by_id[sid].get('website'), 'why': 'same host'}
    reg = registrable(h)
    if reg not in SHARED_HOSTS and h not in SHARED_HOSTS:
        for sid, rh in hosts.items():
            if rh and registrable(rh) == reg:
                return {'id': sid, 'name': by_id[sid].get('name'), 'website': by_id[sid].get('website'),
                        'why': f'same registrable domain {reg} (regional store? set allowRegional if the catalog and currency differ)'}
    if follow_redirects:
        fh = final_host(url)
        if fh and fh != h:
            for sid, rh in hosts.items():
                if rh and (rh == fh or registrable(rh) == registrable(fh)) and registrable(fh) not in SHARED_HOSTS:
                    return {'id': sid, 'name': by_id[sid].get('name'), 'website': by_id[sid].get('website'), 'why': f'{h} redirects to {fh}'}
    return None


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == 'check':
        m = listed_match(argv[1], follow_redirects=True)
        if m:
            print('DUPLICATE of', json.dumps(m, ensure_ascii=False))
            return 1
        print('not listed')
        return 0
    if argv and argv[0] == 'audit':
        rows = live_rows()
        b = blocked(rows)
        print(f'live rows {len(rows)}; would block {len(b)} (should be 0 once merges are applied): {b}')
        groups: dict[str, list[dict]] = {}
        for r in rows:
            groups.setdefault(registrable(r.get('website') or ''), []).append(r)
        kept = {k for m in load_merges().get('regionalKept', []) for k in m.get('ids', [])}
        for k, g in sorted(groups.items()):
            if len(g) > 1 and not all(r['id'] in kept for r in g):
                print('UNRESOLVED registrable-domain group', k, [(r['name'], r['website']) for r in g])
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
