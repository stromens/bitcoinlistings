#!/usr/bin/env python3
"""Precision gate for browse/search facets (zero AI).

the maintainer's rule: never be inaccurate. A node/facet pair whose sampled precision in the facet accuracy audit is below
98% is hidden (not written to ps/f, and removed from ps/pf and ps/sf for that node's items) until a later audit
scores it at 98% or more.

Usage: python3 tools/facet_precision_gate.py <facet_accuracy.json> [--out app/data/facet-precision-hide.json]
The list is regenerated from the audit; a pair leaves the list only when the audit measured it again at >= 98%.
"""
import argparse, datetime as dt, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'app', 'data', 'facet-precision-hide.json')
MIN_PRECISION = 0.98


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('audit')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    rows = json.load(open(a.audit))['rows']
    prev = {}
    if os.path.exists(a.out):
        prev = {(h['node'], h['facet']): h for h in json.load(open(a.out)).get('hidden', []) if not h.get('manual')}
    measured = {}
    for r in rows:
        measured[(r['leaf'], r['facet'])] = r
    hidden = {}
    for k, r in measured.items():
        p = r.get('precision')
        if p is not None and p < MIN_PRECISION:
            hidden[k] = {'node': k[0], 'facet': k[1], 'precision': p, 'precision_n': r.get('precision_n')}
    # manual hides (cause outside the facet, e.g. browse misfiles): kept until removed by hand
    manual = []
    if os.path.exists(a.out):
        manual = json.load(open(a.out)).get('manual', [])
    for h in manual:
        hidden[(h['node'], h['facet'])] = dict(h, manual=True)
    # pairs hidden before but not measured now (e.g. already hidden, so not sampled): keep hidden
    for k, h in prev.items():
        if k not in measured or measured[k].get('precision') is None:
            hidden.setdefault(k, h)
    out = {'updated': dt.datetime.now().astimezone().isoformat(timespec='seconds'),
           'source': os.path.relpath(os.path.abspath(a.audit), ROOT), 'min_precision': MIN_PRECISION,
           'manual': manual, 'hidden': [hidden[k] for k in sorted(hidden)]}
    json.dump(out, open(a.out, 'w'), ensure_ascii=False, indent=1)
    print(f'{len(out["hidden"])} node/facet pairs hidden -> {a.out}')


if __name__ == '__main__':
    main()
