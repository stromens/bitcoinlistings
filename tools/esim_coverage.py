#!/usr/bin/env python3
"""Deterministic eSIM country/region coverage (zero AI).

Reads product titles, shop categories/tags and URLs from the eSIM store and
crawl files, maps each plan to countries and/or regions, and writes
app/data/esim-coverage.json. A plan is never assigned to a country unless
that country is named (or coded) in the product data. Bare regional or global
labels stay on the region tile only. Unknown coverage goes under Other.

Hooked from write_product_search.py on every index build.
"""
from __future__ import annotations

import _paths  # noqa: E402
import json, os, re, unicodedata, sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote, urlparse, parse_qs

B = Path(_paths.ROOT_S)
PLACES = B / 'tools' / 'esim_places.json'
CRAWL = B / 'crawl' / 'products'
ES_PUB = B / 'app' / 'public' / 'es'
OUT = B / 'app' / 'data' / 'esim-coverage.json'

# Words that are also ISO 3166-1 alpha-2 codes — never match as codes in free text.
ISO2_STOP = {
    'AN', 'AM', 'AS', 'AT', 'BE', 'BY', 'CAN',  # CAN is iso3
    'DO', 'IN', 'IS', 'IT', 'ME', 'MY', 'NO', 'SO', 'TO', 'ID',
}

# 2–3 letter aliases that are safe in free text (not ordinary English words).
SAFE_SHORT = {
    'uk', 'usa', 'uae', 'drc', 'prc', 'hk', 'rok', 'dprk', 'nz',
}

NOISE = {
    'buy', 'esim', 'esims', 'e', 'sim', 'sims', 'data', 'plan', 'plans', 'package', 'packages',
    'bundle', 'bundles', 'pack', 'packs', 'premium', 'unlimited', 'unlim', 'lite', 'plus',
    'day', 'days', 'gb', 'mb', 'tb', 'fixed', 'travel', 'mobile', 'local', 'internet',
    'valid', 'validity', 'hotspot', 'high', 'speed', 'standard', 'basic', 'pro', 'max',
    'daily', 'weekly', 'monthly', 'year', 'years', 'month', 'months', 'week', 'weeks',
    'and', 'or', 'the', 'of', 'for', 'with', 'from', 'to', 'in', 'on', 'at', 'a', 'an',
    'areas', 'area', 'countries', 'country', 'regions', 'region', 'destinations',
    'destination', 'worldwide',  # worldwide is handled as a region alias, stripped after region scan
    'usip', 'nonhkip', 'hkip', 'ip', 'new', 'test',
}

SIZE_RE = re.compile(
    r'(?P<n>\d+(?:[.,]\d+)?)\s*(?P<u>t|g|m)b\b|(?P<unlim>\bunlimited\b|\bunlim\b)',
    re.I,
)
DAYS_RE = re.compile(
    r'(?<![a-z])(?P<n>\d+)\s*[\-]?\s*(?:days?|day|tage|tagen|d[ií]as|jours?|dagar|dagen|giorni|jahre?|years?|jahr|d\b)',
    re.I,
)

# Curated short aliases only. Locale-generated 1–3 letter leftovers (and, nga, man, tai…) are dropped.
SAFE_ALIAS_SHORT = {
    'uk', 'usa', 'uae', 'drc', 'prc', 'hk', 'nz', 'cis', 'gcc', 'sea', 'lao', 'nac',
}
STOP_ALIAS = {
    'and', 'or', 'the', 'a', 'an', 'to', 'in', 'of', 'on', 'for', 'per', 'are', 'can',
    'arm', 'nor', 'est', 'sur', 'ben', 'ton', 'plus', 'new', 'test', 'man', 'car',
    'day', 'days', 'data', 'plan', 'buy', 'esim', 'not', 'be', 'as', 'at', 'by', 'so',
    'it', 'is', 'my', 'no', 'do', 'me', 'if', 'us', 'eu',
}

def _alias_ok(p: str, allow_short: bool = False) -> bool:
    if not p or p in STOP_ALIAS:
        return False
    letters = p.replace(' ', '')
    latin = all(ord(ch) < 0x80 for ch in letters)
    # Latin 1–3 letter leftovers are almost always collisions (and, nga, man, tai).
    # Chinese / Japanese country names are often 2 characters (瑞典, 日本) and must be kept.
    if latin and len(letters) <= 3:
        return letters in SAFE_ALIAS_SHORT
    return len(letters) >= 2

_PL = None
_IDX = None  # phrase -> ('cc', code) or ('rg', id)


def _fold(s: str) -> str:
    """Case-fold, strip Latin diacritics, keep letters and marks of every other script."""
    out = []
    for ch in unicodedata.normalize('NFKD', s or ''):
        cat = unicodedata.category(ch)
        if cat.startswith('M'):
            # Keep non-Latin combining marks (e.g. Devanagari vowels); drop Latin diacritics.
            if out and any(ord(c) >= 0x80 for c in out[-1]):
                out.append(ch)
            continue
        if ch.isalnum():
            out.append(ch)
        else:
            out.append(' ')
    return re.sub(r'\s+', ' ', ''.join(out)).casefold().strip()


def _tokens(s: str) -> list[str]:
    return [t for t in _fold(s).split(' ') if t]


def places() -> dict:
    global _PL
    if _PL is None:
        _PL = json.loads(PLACES.read_text())
    return _PL


def index() -> dict:
    """Longest-first phrase index. Built once."""
    global _IDX
    if _IDX is not None:
        return _IDX
    name = {}
    iso2 = {}
    iso3 = {}
    slug = {}
    max_n = 1
    for c in places()['countries']:
        code = c['code']
        iso2[code.lower()] = ('cc', code)
        if c.get('iso3'):
            iso3[c['iso3'].lower()] = ('cc', code)
        slug[c['slug']] = ('cc', code)
        for a in c['aliases'] + [c['name'], c['slug'].replace('-', ' ')]:
            p = _fold(a)
            if not _alias_ok(p):
                continue
            # Drop 'america' (clashes with North/South/Latin America)
            if p == 'america':
                continue
            name.setdefault(p, ('cc', code))
            max_n = max(max_n, len(p.split()))
    for r in places()['regions']:
        slug[r['slug']] = ('rg', r['id'])
        for a in r['aliases'] + [r['name'], r['slug'].replace('-', ' ')]:
            p = _fold(a)
            if not _alias_ok(p, allow_short=True):
                continue
            if len(p) <= 2:
                continue
            # Region names win over country aliases when equal length? Europe is unique.
            # 'eu' is 2 letters — skip here; handled as region in code context only.
            name[p] = ('rg', r['id'])  # region overwrites country if same phrase (e.g. none expected)
            max_n = max(max_n, len(p.split()))
    # extra non-locale aliases
    extras = {
        'canary islands': ('cc', 'IC'),
        'canaries': ('cc', 'IC'),
        'kosovo': ('cc', 'XK'),
        'bonaire': ('cc', 'BQ'),
        'saba': ('cc', 'BQ'),
        'sint eustatius': ('cc', 'BQ'),
        'st eustatius': ('cc', 'BQ'),
        'hawaii': ('cc', 'US'),
        'us hi': ('cc', 'US'),
        'congo brazzaville': ('cc', 'CG'),
        'congo kinshasa': ('cc', 'CD'),
        'democratic republic of the congo': ('cc', 'CD'),
        'congo democratic republic': ('cc', 'CD'),
        'congodemocraticrepublic': ('cc', 'CD'),
        'north macedonia': ('cc', 'MK'),
        'republic of north macedonia': ('cc', 'MK'),
        'macedonia': ('cc', 'MK'),
        'mainland china': ('cc', 'CN'),
        'ivory coast': ('cc', 'CI'),
        'cote divoire': ('cc', 'CI'),
        'hong kong': ('cc', 'HK'),
        'macau': ('cc', 'MO'),
        'macao': ('cc', 'MO'),
        'great britain': ('cc', 'GB'),
        'england': ('cc', 'GB'),
        'scotland': ('cc', 'GB'),
        'wales': ('cc', 'GB'),
        'turkiye': ('cc', 'TR'),
        'cabo verde': ('cc', 'CV'),
        'czech republic': ('cc', 'CZ'),
        'east timor': ('cc', 'TL'),
        'vatican': ('cc', 'VA'),
        'st kitts and nevis': ('cc', 'KN'),
        'st lucia': ('cc', 'LC'),
        'st vincent and the grenadines': ('cc', 'VC'),
        'st barthelemy': ('cc', 'BL'),
        'saint martinfrench part': ('cc', 'MF'),
        'sint maartendutch part': ('cc', 'SX'),
        'palestine state of': ('cc', 'PS'),
        'state of palestine': ('cc', 'PS'),
        'global lite': ('rg', 'global'),
        'globallite': ('rg', 'global'),
        'discover global': ('rg', 'global'),
        'global esim': ('rg', 'global'),
        'global package': ('rg', 'global'),
        'europe extra': ('rg', 'europe'),
        'europe region': ('rg', 'europe'),
        'europe region esim': ('rg', 'europe'),
        'european union': ('rg', 'eu'),
        'south east asia': ('rg', 'southeast-asia'),
        'southeast asia': ('rg', 'southeast-asia'),
        'latin america': ('rg', 'latin-america'),
        'latam': ('rg', 'latin-america'),
        'middle east': ('rg', 'middle-east'),
        'central america': ('rg', 'central-america'),
        'north america': ('rg', 'north-america'),
        'south america': ('rg', 'south-america'),
        'central asia': ('rg', 'central-asia'),
        'caribbean islands': ('rg', 'caribbean'),
        'european union and united kingdom': ('rg', 'eu'),  # plus GB added in a special case
        'cis': ('rg', 'cis'),
        'commonwealth of independent states': ('rg', 'cis'),
        'cis region': ('rg', 'cis'),
        'cis region esim': ('rg', 'cis'),
        'cenam': ('rg', 'central-america'),
        'cenam region': ('rg', 'central-america'),
        'cenam region esim': ('rg', 'central-america'),
        'sea': ('rg', 'southeast-asia'),
        'azores': ('cc', 'PT'),
        'madeira': ('cc', 'PT'),
        'marie galante': ('cc', 'GP'),
        'nada euro': ('rg', 'europe'),
        'nadaeuro': ('rg', 'europe'),
        'nada world': ('rg', 'global'),
        'nadaworld': ('rg', 'global'),

    }
    for p, v in extras.items():
        name[p] = v
        max_n = max(max_n, len(p.split()))
    _IDX = {'name': name, 'iso2': iso2, 'iso3': iso3, 'slug': slug, 'max_n': max_n}
    return _IDX


def parse_size(title: str) -> tuple[float | None, int | None]:
    """Return (gb, days). gb is -1 for unlimited. None if unknown."""
    t = title or ''
    gb = None
    # prefer an explicit GB/TB; fall back to MB
    mb_val = None
    for m in SIZE_RE.finditer(t):
        if m.group('unlim'):
            gb = -1.0
            break
        n = float(m.group('n').replace(',', '.'))
        u = m.group('u').lower()
        if u == 't':
            gb = n * 1024
            break
        if u == 'g':
            if gb is None or gb >= 0:
                gb = n if gb is None else gb  # first GB
        elif u == 'm':
            mb_val = n
    if gb is None and mb_val is not None:
        gb = mb_val / 1024.0
    days = None
    m = DAYS_RE.search(t)
    if m:
        days = int(m.group('n'))
        # "365 days" is validity, not "1 year" necessarily already captured
    return gb, days


def _lookup_phrase(phrase: str) -> tuple[str, str] | None:
    return index()['name'].get(phrase)


def extract_from_tokens(toks: list[str], allow_iso2: bool = False) -> tuple[set[str], set[str]]:
    """Greedy longest-phrase match. Returns (country codes, region ids)."""
    idx = index()
    ccs, rgs = set(), set()
    i = 0
    n = len(toks)
    max_n = idx['max_n']
    while i < n:
        matched = None
        for end in range(min(n, i + max_n), i, -1):
            phrase = ' '.join(toks[i:end])
            hit = idx['name'].get(phrase)
            if hit:
                matched = (end, hit)
                break
        if matched:
            end, hit = matched
            if hit[0] == 'cc':
                ccs.add(hit[1])
            else:
                rgs.add(hit[1])
            i = end
            continue
        tok = toks[i]
        if allow_iso2 and tok in idx['iso2'] and tok.upper() not in ISO2_STOP:
            hit = idx['iso2'][tok]
            ccs.add(hit[1])
        elif tok in SAFE_ALIAS_SHORT and tok in idx['name']:
            hit = idx['name'][tok]
            (ccs if hit[0] == 'cc' else rgs).add(hit[1])
        i += 1
    return ccs, rgs


def extract_text(text: str, allow_iso2: bool = False) -> tuple[set[str], set[str]]:
    if not text or not text.strip():
        return set(), set()
    return extract_from_tokens(_tokens(text), allow_iso2=allow_iso2)


# Tokens that are clearly not place lists
SKIP_FIELD = re.compile(
    r'^(esims?|e-?sims?|esim data plan|data plan|local esim|global esim|vpn|phone|gift cards?|game keys?)$',
    re.I,
)
COUNT_FIELD = re.compile(r'^\d+\s+countries$', re.I)


def extract_field(field: str) -> tuple[set[str], set[str]]:
    """Parse a shop category or tag field, which may be a list or a single name."""
    if not field or not field.strip():
        return set(), set()
    raw = field.strip()
    if SKIP_FIELD.match(raw) or COUNT_FIELD.match(raw):
        return set(), set()
    # Split structured lists first
    parts = re.split(r'[|,;/]+', raw)
    ccs, rgs = set(), set()
    if len(parts) > 1:
        for p in parts:
            p = p.strip()
            if not p or SKIP_FIELD.match(p) or COUNT_FIELD.match(p):
                continue
            c, r = extract_text(p, allow_iso2=False)
            ccs |= c
            rgs |= r
        return ccs, rgs
    # Single blob: may be space-separated country names (Woo concatenated lists)
    return extract_text(raw, allow_iso2=False)


def extract_path(path: str) -> tuple[set[str], set[str]]:
    ccs, rgs = set(), set()
    if not path:
        return ccs, rgs
    raw = unquote(path)
    # query codes
    q = ''
    if '?' in raw:
        q = raw.split('?', 1)[1].split('#', 1)[0]
        qs = parse_qs(q, keep_blank_values=False)
        for key in ('c', 'country', 'cc', 'iso', 'code'):
            for v in qs.get(key, []):
                c, r = extract_code(v)
                ccs |= c
                rgs |= r
        for key in ('pg', 'dest', 'destination', 'region'):
            for v in qs.get(key, []):
                c, r = extract_text(v, allow_iso2=False)
                ccs |= c
                rgs |= r
        for key in ('bundle', 'plan', 'sku'):
            for v in qs.get(key, []):
                c, r = extract_bundle_suffix(v)
                ccs |= c
                rgs |= r
                if not c and not r:
                    c, r = extract_text(v.replace('_', ' ').replace('-', ' '), allow_iso2=False)
                    ccs |= c
                    rgs |= r
    path_only = raw.split('?', 1)[0].split('#', 1)[0]
    segs = [s for s in path_only.strip('/').split('/') if s]
    idx = index()
    for s in segs:
        sl = s.lower()
        # skip generic path words
        if sl in {'product', 'products', 'esim', 'esims', 'local-esim', 'global-esim', 'destinations',
                  'package', 'packages', 'shop', 'buy', 'en', 'wp', 'produkt', 'proizvod', 'collection',
                  'collections', 'data-plans', 'data-plan'}:
            continue
        if sl in idx['slug']:
            hit = idx['slug'][sl]
            (ccs if hit[0] == 'cc' else rgs).add(hit[1])
            continue
        if re.fullmatch(r'[A-Za-z]{2}', s) and sl in idx['iso2'] and s.upper() not in ISO2_STOP:
            ccs.add(idx['iso2'][sl][1])
            continue
        if re.fullmatch(r'[A-Za-z]{3}', s) and sl in idx['iso3']:
            ccs.add(idx['iso3'][sl][1])
            continue
        # destination slugs with extra words: africa-21-areas, bosnia-and-herzegovina
        base = re.sub(r'-\d+.*$', '', sl)
        base = re.sub(r'-areas?$', '', base)
        if base in idx['slug']:
            hit = idx['slug'][base]
            (ccs if hit[0] == 'cc' else rgs).add(hit[1])
            continue
        c, r = extract_text(sl.replace('-', ' '), allow_iso2=False)
        ccs |= c
        rgs |= r
    return ccs, rgs


def extract_code(v: str) -> tuple[set[str], set[str]]:
    ccs, rgs = set(), set()
    s = (v or '').strip()
    if not s:
        return ccs, rgs
    u = s.upper().replace(' ', '')
    idx = index()
    if u in {'US-HI', 'USHI', 'HAWAII'}:
        return {'US'}, set()
    if u in {'GLOBAL', 'GLOBALLITE', 'WORLD', 'WORLDWIDE'}:
        return set(), {'global'}
    region_codes = {
        'EUROPE': 'europe', 'EU': 'europe', 'ASIA': 'asia', 'AFRICA': 'africa',
        'SOUTHEASTASIA': 'southeast-asia', 'CENTRALASIA': 'central-asia',
        'NORTHAMERICA': 'north-america', 'CENTRALAMERICA': 'central-america',
        'SOUTHAMERICA': 'south-america', 'LATAM': 'latin-america',
        'CARIBBEAN': 'caribbean', 'MIDDLEEAST': 'middle-east', 'MENA': 'mena',
        'OCEANIA': 'oceania', 'BALKANS': 'balkans', 'GCC': 'gcc', 'SCANDINAVIA': 'scandinavia',
        'CIS': 'cis', 'CENAM': 'central-america', 'SEA': 'southeast-asia',
    }
    if u in region_codes:
        return set(), {region_codes[u]}
    if u in {'CONGODEMOCRATICREPUBLIC', 'DRC'}:
        return {'CD'}, set()
    if u == 'CONGO':
        return {'CG'}, set()
    if u in {'GUERNSEY'}:
        return {'GG'}, set()
    if u in {'JERSEY'}:
        return {'JE'}, set()
    sl = s.lower()
    if len(u) == 2 and sl in idx['iso2']:
        return {idx['iso2'][sl][1]}, set()
    if len(u) == 3 and sl in idx['iso3']:
        return {idx['iso3'][sl][1]}, set()
    return extract_text(s, allow_iso2=False)


def extract_bundle_suffix(cat: str) -> tuple[set[str], set[str]]:
    """nadanada-style fixed_3GB_30D_SE / travelg_2GB_50SMS_50MIN_7D_EU / global-31-20gb."""
    if not cat:
        return set(), set()
    s = cat.strip()
    sl = s.lower()
    if sl.startswith('global') or sl == 'globallite':
        return extract_code(s)
    if '_' not in s:
        return set(), set()
    if not re.search(r'(fixed|unl|unlimited|daily|travel|bundle|gb|mb|day)', s, re.I):
        return set(), set()
    suf = s.rsplit('_', 1)[-1]
    return extract_code(suf)


def parse_coverage(title: str, category: str = '', tags: str = '', path: str = '') -> dict:
    """Return {countries: sorted list, regions: sorted list}."""
    ccs, rgs = set(), set()
    # Structured shop fields first (most precise when they list countries)
    c, r = extract_field(category)
    ccs |= c
    rgs |= r
    c, r = extract_field(tags)
    ccs |= c
    rgs |= r
    c, r = extract_bundle_suffix(category)
    ccs |= c
    rgs |= r
    c, r = extract_path(path)
    ccs |= c
    rgs |= r
    c, r = extract_text(title or '', allow_iso2=False)
    ccs |= c
    rgs |= r
    # Special: "European Union and United Kingdom" / category of the same
    blob = ' '.join([title or '', category or '', tags or ''])
    if re.search(r'european union(?:\s+and\s+united kingdom)?', blob, re.I):
        rgs.add('eu')
        if re.search(r'united kingdom|\buk\b', blob, re.I):
            ccs.add('GB')
    # If a region id leaked into countries, no — they're separate sets.
    return {'countries': sorted(ccs), 'regions': sorted(rgs)}


def load_es_records() -> tuple[list[dict], list[dict], dict]:
    """Load public eSIM shards + shop meta. Returns (records, shops, meta)."""
    meta = json.loads((ES_PUB / 'meta.json').read_text())
    shops = meta['shops']
    recs = []
    for i in range(meta['shardCount']):
        recs.extend(json.loads((ES_PUB / 'p' / f'{i}.json').read_text()))
    if len(recs) != meta['productCount']:
        # still proceed with what we have
        pass
    return recs, shops, meta


def load_crawl_by_path(sid: str) -> dict[str, list]:
    p = CRAWL / f'{sid}.json'
    out = {}
    if not p.exists():
        return out
    try:
        data = json.loads(p.read_text())
    except Exception:
        return out
    for x in data.get('items') or []:
        if not isinstance(x, list) or len(x) < 2:
            continue
        path = x[1] or ''
        if path and path not in out:
            out[path] = x
    return out


def build(built_at: str | None = None) -> dict:
    recs, shops, meta = load_es_records()
    built_at = built_at or meta.get('builtAt') or ''
    # crawl lookup per shop
    crawls = {s['id']: load_crawl_by_path(s['id']) for s in shops}

    plan_cc: list[list[str]] = []
    plan_rg: list[list[str]] = []
    plan_gb: list[float | None] = []
    plan_days: list[int | None] = []
    by_cc: dict[str, list[int]] = defaultdict(list)
    by_rg: dict[str, list[int]] = defaultdict(list)
    other: list[int] = []

    for i, rec in enumerate(recs):
        title, path, img, price, cur, stock, si, node, flags = (list(rec) + [''] * 9)[:9]
        shop = shops[si] if isinstance(si, int) and 0 <= si < len(shops) else None
        cat = tags = ''
        if shop:
            item = crawls.get(shop['id'], {}).get(path or '')
            if item and len(item) > 5:
                cat = item[3] or ''
                tags = item[5] or ''
        cov = parse_coverage(title or '', cat, tags, path or '')
        gb, days = parse_size(title or '')
        plan_cc.append(cov['countries'])
        plan_rg.append(cov['regions'])
        plan_gb.append(gb)
        plan_days.append(days)
        for c in cov['countries']:
            by_cc[c].append(i)
        for r in cov['regions']:
            by_rg[r].append(i)
        if not cov['countries'] and not cov['regions']:
            other.append(i)

    cc_info = {c['code']: c for c in places()['countries']}
    rg_info = {r['id']: r for r in places()['regions']}

    def flag_url(code: str, kind: str) -> str:
        if kind == 'country':
            cl = code.lower()
            return f'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/4x3/{cl}.svg'
        if kind == 'region' and code in ('eu', 'europe'):
            return 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/4x3/eu.svg'
        # globe for global / other regions
        return 'https://cdnjs.cloudflare.com/ajax/libs/twemoji/14.0.2/svg/1f30d.svg'

    places_out = []
    for code, ids in sorted(by_cc.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        info = cc_info.get(code)
        if not info:
            continue
        places_out.append({
            'slug': info['slug'],
            'code': code,
            'kind': 'country',
            'name': info['name'],
            'n': len(ids),
            'ids': ids,
            'flag': flag_url(code, 'country'),
        })
    for rid, ids in sorted(by_rg.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        info = rg_info.get(rid)
        if not info:
            continue
        places_out.append({
            'slug': info['slug'],
            'code': rid,
            'kind': 'region',
            'name': info['name'],
            'n': len(ids),
            'ids': ids,
            'flag': flag_url('EU' if rid in ('eu', 'europe') else 'WW', 'region' if rid in ('eu', 'europe') else 'global'),
        })
    if other:
        places_out.append({
            'slug': 'other',
            'code': 'other',
            'kind': 'other',
            'name': 'Other',
            'n': len(other),
            'ids': other,
            'flag': 'https://cdnjs.cloudflare.com/ajax/libs/twemoji/14.0.2/svg/1f30d.svg',
        })

    # compact plan meta: gb as number or -1 or null; days int or null
    def pack_gb(v):
        if v is None:
            return None
        if v < 0:
            return -1
        # keep 3 decimals max
        return round(v, 3) if v != int(v) else int(v)

    stats = {
        'products': len(recs),
        'mappedCountries': sum(1 for c in plan_cc if c),
        'mappedRegionsOnly': sum(1 for c, r in zip(plan_cc, plan_rg) if not c and r),
        'mappedAny': sum(1 for c, r in zip(plan_cc, plan_rg) if c or r),
        'other': len(other),
        'countryTiles': sum(1 for p in places_out if p['kind'] == 'country'),
        'regionTiles': sum(1 for p in places_out if p['kind'] == 'region'),
    }
    stats['pctMapped'] = round(100.0 * stats['mappedAny'] / stats['products'], 2) if stats['products'] else 0.0
    stats['pctWithCountry'] = round(100.0 * stats['mappedCountries'] / stats['products'], 2) if stats['products'] else 0.0

    out = {
        'builtAt': built_at,
        'stats': stats,
        'places': places_out,
        'gb': [pack_gb(v) for v in plan_gb],
        'days': plan_days,
    }
    return out


def write(data: dict, dest: Path = OUT) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
    return data


def build_and_write(built_at: str | None = None) -> dict:
    data = build(built_at)
    write(data)
    return data


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    data = build_and_write()
    s = data['stats']
    print(json.dumps(s, indent=2))
    # top countries
    countries = [p for p in data['places'] if p['kind'] == 'country']
    print('top countries:', ', '.join(f"{p['name']} {p['n']}" for p in countries[:15]))
    print('regions:', ', '.join(f"{p['name']} {p['n']}" for p in data['places'] if p['kind'] == 'region'))
    other = next((p for p in data['places'] if p['kind'] == 'other'), None)
    print('other:', other['n'] if other else 0)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
