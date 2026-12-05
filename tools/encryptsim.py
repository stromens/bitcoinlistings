#!/usr/bin/env python3
"""encryptSIM (SvelteKit) catalog adapter, zero AI tokens.

Public data only, openly identified bot (BitcoinListingsBot/1.0), no Origin/Referer, >=2s between requests:
  1. /destinations/__data.json   -> list of destinations (slug, name, country / region / global)
  2. /_app/remote/fn983c/getPackageDetails?payload=<b64url(devalue({kind,value}))>
     (the same call the public site's package builder makes) -> light / standard / power plans with USD prices.
robots.txt of encryptsim.com only disallows /api/. Rows: [title, path, 'p', extra, image, cats, price, 'USD', stock].
Global + regions are refreshed every run; countries rotate through a cursor within a time budget and
older country rows are kept from the previous catalog.
"""
from __future__ import annotations
import base64, json, re, time
from pathlib import Path
from urllib.parse import urlparse

B = Path(__file__).resolve().parent.parent
HOST = 'https://encryptsim.com'
CURSOR = B / 'data' / 'encryptsim_cursor.json'
SHOP_FILE = B / 'crawl' / 'products' / 'x90e43cb46384d4a54b97c2aa.json'
TIERS = ('light', 'standard', 'power')


def _b64(s: str) -> str:
    return base64.b64encode(s.encode()).decode().rstrip('=').replace('+', '-').replace('/', '_')


def devalue_obj(d: dict) -> str:
    keys = list(d)
    return json.dumps([{k: i + 1 for i, k in enumerate(keys)}] + [d[k] for k in keys], ensure_ascii=False, separators=(',', ':'))


def parse_devalue(s: str):
    arr = json.loads(s)
    memo = {}
    def h(i):
        if i == -1: return None
        if i in memo: return memo[i]
        v = arr[i]
        if isinstance(v, list):
            out = []; memo[i] = out
            out.extend(h(x) if isinstance(x, int) else x for x in v); return out
        if isinstance(v, dict):
            out = {}; memo[i] = out
            for k, x in v.items(): out[k] = h(x) if isinstance(x, int) else x
            return out
        memo[i] = v; return v
    return h(0)


def _body(r):
    if r is None or isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
        return ''
    return r.text or ''


def _destinations(raw: str):
    nodes = json.loads(raw).get('nodes') or []
    for n in nodes:
        d = n.get('data') if isinstance(n, dict) else None
        if isinstance(d, list) and len(d) > 50:
            root = parse_devalue(json.dumps(d))
            return root.get('items') or []
    return []


def _country_codes():
    try:
        rows = json.loads((B / 'data' / 'countries_all.json').read_text())
        m = {r['name'].lower(): r['code'] for r in rows}
    except Exception:
        m = {}
    m.update({'united states': 'US', 'united kingdom': 'GB', 'south korea': 'KR', 'russia': 'RU', 'czech republic': 'CZ', 'czechia': 'CZ',
              'turkey': 'TR', 'turkiye': 'TR', 'vietnam': 'VN', 'hong kong': 'HK', 'macau': 'MO', 'taiwan': 'TW'})
    m.update({'anguilla': 'AI', 'aruba': 'AW', 'bermuda': 'BM', 'bonaire': 'BQ', 'saba': 'BQ', 'sint eustatius': 'BQ', 'british virgin islands': 'VG',
              'cayman islands': 'KY', "côte d'ivoire": 'CI', 'curaçao': 'CW', 'democratic republic of the congo': 'CD', 'republic of the congo': 'CG',
              'faroe islands': 'FO', 'french guiana': 'GF', 'french polynesia': 'PF', 'gibraltar': 'GI', 'greenland': 'GL', 'guadeloupe': 'GP',
              'guam': 'GU', 'guernsey': 'GG', 'isle of man': 'IM', 'jersey': 'JE', 'kosovo': 'XK', 'macao': 'MO', 'martinique': 'MQ', 'mayotte': 'YT',
              'montserrat': 'MS', 'palestine, state of': 'PS', 'puerto rico': 'PR', 'réunion': 'RE', 'saint barthélemy': 'BL',
              'saint martin (french part)': 'MF', 'sint maarten (dutch part)': 'SX', 'timor - leste': 'TL', 'turks and caicos islands': 'TC',
              'virgin islands (u.s.)': 'VI'})
    return m


def encryptsim(s, base, rules, cap, polite, allowed, log=print, budget_secs=420, max_countries=60):
    hdr = {'x-sveltekit-pathname': '/', 'x-sveltekit-search': ''}
    r = polite(s, HOST + '/destinations/__data.json', rules, accept_json=True, timeout=40)
    dests = _destinations(_body(r))
    if not dests:
        log('encryptsim adapter: destination list unavailable'); return [], 'USD', 'encryptsim', False
    codes = _country_codes()
    targets, skipped = [], []
    for d in dests:
        slug, name, kind = d.get('slug'), (d.get('name') or '').strip(), d.get('pageKind')
        if not slug or not name: continue
        if kind == 'package-destination':
            targets.append((0, slug, name, {'kind': 'global' if slug == 'global' else 'region', 'value': slug}))
        elif kind == 'local-destination':
            c = codes.get(name.lower())
            if c: targets.append((1, slug, name, {'kind': 'country', 'value': c}))
            else: skipped.append(name)
    regional = [t for t in targets if t[0] == 0]
    countries = [t for t in targets if t[0] == 1]
    try: cur = int(json.loads(CURSOR.read_text()).get('next', 0))
    except Exception: cur = 0
    cur %= max(1, len(countries))
    rot = (countries[cur:] + countries[:cur])
    todo = regional + rot
    t0, done_slugs, rows, errs, nxt = time.time(), set(), [], 0, 0
    countries_done = 0
    for _, slug, name, arg in todo:
        if time.time() - t0 > budget_secs: break
        if arg['kind'] == 'country':
            if countries_done >= max_countries: break
        url = f"{HOST}/_app/remote/fn983c/getPackageDetails?payload={_b64(devalue_obj(arg))}"
        r = polite(s, url, rules, accept_json=True, timeout=40, headers=hdr)
        txt = _body(r)
        try:
            j = json.loads(txt); assert j.get('type') == 'result'
            data = (parse_devalue(j['result']) or {}).get('data') or {}
        except Exception:
            errs += 1
            if errs >= 8: log('encryptsim adapter: too many errors, stopping'); break
            continue
        if arg['kind'] == 'country': countries_done += 1
        done_slugs.add(slug)
        for tier in TIERS:
            p = (data.get(tier) or {}).get('package')
            if not p or p.get('isTopup') or not isinstance(p.get('price'), (int, float)) or p['price'] <= 0: continue
            label = p.get('dataLabel') or ''
            days = p.get('validityDays')
            title = f"eSIM {name} - {label}" + (f", {days} days" if days else '') + (' (unlimited)' if p.get('isUnlimited') else '')
            rows.append([title[:110], f"/destinations/{slug}#{p.get('id')}", 'p', '', f"{HOST}/assets/destination-headers/{slug}.avif",
                         'eSIM data plan', f"{p['price']:g}", p.get('currency') or 'USD', ''])
    # advance the cursor over the countries actually refreshed
    if countries:
        refreshed = [i for i, t in enumerate(rot) if t[1] in done_slugs]
        if refreshed: nxt = (cur + max(refreshed) + 1) % len(countries)
        try: CURSOR.write_text(json.dumps({'next': nxt, 'updatedAt': time.strftime('%Y-%m-%dT%H:%M:%S%z')}))
        except Exception: pass
    # keep older rows for destinations not refreshed this run
    try:
        old = json.loads(SHOP_FILE.read_text()).get('items') or []
    except Exception:
        old = []
    seen = {r[1] for r in rows}
    for o in old:
        sl = (o[1] or '').split('#')[0].rsplit('/', 1)[-1]
        if sl not in done_slugs and o[1] not in seen:
            rows.append(o); seen.add(o[1])
    log(f'encryptsim adapter: {len(rows)} rows, refreshed {len(done_slugs)} destinations ({countries_done} countries), skipped {len(skipped)} unmapped, errs={errs}')
    return rows, 'USD', 'encryptsim', False
