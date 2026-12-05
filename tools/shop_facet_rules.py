"""Shop-page facet extractors for bullion / precious metals and eSIM plans (zero AI, deterministic).

Only values stated in the product title or the shop-assigned product categories/tags are used.
"""
import re, os, json
I = re.I
TROY = 31.1034768
METALS = [('Gold', r'gold'), ('Silver', r'silver'), ('Platinum', r'platinum'), ('Palladium', r'palladium')]
_METAL = [(lab, re.compile(r'\b' + p + r'\b', I)) for lab, p in METALS]
# "rose gold", "white gold" are still gold metal; "gold plated" is not bullion metal statement? keep.
_NOT_METAL = re.compile(r'\bgold\s*(?:en)?\s*(?:plated|colou?red|tone)\b|\bgolden\b', I)

def metals(text):
    t = _NOT_METAL.sub(' ', text)
    return [lab for lab, rx in _METAL if rx.search(t)]

_GRAN = re.compile(r'\b(?:granules?|casting\s+grains?)\b', I)
_BAR = re.compile(r'\b(?:bars?|ingots?)\b', I)
_ROUND = re.compile(r'\bround\b', I)
_COIN = re.compile(r'\b(?:coins?|sovereigns?|krugerrands?|ducats?|maple\s+leaf|britannia|philharmoni\w*|kangaroo|koala|panda|eagle|libertad)\b', I)
_JEW = re.compile(r'\b(?:pendants?|earrings?|rings?|necklaces?|bracelets?|jewel+ery|jewel+ry|bails?|settings?|studs?|charms?)\b', I)

def forms(title, tags=''):
    t = title
    out = []
    if _GRAN.search(t) or _GRAN.search(tags): out.append('Granules')
    bar = bool(_BAR.search(t))
    rnd = bool(_ROUND.search(t)) and not re.search(r'\bround\s+(?:bar|brilliant|cut|diamonds?)\b', t, I)
    coin = bool(_COIN.search(t))
    jew = bool(_JEW.search(t))
    if bar: out.append('Bar')
    if rnd and not bar: out.append('Round')
    if coin and not bar and not rnd: out.append('Coin')
    if jew and not bar: out.append('Jewellery')
    if not out and tags:
        for lab, w in (('Coin', 'coin'), ('Bar', 'bar'), ('Round', 'round'), ('Granules', 'granule')):
            if re.search(r'\b' + w + r's?\b', tags, I):
                out.append(lab); break
    return out

_NUM = r'(\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?)'
_BW = re.compile(r'(?<![\w.,/])' + _NUM + r'\s*-?\s*(kg|kilograms?|kilos?|g|grams?|gramm|oz|ounces?|ozt|tola)\b(?!\s*(?:gold|silver)?\s*(?:plated))', I)

def _num(s):
    s = s.replace(',', '.').replace(' ', '')
    if '/' in s:
        a, b = s.split('/')
        return float(a) / float(b)
    return float(s)

def bullion_weight_g(text):
    """Canonical grams; oz = troy ounce. Returns None if absent or ambiguous (several different weights)."""
    vals = set()
    for m in _BW.finditer(text):
        try:
            n = _num(m.group(1))
        except Exception:
            continue
        u = m.group(2).lower()
        if u.startswith('k'): g = n * 1000
        elif u in ('oz', 'ounce', 'ounces', 'ozt'): g = n * TROY
        elif u == 'tola': g = n * 11.6638
        else: g = n
        if 0.05 <= g <= 200000:
            vals.add(round(g, 4))
    if len(vals) == 1:
        return vals.pop()
    return None

_KARAT = re.compile(r'\b(9|10|14|18|21|22|24)\s*(?:k|kt|karat|carat|ct)\b(?!\s*(?:gold\s*)?(?:plated|filled))', I)
_FINE = re.compile(r'(?<![\d.,/])(9999|999\.9|999|995(?:\.0)?|99\.99|99\.9|99\.5|916(?:\.0)?|925)(?![\d])', I)
PURITY_ORDER = ['999.9', '999', '24K', '995', '22K / 916', '925', '21K', '18K', '14K', '10K', '9K']
def purity(text):
    ks = {m.group(1) for m in _KARAT.finditer(text)}
    fs = {m.group(1) for m in _FINE.finditer(text)}
    out = []
    if fs & {'9999', '999.9', '99.99'}: out.append('999.9')
    if fs & {'999', '99.9'}: out.append('999')
    if '24' in ks: out.append('24K')
    if fs & {'995', '995.0', '99.5'}: out.append('995')
    if '22' in ks or fs & {'916', '916.0'}: out.append('22K / 916')
    if '925' in fs: out.append('925')
    for k in ('21', '18', '14', '10', '9'):
        if k in ks: out.append(k + 'K')
    return out

_YEAR = re.compile(r'(?<![\d/.,-])(1[6-9]\d\d|20[0-2]\d)(?![\d/.,-])')
_NOT_YEAR_AFTER = re.compile(r'^\s*(?:g|gram|grams|kg|oz|mm|cm|pcs|x|k|%|ml|l)\b', I)
def years(text):
    out = []
    for m in _YEAR.finditer(text):
        if _NOT_YEAR_AFTER.search(text[m.end():m.end() + 8]):
            continue
        y = m.group(1)
        if y not in out: out.append(y)
    return out

MINTS = [
    ('Nadir Metal Refinery', r'\bnadir\b'),
    ('Turkish State Mint (Darphane)', r'\b(?:darphane|turkish\s+state\s+mint|turkiye\s+state\s+mint|türkiye\s+state\s+mint)\b'),
    ('PAMP Suisse', r'\bpamp\b'),
    ('Argor-Heraeus', r'\bargor\b'),
    ('Heraeus', r'(?<!argor-)(?<!argor )\bheraeus\b'),
    ('Valcambi', r'\bvalcambi\b'),
    ('Perth Mint', r'\bperth\s+mint\b'),
    ('Royal Canadian Mint', r'\b(?:royal\s+canadian\s+mint|\(rcm\)|rcm)\b'),
    ('US Mint', r'\b(?:u\.?s\.?\s+mint|united\s+states\s+mint)\b'),
    ('The Royal Mint', r'\broyal\s+mint\b(?!\s*canadian)'),
    ('Austrian Mint', r'\b(?:austrian\s+mint|münze\s+österreich|munze\s+osterreich|muenze\s+oesterreich)\b'),
    ('C. Hafner', r'\bc\.?\s*hafner\b'),
    ('Metalor', r'\bmetalor\b'),
    ('Umicore', r'\bumicore\b'),
    ('Geiger Edelmetalle', r'\bgeiger\b'),
    ('Sunshine Mint', r'\bsunshine\s+mint(?:ing)?\b'),
    ('South African Mint (Rand Refinery)', r'\b(?:south\s+african\s+mint|rand\s+refinery)\b'),
    ('Credit Suisse', r'\bcredit\s+suisse\b'),
    ('Scottsdale Mint', r'\bscottsdale\b'),
    ('Asahi', r'\basahi\b'),
    ('Engelhard', r'\bengelhard\b'),
    ('China Mint', r'\bchina\s+mint\b'),
    ('Austrian Mint', r'\b'),
]
MINTS = [m for m in MINTS if m[1] != r'\b']
_MINTS = [(lab, re.compile(p, I)) for lab, p in MINTS]
def mints(text):
    out = []
    for lab, rx in _MINTS:
        if rx.search(text) and lab not in out:
            out.append(lab)
    if 'Turkish State Mint (Darphane)' not in out and re.search(r'\bturkish\s+mint\b', text, I):
        out.append('Turkish State Mint (Darphane)')
    return out

# ---------------------------------------------------------------- bullion weight buckets (nearest centre)
BW_M = [('0.5 g', 0.5), ('1 g', 1), ('2 g', 2), ('2.5 g', 2.5), ('5 g', 5), ('10 g', 10), ('20 g', 20), ('31.1 g', TROY),
        ('50 g', 50), ('100 g', 100), ('250 g', 250), ('500 g', 500), ('1 kg', 1000), ('5 kg', 5000), ('10 kg+', 10000)]
BW_I = [('1/20 oz', TROY / 20), ('1/10 oz', TROY / 10), ('1/4 oz', TROY / 4), ('1/2 oz', TROY / 2), ('1 oz', TROY),
        ('2 oz', 2 * TROY), ('5 oz', 5 * TROY), ('10 oz', 10 * TROY), ('1 kg', 1000), ('100 oz', 100 * TROY), ('10 kg', 10000)]

def nearest(buckets, x):
    best, bd = None, None
    for i, (lab, c) in enumerate(buckets):
        d = abs(x - c)
        if bd is None or d < bd - 1e-9:
            best, bd = i, d
    return best

# ---------------------------------------------------------------- eSIM plans
_ESIM = re.compile(r'\be-?sim\b', I)
_DATA = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)\s*(gb|mb)\b', I)
_UNL = re.compile(r'\bunlimited\b', I)
_DAYS = re.compile(r'(?<![\w.])(\d+)\s*-?\s*(day|days|d|jour|jours|tage)\b', I)
ESIM_REGIONS = [
    'Middle East and North Africa', 'Middle East', 'North Africa', 'Europe', 'Asia', 'Africa', 'North America', 'South America',
    'Latin America', 'Caribbean', 'Oceania', 'Balkans', 'Global', 'Worldwide', 'Central America', 'Southeast Asia', 'Central Asia',
]
def _fmt_num(x):
    return str(int(x)) if float(x).is_integer() else str(x)
def esim_data(title):
    t = title or ''
    vals = set()
    for m in _DATA.finditer(t):
        n = float(m.group(1)); u = m.group(2).upper()
        gb = n / 1024 if u == 'MB' else n
        vals.add(round(gb, 3))
    if len(vals) == 1:
        gb = vals.pop()
        return [(_fmt_num(gb) + ' GB') if gb >= 1 else (_fmt_num(gb * 1024) + ' MB')]
    if not vals and _UNL.search(t):
        return ['Unlimited']
    return []

def esim_days(title):
    vals = {int(m.group(1)) for m in _DAYS.finditer(title or '')}
    if len(vals) == 1:
        d = vals.pop()
        if 1 <= d <= 365:
            return [f'{d} day' if d == 1 else f'{d} days']
    return []

_COUNTRY_RX = None
def _country_rx():
    global _COUNTRY_RX
    if _COUNTRY_RX is None:
        names = []
        try:
            c = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'app', 'data', 'countries-all.json')))
            names = [x['name'] for x in c if isinstance(x, dict) and x.get('name')]
        except Exception:
            names = []
        alias = {'USA': 'United States', 'United States of America': 'United States', 'UK': 'United Kingdom', 'UAE': 'United Arab Emirates',
                 'Czech Republic': 'Czechia', 'Türkiye': 'Turkey', 'Turkiye': 'Turkey', 'Holland': 'Netherlands'}
        canon = {}
        for n in names:
            canon[n.lower()] = alias.get(n, n)
        for a, b in alias.items():
            canon[a.lower()] = b
        for r in ESIM_REGIONS:
            canon.setdefault(r.lower(), r)
        keys = sorted(canon, key=len, reverse=True)
        rx = re.compile(r'(?<![\w])(' + '|'.join(re.escape(k) for k in keys) + r')(?![\w])', I) if keys else None
        _COUNTRY_RX = (rx, canon)
    return _COUNTRY_RX

def esim_country(title):
    rx, canon = _country_rx()
    if not rx:
        return []
    found = []
    spans = []
    for m in rx.finditer(title or ''):
        if any(a <= m.start() < b for a, b in spans):
            continue
        spans.append((m.start(), m.end()))
        v = canon[m.group(1).lower()]
        if v not in found:
            found.append(v)
    return found
