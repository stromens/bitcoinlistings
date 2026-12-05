#!/usr/bin/env python3
"""Per-shop freshness check. Zero AI tokens, no network, never hides or edits a catalog.

Run by tools/pipeline.py after every light and full pass (after shop_slugs, before the
data hash), and by hand:

  shop_freshness.py --mode light|full --log-from <byte offset of /tmp/bls/product_refresh.jsonl>
  shop_freshness.py --bootstrap      # first run: take each shop's latest outcome from the log tail
  shop_freshness.py --report         # recompute from catalogs only; no history/outcome update

For every listed shop with products (crawl/products, plus hidden crawl/products-stale):
last successful product refresh (catalog fetchedAt), product count, share with a price,
share with stock info (in/out/preorder; '' = shop gives none, never guessed).

Flags:
  stale    no successful refresh for > 48 h
  drop     product count fell > 30 % against the shop's own median of the last 7 days
  errors   refresh failed / returned nothing / blocked (robots) 2+ passes in a row
  zero     this pass returned 0 products, previous attempt did not (catalog kept)
  empty    a product-selling listing (not a service/app/travel/media/charity category, not in
           data/no_catalog_expected.json) has no products at all (e.g. Peony Lane Wine before the
           Vinoshipper adapter). Flagged on every pass until it has a catalog.
  undated  catalog was not written by refresh_products.py (no fetchedAt; an older tool wrote it), so
           its prices and stock are not from a pipeline refresh (2026-11-30 reindex incident)
  noprice  under 50 % of the shop's products have a price (3+ products)
  noimage  under 50 % of the shop's products have a photo (3+ products)
  partial  we hold < 80 % of the shop's own product count (Woo X-WP-Total, recorded each pass), or
           a full-pass fetch stopped early (incl. the per-shop time budget) (request/time budget, page ceiling) or the count sits on a
           known pagination ceiling (1,200 legacy cap, 2,750 = 11 Shopify pages, 25,000 Shopify API max)
'drop' compares against the shop's own 7-day MAXIMUM (not the median), so a shrink stays flagged
for up to 7 days instead of becoming the new normal after a day.

Writes logs/shop_freshness.json (full), logs/shop_freshness_state.json (per-shop
history, small), logs/shop_freshness_history.jsonl (one summary line per run, last 300),
app/data/shop_freshness.json (what /admin/stats shows; baked into the build) and
logs/STALE_SHOPS (text summary while anything is flagged; removed when clean).
Never blocks a deploy.
"""
from __future__ import annotations
import _paths  # noqa: E402
import argparse, datetime as dt, json, os, statistics, sys
from pathlib import Path

ROOT = Path(_paths.ROOT_S)
LIVE = ROOT / 'crawl' / 'products'
STALE_DIR = ROOT / 'crawl' / 'products-stale'
LOGS = ROOT / 'logs'
RLOG = Path('/tmp/bls/product_refresh.jsonl')
OUT = LOGS / 'shop_freshness.json'
STATE = LOGS / 'shop_freshness_state.json'
HIST = LOGS / 'shop_freshness_history.jsonl'
ALERT = LOGS / 'STALE_SHOPS'
APP_OUT = ROOT / 'app' / 'data' / 'shop_freshness.json'
SLUGS = ROOT / 'app' / 'data' / 'shop-slugs.json'
STALE_H = float(os.environ.get('BLS_SHOP_STALE_HOURS', '48'))
FRESH_H = 24.0
DROP = 0.30
BASELINE_DAYS = 7
ERR_RUN = 2
KEEP_COUNTS = 180         # per shop (≈ 7 days of hourly passes + dailies)
SHARE_MIN = 0.5
SITE_TOTAL_MIN = 0.8      # 'partial' when we hold < 80 % of the shop's own count (Woo X-WP-Total)
CEILINGS = {1200, 2750, 25000}
NO_CATALOG_CATS = {'services', 'legal & services', 'travel', 'media', 'education', 'app', 'charity'}
NO_CATALOG_FILE = ROOT / 'data' / 'no_catalog_expected.json'
STOCK = {'in', 'out', 'preorder'}
ERR_STATUS = {'fail', 'empty', 'skipped-robots-delay'}
FLAGS = ('stale', 'drop', 'errors', 'zero', 'empty', 'undated', 'noprice', 'noimage', 'partial')
sys.path.insert(0, str(ROOT / 'tools'))


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso(t: dt.datetime) -> str:
    return t.astimezone().isoformat(timespec='seconds')


def parse(ts: str | None) -> dt.datetime | None:
    if not ts:
        return None
    try:
        t = dt.datetime.fromisoformat(ts.replace('Z', '+00:00'))
        return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def load(p: Path, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def save(p: Path, obj, indent=1) -> None:
    tmp = p.with_suffix(p.suffix + '.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=indent))
    tmp.replace(p)


def outcomes(args) -> dict[str, dict]:
    """Per-shop refresh outcome of this pass, from the crawler's append-only JSONL log."""
    if args.report or not RLOG.exists():
        return {}
    raw = RLOG.read_bytes()
    if args.bootstrap:
        lines = raw.decode(errors='replace').splitlines()[-900:]
    else:
        off = args.log_from
        if off is None or off > len(raw):
            return {}            # log rotated or no offset: outcome unknown this pass
        lines = raw[off:].decode(errors='replace').splitlines()
    res = {}
    for ln in lines:
        try:
            r = json.loads(ln)
        except Exception:
            continue
        if r.get('id'):
            res[r['id']] = {'status': r.get('status'), 'n': r.get('n') or 0, 'src': r.get('src') or '',
                            'error': (r.get('error') or '')[:160], 'truncated': bool(r.get('truncated')),
                            'jsonOnly': bool(r.get('jsonOnly')), 'siteTotal': int(r.get('siteTotal') or 0),
                            'budgetHit': bool(r.get('shopBudgetHit'))}
    return res


def catalog(p: Path) -> dict | None:
    try:
        d = json.loads(p.read_text())
    except Exception:
        return None
    items = d.get('items') or []
    if not items:
        return None
    n = len(items)
    priced = sum(1 for it in items if isinstance(it, list) and len(it) > 6 and it[6])
    stock = sum(1 for it in items if isinstance(it, list) and len(it) > 8 and it[8] in STOCK)
    imaged = sum(1 for it in items if isinstance(it, list) and len(it) > 4 and it[4])
    t = parse(d.get('fetchedAt')) or dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc)
    return {'n': n, 'priced': priced, 'stock': stock, 'imaged': imaged, 'at': t, 'dated': bool(d.get('fetchedAt')),
            'src': d.get('src') or '', 'base': d.get('base') or ''}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', default='manual')
    ap.add_argument('--log-from', type=int, default=None)
    ap.add_argument('--bootstrap', action='store_true')
    ap.add_argument('--report', action='store_true')
    args = ap.parse_args()

    from refresh_products import shop_list
    shops, _vet = shop_list()
    slugs = load(SLUGS, {})
    t_now = now()
    st = load(STATE, {})
    st.setdefault('shops', {})
    oc = outcomes(args)
    record = not args.report

    no_cat_ok = set(load(NO_CATALOG_FILE, {}).get('ids') or [])
    # gift-card shops are crawled by crawl_giftcards.py into data/giftcards.json, not crawl/products
    no_cat_ok |= {g.get('id') for g in (load(ROOT / 'data' / 'giftcards.json', {}).get('shops') or []) if isinstance(g, dict) and (g.get('cards') or 0) > 0}
    rows = []
    for s in shops:
        lid = s['id']
        hidden = False
        c = catalog(LIVE / f'{lid}.json')
        if c is None and (STALE_DIR / f'{lid}.json').exists():
            c = catalog(STALE_DIR / f'{lid}.json')
            hidden = c is not None
        if c is None:
            cat = (s.get('category') or '').strip().lower()
            h0 = st['shops'].get(lid) or {}
            had = max([x[1] for x in h0.get('counts') or []] or [0])
            if had == 0 and (lid in no_cat_ok or cat in NO_CATALOG_CATS):
                continue                 # services / no catalog expected: nothing to keep fresh
            h = st['shops'].setdefault(lid, {})
            o = oc.get(lid)
            if record and o:
                h['lastStatus'] = o['status']; h['lastAttemptAt'] = iso(t_now); h['lastAttemptMode'] = args.mode
                if o['status'] in ERR_STATUS:
                    h['lastError'] = o['error'] or o['status']
            why = h.get('lastError') or h.get('lastStatus') or 'not attempted yet'
            rows.append({
                'id': lid, 'name': s.get('name') or lid, 'site': (s.get('website') or '').strip(),
                'slug': slugs.get(lid) or '', 'src': '', 'products': 0, 'pricedShare': 0, 'stockShare': 0,
                'imageShare': 0, 'fetchedAt': '', 'ageH': 0, 'dated': False, 'hidden': False, 'bucket': 'empty',
                'lastStatus': h.get('lastStatus') or '', 'errRun': h.get('errRun') or 0,
                'flags': ['empty'], 'reasons': [(f'had {had:,} products, now none ({why})' if had else
                                                 f'no products found ({why}); category {s.get("category") or "none"}')],
            })
            continue
        h = st['shops'].setdefault(lid, {})
        o = oc.get(lid)
        age = (t_now - c['at']).total_seconds() / 3600
        prev_counts = [x for x in h.get('counts') or []
                       if (parse(x[0]) or t_now) > t_now - dt.timedelta(days=BASELINE_DAYS)]
        baseline = max(x[1] for x in prev_counts) if len(prev_counts) >= 2 else None
        prev_status = h.get('lastStatus')
        if record and o:
            bad = o['status'] in ERR_STATUS
            h['errRun'] = (h.get('errRun') or 0) + 1 if bad else 0
            h['lastStatus'] = o['status']
            h['lastAttemptAt'] = iso(t_now)
            h['lastAttemptMode'] = args.mode
            if bad:
                h['lastError'] = o['error'] or o['status']
            else:
                h.pop('lastError', None)
        flags = []
        if age > STALE_H:
            flags.append(('stale', f'no successful refresh for {age:.0f} h' + (' (products hidden until it refreshes)' if hidden else '')))
        if baseline and c['n'] < (1 - DROP) * baseline:
            flags.append(('drop', f"products {c['n']:,} vs recent {int(baseline):,} (-{(1 - c['n'] / baseline) * 100:.0f}%)"))
        if (h.get('errRun') or 0) >= ERR_RUN:
            flags.append(('errors', f"{h['errRun']} passes in a row: {h.get('lastError') or h.get('lastStatus')}"))
        if o and o['status'] == 'empty' and prev_status != 'empty':
            flags.append(('zero', f"returned 0 products this pass; last {c['n']:,} kept"))
        if not c['dated']:
            flags.append(('undated', 'catalog written by an older tool, not by a pipeline refresh; prices/stock not refreshed'))
        if c['n'] >= 3 and c['priced'] / c['n'] < SHARE_MIN:
            flags.append(('noprice', f"only {c['priced']:,} of {c['n']:,} products have a price"))
        if c['n'] >= 3 and c['imaged'] / c['n'] < SHARE_MIN:
            flags.append(('noimage', f"only {c['imaged']:,} of {c['n']:,} products have a photo"))
        if o and o.get('status') == 'ok' and o.get('truncated') and not o.get('jsonOnly'):
            h['partialAt'] = iso(t_now)
        elif o and o.get('status') == 'ok' and not o.get('jsonOnly'):
            h.pop('partialAt', None)
        if o and o.get('siteTotal'):
            h['siteTotal'] = o['siteTotal']; h['siteTotalAt'] = iso(t_now)
        if o and o.get('budgetHit'):
            h['partialAt'] = iso(t_now)
        st_tot = h.get('siteTotal') or 0
        if st_tot >= 10 and c['n'] < SITE_TOTAL_MIN * st_tot:
            flags.append(('partial', f"we hold {c['n']:,} of the shop's own {st_tot:,} products ({c['n'] / st_tot * 100:.0f}%)"))
        elif h.get('partialAt') or c['n'] in CEILINGS:
            flags.append(('partial', 'last full fetch stopped early (budget/page ceiling); catalog may be incomplete' if h.get('partialAt')
                          else f"count sits on a pagination ceiling ({c['n']:,}); catalog may be incomplete"))
        if record:
            cnts = (h.get('counts') or []) + [[iso(t_now), c['n']]]
            h['counts'] = cnts[-KEEP_COUNTS:]
        rows.append({
            'id': lid, 'name': s.get('name') or lid, 'site': (s.get('website') or c['base'] or '').strip(),
            'slug': slugs.get(lid) or '', 'src': c['src'], 'products': c['n'],
            'pricedShare': round(c['priced'] / c['n'], 3), 'stockShare': round(c['stock'] / c['n'], 3),
            'imageShare': round(c['imaged'] / c['n'], 3),
            'fetchedAt': iso(c['at']), 'ageH': round(age, 1), 'dated': c['dated'], 'hidden': hidden,
            'bucket': 'fresh' if age <= FRESH_H else 'aging' if age <= STALE_H else 'stale',
            'lastStatus': h.get('lastStatus') or '', 'errRun': h.get('errRun') or 0,
            'flags': [f[0] for f in flags], 'reasons': [f[1] for f in flags],
        })

    listed = {s['id'] for s in shops}
    st['shops'] = {k: v for k, v in st['shops'].items() if k in listed}
    rows.sort(key=lambda r: (-len(r['flags']), -r['ageH']))
    flagged = [r for r in rows if r['flags']]
    buckets = {b: sum(1 for r in rows if r['bucket'] == b) for b in ('fresh', 'aging', 'stale', 'empty')}
    byflag = {f: sum(1 for r in flagged if f in r['flags']) for f in FLAGS}
    prods = sum(r['products'] for r in rows)
    summary = {
        'generatedAt': iso(t_now), 'mode': 'report' if args.report else ('bootstrap' if args.bootstrap else args.mode),
        'outcomesSeen': len(oc), 'shopsListed': len(shops), 'shopsWithProducts': sum(1 for r in rows if r['products']), 'products': prods,
        'buckets': buckets, 'flagged': len(flagged), 'byFlag': byflag, 'shopsNoProducts': buckets['empty'],
        'pricedShare': round(sum(r['pricedShare'] * r['products'] for r in rows) / prods, 3) if prods else 0,
        'stockShare': round(sum(r['stockShare'] * r['products'] for r in rows) / prods, 3) if prods else 0,
        'thresholds': {'freshH': FRESH_H, 'staleH': STALE_H, 'dropShare': DROP, 'baselineDays': BASELINE_DAYS, 'errorRun': ERR_RUN},
    }
    save(OUT, {**summary, 'shops': rows})
    # App copy: summary + flagged shops only (keeps the bundle small). Timestamp keys are
    # 'generatedAt'/'fetchedAt' so pipeline.data_hash ignores them; ages are left out for the same reason.
    app_flagged = [{k: r[k] for k in ('id', 'name', 'site', 'slug', 'products', 'fetchedAt', 'flags', 'reasons', 'hidden')} for r in flagged]
    app_doc = {**summary, 'flaggedShops': app_flagged}
    app_doc.pop('outcomesSeen', None); app_doc.pop('mode', None)
    for r in app_doc['flaggedShops']:
        r['reasons'] = [x.split(' for ')[0] if x.startswith('no successful refresh') else x for x in r['reasons']]
    save(APP_OUT, app_doc, indent=None)
    if record:
        st['updatedAt'] = iso(t_now)
        save(STATE, st, indent=None)
        hist = HIST.read_text().splitlines()[-299:] if HIST.exists() else []
        hist.append(json.dumps(summary, ensure_ascii=False))
        HIST.write_text('\n'.join(hist) + '\n')
    rc = load(LOGS / 'recrawl_shops.json', {})   # BL-80 auto-recrawl results (tools/recrawl_flagged.py)
    rc_lines = [f"- recrawled {x.get('name')} ({x.get('site')}): {x.get('why')} -> {x.get('result')}"
                + (f" ({x.get('after'):,} products)" if isinstance(x.get('after'), int) else '')
                for x in (rc.get('shops') or []) if x.get('result') not in (None, 'not reached (budget)')]
    if flagged:
        lines = [f"STALE_SHOPS {iso(t_now)} {len(flagged)} of {len(rows)} shops with products flagged "
                 f"({', '.join(f'{k} {v}' for k, v in byflag.items())}). Deploys not blocked."]
        for r in flagged[:40]:
            lines.append(f"- {r['name']} ({r['site']}): {'; '.join(r['reasons'])}; last refresh {r['fetchedAt']}")
        if len(flagged) > 40:
            lines.append(f'- … {len(flagged) - 40} more in logs/shop_freshness.json')
        if rc_lines:
            lines.append(f"AUTO_RECRAWL {rc.get('generatedAt')} ({rc.get('mode')}): {rc.get('recrawled', 0)} recrawled, {rc.get('fixed', 0)} now have products; {rc.get('candidates', 0)} candidates")
            lines.extend(rc_lines[:40])
        ALERT.write_text('\n'.join(lines) + '\n')
    elif ALERT.exists():
        ALERT.unlink()
    print(json.dumps({k: summary[k] for k in ('mode', 'outcomesSeen', 'shopsWithProducts', 'products', 'buckets', 'flagged', 'byFlag', 'pricedShare', 'stockShare')}))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:  # never break the pipeline
        print(f'shop_freshness error: {type(e).__name__}: {e}')
        sys.exit(0)
