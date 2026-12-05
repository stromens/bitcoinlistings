#!/usr/bin/env python3
"""Print shops-added rolling-window counts from the live search index. Zero AI.

Uses the same rules as app/lib/listings.ts shopsAddedStats(): last 24 hours,
7 / 30 / 365 days, all-time = every live shop. Period counts skip shops with
no parseable createdAt. Optional --now ISO timestamp for a frozen clock.
"""
from __future__ import annotations
import _paths  # noqa: E402
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path

INDEX = Path((_paths.ROOT_S + '/app/data/search-index.json'))
MS = {
    'hours24': 24 * 3600 * 1000,
    'days7': 7 * 86400 * 1000,
    'days30': 30 * 86400 * 1000,
    'days365': 365 * 86400 * 1000,
}

def parse_iso(s: str):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return None

def counts(docs, now: datetime):
    dated = undated = 0
    hours24 = days7 = days30 = days365 = 0
    midnight = 0
    now_ms = int(now.timestamp() * 1000)
    for d in docs:
        at = d.get('createdAt') or ''
        t = parse_iso(at)
        if t is None:
            undated += 1
            continue
        dated += 1
        if t.hour == 0 and t.minute == 0 and t.second == 0 and t.microsecond == 0:
            midnight += 1
        age = now_ms - int(t.timestamp() * 1000)
        if age <= MS['hours24']:
            hours24 += 1
        if age <= MS['days7']:
            days7 += 1
        if age <= MS['days30']:
            days30 += 1
        if age <= MS['days365']:
            days365 += 1
    return {
        'hours24': hours24,
        'days7': days7,
        'days30': days30,
        'days365': days365,
        'allTime': len(docs),
        'dated': dated,
        'undated': undated,
        'dayPrecisionMidnight': midnight,
        'computedAt': now.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z',
        'indexBuiltAt': None,
        'docs': len(docs),
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--now', help='ISO timestamp to freeze the clock (UTC if naive)')
    ap.add_argument('--index', default=str(INDEX))
    args = ap.parse_args()
    data = json.loads(Path(args.index).read_text())
    docs = data.get('docs') or []
    if args.now:
        now = parse_iso(args.now)
        if now is None:
            sys.exit('bad --now')
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
    else:
        now = datetime.now(timezone.utc)
    out = counts(docs, now)
    out['indexBuiltAt'] = data.get('builtAt')
    json.dump(out, sys.stdout)
    sys.stdout.write('\n')

if __name__ == '__main__':
    main()
