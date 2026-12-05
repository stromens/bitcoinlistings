#!/usr/bin/env python3
"""BL-80 health step: auto-recrawl live shops that show no products or lost more than half their catalog.

Reads the previous pass's logs/shop_freshness.json. Picks shops flagged 'empty' (a product-selling listing
with no catalog) or 'drop' with a fall > 50 % (BLS_RECRAWL_DROP). Each one gets a full (non --json-only)
refresh_products.py run for that id, at most once per BLS_RECRAWL_HOURS (6 h) per shop, inside a total
budget (light 6 min, full 25 min). Results go to logs/recrawl_shops.json, which shop_freshness.py
folds into logs/STALE_SHOPS so the discovery and health routines see them. Zero AI; never hides a shop.
  recrawl_flagged.py --mode light|full [--dry-run]
"""
import _paths  # noqa: E402
import argparse, datetime as dt, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(_paths.ROOT_S); LOGS = ROOT / 'logs'
FR = LOGS / 'shop_freshness.json'; OUT = LOGS / 'recrawl_shops.json'; ST = LOGS / 'recrawl_state.json'
DROP = float(os.environ.get('BLS_RECRAWL_DROP', '0.5')); EVERY_H = float(os.environ.get('BLS_RECRAWL_HOURS', '6'))

def load(p, d):
    try: return json.loads(p.read_text())
    except Exception: return d

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--mode', default='light'); ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    budget = 360 if a.mode == 'light' else 1500
    fr = load(FR, {}); st = load(ST, {})
    now = time.time(); picks = []
    for r in fr.get('shops') or []:
        why = ''
        if 'empty' in (r.get('flags') or []):
            why = 'empty'
        elif 'drop' in (r.get('flags') or []):
            m = next((re.search(r'\(-(\d+)%\)', x) for x in r.get('reasons') or [] if x.startswith('products ')), None)
            if m and int(m.group(1)) / 100 > DROP:
                why = f'drop -{m.group(1)}%'
        if not why:
            continue
        last = (st.get(r['id']) or {}).get('at', 0)
        if now - last < EVERY_H * 3600:
            continue
        picks.append((r, why))
    # drops first (a shop that had a catalog), then empties by name
    picks.sort(key=lambda x: (not x[1].startswith('drop'), x[0].get('name') or ''))
    t0 = time.time(); res = []
    for r, why in picks:
        left = budget - (time.time() - t0)
        if left < 60:
            res.append({'id': r['id'], 'name': r.get('name'), 'site': r.get('site'), 'why': why, 'result': 'not reached (budget)'}); continue
        rec = {'id': r['id'], 'name': r.get('name'), 'site': r.get('site'), 'why': why, 'before': r.get('products') or 0}
        if a.dry_run:
            rec['result'] = 'dry-run'; res.append(rec); continue
        shop_b = int(min(300, left - 30))
        try:
            p = subprocess.run([sys.executable, str(ROOT / 'tools' / 'refresh_products.py'), r['id'], '--cap', '0', '--shop-budget', str(shop_b)],
                               capture_output=True, text=True, timeout=shop_b + 90, cwd=str(ROOT))
            m = re.search(r'DONE shopsWithProducts (\d+) products (\d+)', p.stdout or '')
            rec['after'] = int(m.group(2)) if m else None
            rec['result'] = 'ok' if m and int(m.group(2)) > 0 else 'still empty'
        except subprocess.TimeoutExpired:
            rec['result'] = 'timeout'
        st[r['id']] = {'at': time.time(), 'why': why, 'result': rec['result']}
        res.append(rec)
    out = {'generatedAt': dt.datetime.now().astimezone().isoformat(timespec='seconds'), 'mode': a.mode,
           'candidates': len(picks), 'recrawled': sum(1 for x in res if x.get('result') in ('ok', 'still empty', 'timeout')),
           'fixed': sum(1 for x in res if x.get('result') == 'ok'), 'shops': res}
    if not a.dry_run:
        OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1)); ST.write_text(json.dumps(st))
    print(json.dumps({k: out[k] for k in ('mode', 'candidates', 'recrawled', 'fixed')}))
    return 0

if __name__ == '__main__':
    try: sys.exit(main())
    except Exception as e:
        print(f'recrawl_flagged error: {type(e).__name__}: {e}'); sys.exit(0)
