#!/usr/bin/env python3
"""Backfill gift-card offering stock from already-crawled shop signals.

Never guesses: a shop with no availability field is left unlabeled.
Does not fetch robots-disallowed hosts (backend.coinsbee.com).
"""
from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crawl_giftcards as cg
from fill_bitrefill_prices import apply_stock, load_cache

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data' / 'giftcards.json'


def counts(cards):
    per = {}
    for c in cards:
        shop = c.get('shopName') or c.get('shopId') or 'unknown'
        st = c.get('stock') or 'unknown'
        if st not in ('in', 'out', 'preorder'):
            st = 'unknown'
        per.setdefault(shop, Counter())[st] += 1
    return per


def main() -> int:
    if not OUT.exists():
        print(f'missing {OUT}', flush=True)
        return 1
    print(f'loading {OUT} ({OUT.stat().st_size} bytes)', flush=True)
    data = json.loads(OUT.read_text())
    cards = data.get('cards') or []
    before = counts(cards)
    cache = load_cache()
    notes = apply_stock(cards, cache=cache)
    after = counts(cards)
    brands = cg.dedupe_brands(cards)
    cat_c = Counter(c['category'] for c in cards)
    ctry_c = Counter((c.get('country') or c.get('countryCode') or 'Unknown') for c in cards)
    data['cards'] = cards
    data['brands'] = brands
    data['brandCount'] = len(brands)
    data['uniqueBrands'] = len({b['brandKey'] for b in brands})
    data['countsByCategory'] = dict(cat_c.most_common())
    data['countsByCountry'] = dict(ctry_c.most_common())
    data['cardCount'] = len(cards)
    data['generatedAt'] = cg.now_iso()
    data['generatedAtStockholm'] = cg.stockholm_now()
    data['giftcardStockFill'] = notes
    tmp = OUT.with_suffix('.json.tmp')
    with open(tmp, 'w') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, default=str)
        f.write('\n')
    tmp.replace(OUT)
    print(f'wrote {OUT} ({OUT.stat().st_size} bytes)', flush=True)
    cg.emit_shards(data)
    print('per-shop stock after fill:', flush=True)
    for shop in sorted(after, key=lambda s: -sum(after[s].values())):
        c = after[shop]
        print(
            f"  {shop}: in={c.get('in',0)} out={c.get('out',0)} "
            f"preorder={c.get('preorder',0)} unknown={c.get('unknown',0)} "
            f"total={sum(c.values())}",
            flush=True,
        )
    # NetOnNet SE check
    hits = [c for c in cards if 'netonnet' in (c.get('brand') or '').lower()
            and (c.get('countryCode') or '').upper() == 'SE']
    print('NetOnNet SE offerings:', json.dumps(hits, ensure_ascii=False, default=str)[:2000], flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
