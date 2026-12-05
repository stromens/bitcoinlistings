#!/usr/bin/env python3
"""Hide product catalogs that were not reconfirmed recently. No AI.

  freshness_guard.py apply    move stale crawl/products/<id>.json -> crawl/products-stale/
  freshness_guard.py restore  move them back (run before each refresh so the
                              crawler keeps its discovered base URL and can
                              reconfirm the shop; a reconfirmed shop gets a new
                              fetchedAt and stays visible)
  freshness_guard.py report   print the picture without moving anything

A catalog is confirmed when refresh_products.py writes it (fetchedAt). Catalogs
written by older one-off tools have no fetchedAt; their file mtime is used.
Stale = not confirmed for STALE_HOURS (48h = two missed nightly full passes
and every hourly light pass in between). Stale products are hidden, never shown
as current. Safety brake: if one run would hide more than BRAKE_SHARE of all
products, nothing is hidden and the health check raises an alert, because a
mass loss means the crawler broke, not that the shops emptied.
Writes logs/freshness.json.
"""
from __future__ import annotations
import _paths  # noqa: E402
import datetime as dt, json, os, shutil, sys
from pathlib import Path

ROOT = Path(_paths.ROOT_S)
LIVE = ROOT / 'crawl' / 'products'
STALE = ROOT / 'crawl' / 'products-stale'
OUT = ROOT / 'logs' / 'freshness.json'
STALE_HOURS = float(os.environ.get('BLS_STALE_HOURS', '48'))
BRAKE_SHARE = float(os.environ.get('BLS_BRAKE_SHARE', '0.15'))

def confirmed_at(p: Path, d: dict) -> dt.datetime:
    fa = d.get('fetchedAt')
    if fa:
        try:
            return dt.datetime.fromisoformat(fa.replace('Z', '+00:00'))
        except ValueError:
            pass
    return dt.datetime.fromtimestamp(p.stat().st_mtime, dt.timezone.utc)

def listed_ids() -> set[str]:
    # Only catalogs of shops on the test site count (others are never indexed).
    sys.path.insert(0, str(ROOT / 'tools'))
    from refresh_products import shop_list
    return {s['id'] for s in shop_list()[0]}

def scan(folder: Path):
    now = dt.datetime.now(dt.timezone.utc)
    rows = []
    listed = listed_ids()
    for p in sorted(folder.glob('*.json')):
        if p.stem not in listed:
            continue
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        n = len(d.get('items') or [])
        if not n:
            continue
        age = (now - confirmed_at(p, d)).total_seconds() / 3600
        rows.append({'id': p.stem, 'n': n, 'ageH': round(age, 1), 'dated': bool(d.get('fetchedAt')), 'src': d.get('src', '')})
    return rows

def main() -> None:
    mode = (sys.argv[1:] or ['report'])[0]
    STALE.mkdir(parents=True, exist_ok=True)
    if mode == 'restore':
        moved = 0
        for p in STALE.glob('*.json'):
            dst = LIVE / p.name
            if dst.exists():          # crawler already wrote a fresh copy
                p.unlink()
            else:
                shutil.move(str(p), dst)
            moved += 1
        print(f'freshness restore: {moved} catalogs back for reconfirmation')
        return
    rows = scan(LIVE)
    total = sum(r['n'] for r in rows)
    stale = [r for r in rows if r['ageH'] > STALE_HOURS]
    stale_n = sum(r['n'] for r in stale)
    undated = [r for r in rows if not r['dated']]
    braked = bool(total) and stale_n > BRAKE_SHARE * total
    hidden = []
    if mode == 'apply' and stale and not braked:
        for r in stale:
            shutil.move(str(LIVE / f"{r['id']}.json"), STALE / f"{r['id']}.json")
            hidden.append(r['id'])
    rep = {
        'at': dt.datetime.now().astimezone().isoformat(timespec='seconds'),
        'staleHours': STALE_HOURS, 'shopsWithCatalog': len(rows), 'products': total,
        'staleShops': len(stale), 'staleProducts': stale_n,
        'hiddenShops': len(hidden) if mode == 'apply' else 0,
        'brake': braked, 'brakeShare': BRAKE_SHARE,
        'undatedShops': len(undated), 'undatedProducts': sum(r['n'] for r in undated),
        'oldestAgeH': max((r['ageH'] for r in rows), default=0),
        'stale': stale[:50],
    }
    if mode != 'report':
        OUT.write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: v for k, v in rep.items() if k != 'stale'}))

if __name__ == '__main__':
    main()
