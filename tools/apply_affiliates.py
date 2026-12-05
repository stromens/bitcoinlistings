#!/usr/bin/env python3
"""Report how many outbound URLs an affiliate_links.json entry would rewrite.

Usage:
  tools/apply_affiliates.py --check

Does not write catalogs, the search index, or any product URL. Zero AI tokens.
"""
from __future__ import annotations

import _paths  # noqa: E402
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from affiliates import (
    APP_CONFIG,
    CONFIG,
    apply_affiliate,
    expand_product_url,
    host_of,
    load_config,
    lookup_shop,
    sync_app_copy,
)

B = Path(_paths.ROOT_S)
INDEX = B / 'app' / 'data' / 'search-index.json'
PS_META = B / 'app' / 'public' / 'ps' / 'meta.json'
PS_DIR = B / 'app' / 'public' / 'ps' / 'p'
GIFT_OFFERS = B / 'app' / 'data' / 'giftcards' / 'offers'


def _load_index():
    if not INDEX.is_file():
        return [], []
    data = json.loads(INDEX.read_text())
    return data.get('docs') or [], data.get('prefixes') or []


def _load_ps_meta():
    if not PS_META.is_file():
        return {}, []
    meta = json.loads(PS_META.read_text())
    shops = {s['id']: s for s in (meta.get('shops') or []) if s.get('id')}
    return shops, meta.get('prefixes') or []


def _iter_shop_paths(shop_meta: dict, shard_size: int = 2500):
    """Yield stored catalog paths for one shop from the public shards."""
    start = int(shop_meta.get('start') or 0)
    count = int(shop_meta.get('count') or 0)
    if count <= 0:
        return
    first = start // shard_size
    last = (start + count - 1) // shard_size
    remaining = count
    offset = start
    for si in range(first, last + 1):
        fp = PS_DIR / f'{si}.json'
        if not fp.is_file():
            return
        chunk = json.loads(fp.read_text())
        local = offset - si * shard_size
        take = min(remaining, len(chunk) - local)
        for rec in chunk[local:local + take]:
            # rec: title, path, img, price, currency, stock, si, node, flags
            path = rec[1] if len(rec) > 1 else ''
            flags = int(rec[8] if len(rec) > 8 else 0)
            # skip collection-only rows (flag 2), but still count real products
            if path and not (flags & 2):
                yield path
        remaining -= take
        offset += take
        if remaining <= 0:
            return


def _gift_urls(shop_ids: set[str], hosts: set[str]) -> list[tuple[str, str, str]]:
    """Return (shop_id, kind, url) gift-card links for matching shops."""
    out = []
    if not GIFT_OFFERS.is_dir():
        return out
    want_hosts = set(hosts)
    for fp in sorted(GIFT_OFFERS.glob('*.json')):
        try:
            rows = json.loads(fp.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(rows, list):
            continue
        for row in rows:
            for o in (row.get('offers') or []):
                sid = o.get('shopId') or ''
                if sid not in shop_ids:
                    host_ok = host_of(o.get('productUrl') or '') in want_hosts or host_of(o.get('shopUrl') or '') in want_hosts
                    if not host_ok:
                        continue
                if o.get('shopUrl'):
                    out.append((sid, 'shop', o['shopUrl']))
                if o.get('productUrl'):
                    out.append((sid, 'product', o['productUrl']))
    return out


def check(config_path: Path | None = None) -> int:
    cfg = load_config(config_path)
    print(f'config: {config_path or CONFIG}')
    print(f'configured keys: {len(cfg)}')
    if not cfg:
        print('no affiliate links configured; nothing to rewrite')
        return 0

    docs, prefixes = _load_index()
    docs_by_id = {d['id']: d for d in docs if d.get('id')}
    ps_shops, ps_prefixes = _load_ps_meta()
    prefixes = prefixes or ps_prefixes
    shard_size = 2500
    if PS_META.is_file():
        try:
            shard_size = int(json.loads(PS_META.read_text()).get('shardSize') or 2500)
        except Exception:
            shard_size = 2500

    # Map each config key to the shops it covers.
    covered: dict[str, list[dict]] = {k: [] for k in cfg}
    assigned = set()
    for key in cfg:
        if key in docs_by_id:
            covered[key].append(docs_by_id[key])
            assigned.add(docs_by_id[key]['id'])

    # Host keys: every shop whose website or base host matches.
    for d in docs:
        sid = d.get('id') or ''
        if sid in assigned:
            continue
        hit = lookup_shop(cfg, sid, d.get('website') or '', d.get('base') or '')
        if hit:
            covered[hit[0]].append(d)
            assigned.add(sid)

    # Host keys with no matching listed shop still get a row (0 URLs, or gift cards).
    total_shops = 0
    total_rewritten = 0
    for key, entry in cfg.items():
        shops = covered.get(key) or []
        urls: list[tuple[str, str, str]] = []  # shop_id, kind, raw
        hosts = set()
        shop_ids = set()
        for d in shops:
            shop_ids.add(d['id'])
            if d.get('website'):
                urls.append((d['id'], 'shop', d['website']))
                h = host_of(d['website'])
                if h:
                    hosts.add(h)
            if d.get('base'):
                h = host_of(d['base'])
                if h:
                    hosts.add(h)
            meta = ps_shops.get(d['id'])
            base = (meta or {}).get('base') or d.get('base') or ''
            if meta:
                for path in _iter_shop_paths(meta, shard_size):
                    abs_url = expand_product_url(path, base, prefixes)
                    if abs_url:
                        urls.append((d['id'], 'product', abs_url))
        # gift-card offers for these shops / hosts
        if entry['mode'] != 'shop_only' or shops:
            # always include gift cards for matching shops; shop_only only counts shopUrl
            gift = _gift_urls(shop_ids, hosts if not shop_ids and host_of(key) else hosts | ({host_of(key)} if host_of(key) else set()))
            seen_g = set()
            for sid, kind, u in gift:
                if entry['mode'] == 'shop_only' and kind != 'shop':
                    continue
                sig = (sid, kind, u)
                if sig in seen_g:
                    continue
                seen_g.add(sig)
                urls.append((sid, kind, u))

        rewritten = []
        for sid, kind, raw in urls:
            out = apply_affiliate(raw, shop_id=sid, kind=kind, config=cfg, website=raw)
            if out != raw:
                rewritten.append((sid, kind, raw, out))

        total_shops += 1 if shops else (1 if rewritten else 1)
        total_rewritten += len(rewritten)
        names = ', '.join((d.get('name') or d['id']).strip() for d in shops) or '(no listed shop)'
        print(f'- {key}  mode={entry["mode"]}  shops={len(shops) or names}  rewritten={len(rewritten)} of {len(urls)}')
        if shops:
            print(f'    shop: {names}')
        if rewritten:
            _sid, kind, raw, out = rewritten[0]
            print(f'    sample ({kind}): {raw}')
            print(f'            -> {out}')
        elif urls:
            print('    sample: (none rewritten — check mode / URL)')
        else:
            print('    no shop or product URLs found for this key')

    print(f'total: {len(cfg)} configured key(s), {total_rewritten} rewritten URL(s)')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true', help='Print rewrite counts and one sample per configured shop')
    ap.add_argument('--sync', action='store_true', help='Copy data/affiliate_links.json to app/data/')
    ap.add_argument('--config', help='Alternate config path (testing only)')
    args = ap.parse_args()
    if args.sync or args.check:
        if not args.config:
            sync_app_copy()
    if args.check:
        path = Path(args.config) if args.config else None
        return check(path)
    if args.sync:
        print('synced', APP_CONFIG)
        return 0
    ap.print_help()
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
