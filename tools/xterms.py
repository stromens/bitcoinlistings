"""Index-time multilingual + spec terms for the product search (zero AI, deterministic). Mirrors app/lib/search/xterms.ts.
 - '~<english>' for a title word that is a known foreign form of an allow-listed product noun (schroeven -> ~screw), or
   whose compound head is one (houtschroeven -> schroeven + ~screw). Data: app/lib/search/xterms.json (tools/build_xterms.py).
 - spec tokens: '4,0 x 60mm' -> 4x60mm 4x60 4mm 60mm; '6 cm' -> 6cm 60mm; '100 W' -> 100w; '27"' -> 27in; '1 kg' -> 1kg 1000g
 - joined model codes: 'WH-1000XM5' -> wh1000xm5, 'RTX 4090' -> rtx4090"""
import json, os, re, unicodedata
_HERE = os.path.dirname(os.path.abspath(__file__))
_P = os.path.join(os.path.dirname(_HERE), 'app', 'lib', 'search', 'xterms.json')
try:
    _D = json.load(open(os.environ.get('XT_JSON') or _P, encoding='utf8'))
except FileNotFoundError:   # map not shipped yet: no concept terms (spec + model terms still work)
    _D = {'m': {}, 'h': []}
FORM2C = {}
for c, fs in _D['m'].items():
    for f in fs: FORM2C[f] = c
CONCEPTS = set(_D['m'])
HEADS = set(_D.get('h', ()))
COMP = _D.get('c', {})   # compound seen in titles -> its head form ('waldhonig' -> 'honig'), checked at build time
_UNIT = {'mm': 'mm', 'cm': 'cm', 'm': 'm', 'meter': 'm', 'meters': 'm', 'metre': 'm', 'metres': 'm', 'ft': 'ft', 'foot': 'ft', 'feet': 'ft',
         'in': 'in', 'inch': 'in', 'inches': 'in', 'zoll': 'in', '"': 'in', '\u201d': 'in', '\u2033': 'in',
         'w': 'w', 'watt': 'w', 'watts': 'w', 'wp': 'w', 'kw': 'kw', 'v': 'v', 'volt': 'v', 'ah': 'ah', 'mah': 'mah', 'wh': 'wh', 'kwh': 'kwh',
         'gb': 'gb', 'tb': 'tb', 'mb': 'mb', 'ml': 'ml', 'cl': 'cl', 'l': 'l', 'ltr': 'l', 'liter': 'l', 'litre': 'l', 'liters': 'l', 'litres': 'l', 'litro': 'l', 'litros': 'l',
         'g': 'g', 'gr': 'g', 'gram': 'g', 'grams': 'g', 'gramm': 'g', 'gramos': 'g', 'grammi': 'g', 'kg': 'kg', 'kilo': 'kg', 'kilogram': 'kg', 'kilos': 'kg', 'oz': 'oz', 'lb': 'lb', 'lbs': 'lb'}
_UNITS_RE = '|'.join(sorted((re.escape(u) for u in _UNIT), key=len, reverse=True))
_NUM = r'(\d+(?:[.,]\d+)?)'
_DIM = re.compile(r'(?<![\w.,])' + _NUM + r'\s*(' + _UNITS_RE + r')?\s*[x\u00d7*]\s*' + _NUM + r'\s*(' + _UNITS_RE + r')?(?![a-z0-9])')
_RANGE = re.compile(r'(?<![\w.,])' + _NUM + r'\s*-\s*' + _NUM + r'\s*(' + _UNITS_RE + r')(?![a-z0-9])')
_ONE = re.compile(r'(?<![\w.,])' + _NUM + r'\s*-?\s*(' + _UNITS_RE + r')(?![a-z0-9])(?!(?<=in)\s*-?\s*\d)')   # not '7 in 1'
_LEN = {'mm': 1, 'cm': 10, 'm': 1000, 'ft': 304.8}
_MASS = {'g': 1, 'kg': 1000}
_VOL = {'ml': 1, 'cl': 10, 'l': 1000}

def _fold(s):
    s = unicodedata.normalize('NFKD', (s or '').lower())
    return ''.join(ch for ch in s if not unicodedata.combining(ch))

def _num(s, unit=''):
    s = s.replace(',', '.')
    if unit in ('mah', 'g', 'ml') and re.fullmatch(r'\d{1,3}\.\d{3}', s): s = s.replace('.', '')   # 20.000 mAh
    if '.' in s: s = s.rstrip('0').rstrip('.')
    return s

def _fmt(x):
    s = ('%.3f' % x).rstrip('0').rstrip('.')
    return s.replace('.', 'p')

def _conv(n, u):
    """same quantity in the related units: 6cm -> 60mm, 1.5m -> 150cm 1500mm, 1kg -> 1000g"""
    out = set()
    try: x = float(n)
    except ValueError: return out
    for tab in (_LEN, _MASS, _VOL):
        if u in tab:
            base = x * tab[u]
            for u2, f in tab.items():
                v = base / f
                if u2 != u and 0.01 <= v < 100000 and abs(v * 1000 - round(v * 1000)) < 1e-6: out.add(_fmt(v) + u2)
    return out

def spec_terms(raw):
    """extra index tokens for sizes / dimensions in a title"""
    t = _fold(raw)
    out = set()
    for m in _DIM.finditer(t):
        u = _UNIT.get(m.group(2) or m.group(4) or '', '')
        a, b = _num(m.group(1), u).replace('.', 'p'), _num(m.group(3), u).replace('.', 'p')
        out.add(f'{a}x{b}')
        if u:
            out.add(f'{a}x{b}{u}'); out.add(a + u); out.add(b + u)
            out |= _conv(_num(m.group(1), u), u) | _conv(_num(m.group(3), u), u)
    for m in _RANGE.finditer(t):      # '150-175 cm' -> 150cm 175cm (and conversions)
        u = _UNIT[m.group(3)]
        for g in (1, 2):
            n = _num(m.group(g), u); out.add(n.replace('.', 'p') + u); out |= _conv(n, u)
    for m in _ONE.finditer(t):
        u = _UNIT[m.group(2)]
        if u == 'm' and m.group(2) == 'm' and not re.search(r'\d\s*m(?![a-z0-9])', m.group(0)): continue
        n = _num(m.group(1), u)
        out.add(n.replace('.', 'p') + u)
        out |= _conv(n, u)
    return out

def spec_query(q):
    """rewrite sizes in a query to the same compact tokens: '4,0 x 60 mm' -> '4x60mm', '100 W' -> '100w', '4.5 mm' -> '4p5mm'"""
    t = _fold(q)
    def dim(m):
        u = _UNIT.get(m.group(2) or m.group(4) or '', '')
        return f" {_num(m.group(1), u).replace('.', 'p')}x{_num(m.group(3), u).replace('.', 'p')}{u} "
    t = _DIM.sub(dim, t)
    t = _ONE.sub(lambda m: f" {_num(m.group(1), _UNIT[m.group(2)]).replace('.', 'p')}{_UNIT[m.group(2)]} ", t)
    return re.sub(r'\s+', ' ', t).strip()

_LET = re.compile(r'^[a-z]{1,4}$')
_DIGSTART = re.compile(r'^\d[a-z0-9]{0,7}$')
_NOJOIN = {'x', 'size', 'maat', 'gr', 'nr', 'no', 'pack', 'set', 'pcs', 'stuk', 'st', 'per', 'for', 'and', 'with', 'met', 'mit', 'de', 'la', 'le', 'el', 'en', 'in', 'of', 'the', 'to', 'cm', 'mm', 'kg', 'ml', 'g', 'l', 'm', 'w', 'v'}
def join_terms(toks):
    """model codes written with or without a space/hyphen: 'wh' '1000xm5' -> wh1000xm5, 'rtx' '4090' -> rtx4090,
    'wh' '1000' 'xm5' -> wh1000xm5 (letters 1-4 + a part that starts with a digit)"""
    out = set()
    for i in range(len(toks) - 1):
        a, b = toks[i], toks[i + 1]
        if a in _NOJOIN or b in _NOJOIN or not _LET.match(a) or not _DIGSTART.match(b): continue
        if len(b) == 1 and len(a) > 2: continue   # 'ps 5' -> ps5, but not 'hub 7'
        out.add(a + b)
        pass
    for i in range(len(toks) - 1):
        a, b = toks[i], toks[i + 1]
        # '1000' 'xm5' -> 1000xm5 (so 'WH 1000 XM5' also matches a query 'wh-1000xm5')
        if a.isdigit() and len(a) <= 5 and re.match(r'^[a-z]{1,3}\d{1,2}$', b) and b not in _NOJOIN: out.add(a + b)
    for i in range(len(toks) - 2):
        a, b = toks[i], toks[i + 1]
        if a in _NOJOIN or not _LET.match(a): continue
        if b.isdigit() and re.match(r'^[a-z]{1,3}\d{0,2}$', toks[i + 2]) and toks[i + 2] not in _NOJOIN:
            out.add(a + b + toks[i + 2])
    return out

_SPLIT = re.compile(r'^([a-z]{1,4})(\d[a-z0-9]{0,7})$')
def split_terms(toks):
    """'rtx4070' -> rtx 4070 (+ bigram), 'wh1000xm5' -> wh 1000xm5: a title written joined matches a query with a space"""
    out = set()
    for t in toks:
        m = _SPLIT.match(t)
        if m and m.group(1) not in _NOJOIN and not re.fullmatch(r'\d+(mm|cm|m|in|w|kw|v|ah|mah|wh|kwh|gb|tb|mb|ml|cl|l|g|kg|oz|lb|p|k|d|x\d+)', m.group(2)):
            out.add(m.group(1)); out.add(m.group(2)); out.add(m.group(1) + ' ' + m.group(2))
    return out

def _old_join_terms(toks):
    """'wh' '1000xm5' -> 'wh1000xm5'; 'rtx' '4090' -> 'rtx4090' (adjacent short parts, letters + digits)"""
    out = set()
    n = len(toks)
    for i in range(n):
        for k in (2, 3):
            if i + k > n: break
            parts = toks[i:i + k]
            if not all(_ALNUM.match(p) and len(p) <= 8 for p in parts): break
            j = ''.join(parts)
            if 3 <= len(j) <= 14 and re.search(r'\d', j) and re.search(r'[a-z]', j) and not all(p.isdigit() for p in parts[1:]) or (
                    3 <= len(j) <= 14 and re.search(r'[a-z]', parts[0]) and parts[-1].isdigit() and len(parts[-1]) <= 5 and len(parts[0]) <= 6):
                out.add(j)
    return out

def head_of(tok):
    """compound head: 'waldhonig' -> 'honig' (from the build-time compound list); '' if none"""
    return COMP.get(tok, '')

def _tilde(c):
    # multi-word concepts: each word (so 'olive' + 'tree' queries match) and the phrase ('~olive oil', one concept)
    return {'~' + w for w in c.split(' ')} | ({'~' + c} if ' ' in c else set())

def concept_terms(toks):
    out = set()
    for t in toks:
        c = FORM2C.get(t)
        if c: out |= _tilde(c); continue
        h = head_of(t)
        if h:   # compound: only the ~concept, so 'Sportsokken' ranks as a translation below a title that says 'sokken'
            out |= _tilde(FORM2C[h])
    return out

def index_terms(title, toks):
    """all extra inverted-index terms for one title (toks = tokens(title))"""
    return concept_terms(toks) | spec_terms(title) | join_terms(toks) | split_terms(toks)
