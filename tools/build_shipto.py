#!/usr/bin/env python3
"""Compact ships-to data for the "Ships to" country filter (browse + search). Zero AI, no network.

Input : data/shipping_countries.json (already has data/shipping_overrides.json applied).
Output: app/data/shipto.json
  { v, builtAt, shops: { <shopId>: entry } }
  entry = { "y": [ISO...]            countries with a shipping rate / in the checkout ship-to list
            "w": 1                   worldwide (checkout or zone says rest of world)
            "x": [ISO...]            excluded countries
            "n": [ISO...]            sampled sources only: countries actually tested with NO rate
            "s": 1 }                 sampled source (Woo shipping-rate probe on a test set):
                                     a country neither in y, n, nor worldwide -> unknown
  A shop missing from "shops" is unknown for every country.

Known sources only: checkout, woo-checkout, shopify-zones, woo-rates (sampled), and manual overrides whose
evidence is a checkout / cart country list or a platform shipping-zone API. Policy-page overrides (Berylmedia)
and text/digital sources are left out (= unknown).
"""
import _paths  # noqa: E402
import json, os, re, sys, time

B = _paths.ROOT_S
SRC = f'{B}/data/shipping_countries.json'
OVR = f'{B}/data/shipping_overrides.json'
OUT = f'{B}/app/data/shipto.json'

KNOWN = {'checkout', 'woo-checkout', 'shopify-zones', 'woo-rates'}
# EU-27 extension results (sidecar, survives ship_countries.py rewrites of shipping_countries.json):
# { <shopId>: { tested: [ISO...], got: [ISO...] } } from tools/woo_eu_probe.py
EU_PROBE_FILE = f'{B}/data/woo_eu_probe.json'
try:
    EU_PROBE = json.load(open(EU_PROBE_FILE)).get('shops', {})
except Exception:
    EU_PROBE = {}
# Manual overrides that are NOT from a checkout/cart country list or a shipping-zone API.
OVERRIDE_NOT_KNOWN = {'xfc21401d804595fa093cf58d'}  # Berylmedia: Bezorgen policy page text
WOO_BASE_TESTS = {'US', 'GB', 'DE', 'MN', 'BO', 'KE', 'IS', 'NL', 'FR', 'ES', 'IT', 'CH', 'CA', 'AU', 'ZA', 'BR', 'JP'}


def codes(xs):
    return sorted({str(c).upper() for c in (xs or []) if isinstance(c, str) and re.fullmatch(r'[A-Za-z]{2}', c)})


def woo_rates_tested(rec):
    """Countries the Woo Store API rate probe actually tested, or None if it cannot be determined."""
    txt = ' '.join(rec.get('evidence') or [])
    m = re.search(r'rates for (\d+) of (\d+) test countries', txt)
    if not m:
        return None
    got, n = int(m.group(1)), int(m.group(2))
    cs = set(codes(rec.get('countries')))
    if got == n:
        return cs  # every tested country got a rate
    if n == len(WOO_BASE_TESTS):
        return set(WOO_BASE_TESTS)
    if n == len(WOO_BASE_TESTS) + 1:
        extra = cs - WOO_BASE_TESTS
        if len(extra) == 1:
            return set(WOO_BASE_TESTS) | extra  # the shop's home country was added to the test set
    return None


def sampled_negatives(rec, tested_hint=None):
    txt = ' '.join((rec.get('evidence') or []) + (rec.get('notes') or []))
    neg = set()
    # "The same update-customer call for NO, DK, FI, DE and US returned no shipping rates."
    m = re.search(r'call for ([A-Z, ]+?)(?: and ([A-Z]{2}))? returned no shipping rates', txt)
    if m:
        neg |= set(re.findall(r'\b[A-Z]{2}\b', m.group(0).split('returned')[0].replace('call for', '')))
    return neg


def build():
    data = json.load(open(SRC))
    try:
        ovr = json.load(open(OVR)).get('shops', {})
    except Exception:
        ovr = {}
    out = {}
    stats = {'known': 0, 'sampled': 0, 'unknown': 0, 'override_not_known': 0}
    merged_ext = 0
    for sid, rec in data.items():
        src = rec.get('source') or ''
        lvl = rec.get('level')
        if sid in OVERRIDE_NOT_KNOWN:
            stats['override_not_known'] += 1
            continue
        if src == 'manual-override':
            if sid not in ovr:
                stats['unknown'] += 1
                continue
        elif src not in KNOWN and not (src == '' and sid in EU_PROBE and EU_PROBE[sid].get('tested')):
            stats['unknown'] += 1
            continue
        if lvl in (None, 'none', 'digital', 'domestic', 'region') and not (sid in EU_PROBE and EU_PROBE[sid].get('tested') and lvl in (None, 'none')):
            stats['unknown'] += 1
            continue
        y = codes(rec.get('countries'))
        x = codes(rec.get('except'))
        w = bool(rec.get('worldwide'))
        e = {}
        if y:
            e['y'] = y
        if w:
            e['w'] = 1
        if x:
            e['x'] = x
        sampled = src == 'woo-rates'
        neg = set()
        ext = EU_PROBE.get(sid)
        if ext and src in ('woo-rates', '') and not w:
            # EU-27 extension of the Woo Store API rate probe (tools/woo_eu_probe.py): same method, more tested countries.
            # Merge: y = old yes + newly tested-with-rate; tested = old tested + newly tested.
            new_tested = set(codes(ext.get('tested')))
            new_got = set(codes(ext.get('got'))) & new_tested
            old_tested = (woo_rates_tested(rec) if sampled else None) or set()
            if new_tested:
                y = sorted(set(y) | new_got)
                tested_all = old_tested | new_tested | set(y)
                e = {}
                if y:
                    e['y'] = y
                e['s'] = 1
                sampled = True
                neg = tested_all - set(y)
                merged_ext += 1
        elif sampled and not w:
            tested = woo_rates_tested(rec)
            e['s'] = 1
            if tested:
                neg = tested - set(y)
        if src == 'manual-override':
            o = ovr.get(sid) or {}
            neg = sampled_negatives(o)
            otxt = ' '.join((o.get('evidence') or []) + [o.get('note') or ''])
            if neg or re.search(r'tested countr', otxt, re.I):
                e['s'] = 1
                sampled = True
        if neg:
            e['n'] = sorted(neg - set(x))
        if not (y or w):
            stats['unknown'] += 1
            continue
        out[sid] = e
        stats['sampled' if sampled else 'known'] += 1
    res = {'v': 1, 'builtAt': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'shops': out}
    tmp = OUT + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(res, f, separators=(',', ':'), sort_keys=True)
    os.replace(tmp, OUT)
    print(f'shipto: {len(out)} known shops -> {OUT} {stats} eu_probe_merged={merged_ext} bytes={os.path.getsize(OUT)}')


if __name__ == '__main__':
    build()
