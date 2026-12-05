"""Canonical metric values and metric/imperial bucket assignment for browse facets.

Canonical units: length in metres, weight in grams, volume in millilitres.
Metric buckets are contiguous ranges. Imperial buckets are nearest-centre partitions
around common US sizes (e.g. 1 ft, 3 ft, 6 ft, 10 ft, 15 ft+), so every product with a
canonical value lands in exactly one imperial bucket. Zero AI; deterministic.
"""
from __future__ import annotations
import re

I = re.I
FT = 0.3048

# ---------------------------------------------------------------- bucket definitions
# metric: list of (label, lo_inclusive, hi_exclusive) in canonical units
LENGTH_M = [
    ('Under 0.5 m', 0.0, 0.5),
    ('0.5–1 m', 0.5, 1.0),
    ('1–2 m', 1.0, 2.0),
    ('2–3 m', 2.0, 3.0),
    ('3–5 m', 3.0, 5.0),
    ('5–10 m', 5.0, 10.0),
    ('10–30 m', 10.0, 30.0),
    ('30 m+', 30.0, 1e9),
]
# imperial nearest-centre (label, centre in canonical metres)
LENGTH_I = [
    ('~1 ft', 1 * FT),
    ('~3 ft', 3 * FT),
    ('~6 ft', 6 * FT),
    ('~10 ft', 10 * FT),
    ('~15 ft', 15 * FT),
    ('~25 ft', 25 * FT),
    ('50 ft+', 50 * FT),
]
LENGTH_I_OPEN = True   # last bucket is open-ended ("+")

WEIGHT_G = [
    ('Under 50 g', 0, 50),
    ('50–149 g', 50, 150),
    ('150–299 g', 150, 300),
    ('300–599 g', 300, 600),
    ('600–999 g', 600, 1000),
    ('1–1.9 kg', 1000, 2000),
    ('2–4.9 kg', 2000, 5000),
    ('5 kg+', 5000, 1e9),
]
OZ = 28.3495
LB = 453.592
WEIGHT_I = [
    ('~1 oz', 1 * OZ),
    ('~4 oz', 4 * OZ),
    ('~8 oz', 8 * OZ),
    ('~1 lb', 1 * LB),
    ('~2 lb', 2 * LB),
    ('~5 lb', 5 * LB),
    ('10 lb+', 10 * LB),
]

VOLUME_ML = [
    ('Under 50 ml', 0, 50),
    ('50–99 ml', 50, 100),
    ('100–249 ml', 100, 250),
    ('250–499 ml', 250, 500),
    ('500–999 ml', 500, 1000),
    ('1–1.9 L', 1000, 2000),
    ('2 L+', 2000, 1e9),
]
FLOZ = 29.5735
GAL = 3785.41
VOLUME_I = [
    ('~1 fl oz', 1 * FLOZ),
    ('~4 fl oz', 4 * FLOZ),
    ('~8 fl oz', 8 * FLOZ),
    ('~12 fl oz', 12 * FLOZ),
    ('~16 fl oz', 16 * FLOZ),
    ('~1 qt', 32 * FLOZ),
    ('~½ gal', 64 * FLOZ),
    ('1 gal+', GAL),
]

UNITS = {
    'length': {'m': LENGTH_M, 'i': LENGTH_I, 'canon': 'm'},
    'weight': {'m': WEIGHT_G, 'i': WEIGHT_I, 'canon': 'g'},
    'volume': {'m': VOLUME_ML, 'i': VOLUME_I, 'canon': 'ml'},
}


def metric_bucket(kind: str, x: float):
    for lab, lo, hi in UNITS[kind]['m']:
        if lo <= x < hi:
            return lab
    return None


def imperial_bucket(kind: str, x: float):
    """Nearest centre; ties go to the smaller bucket. Last bucket is open-ended."""
    centres = UNITS[kind]['i']
    best, bd = None, None
    for lab, c in centres:
        d = abs(x - c)
        if bd is None or d < bd - 1e-12:
            best, bd = lab, d
    return best


def imperial_ranges(kind: str):
    """Canonical [lo, hi) range of each imperial bucket (midpoints between centres)."""
    cs = UNITS[kind]['i']
    out = []
    for i, (lab, c) in enumerate(cs):
        lo = 0.0 if i == 0 else (cs[i - 1][1] + c) / 2
        hi = 1e9 if i == len(cs) - 1 else (c + cs[i + 1][1]) / 2
        out.append((lab, lo, hi))
    return out


# ---------------------------------------------------------------- cable length extraction
CABLE_WORD = re.compile(r'\b(?:cables?|kabel|kabelleitung|câble|cavo|cord|cordon|patch\s*cord|lead|leitung)\b', I)
INTERCONNECT_RX = re.compile(r'\bxlr\b.*\b(?:xlr|rca|trs|jack|phono)\b|\b(?:rca|trs)\b.*\b(?:xlr|rca|trs|jack|phono)\b', I)
NOT_INTERCONNECT = re.compile(r'\b(?:adapter|adaptor|connector|plug|socket|mic(?:rophone)?|stage\s*box|snake|panel|wall\s*plate)\b', I)
NOT_CABLE = re.compile(
    r'cable\s+gland|kabelverschraubung|cable\s+(?:tie|clamp|clip|management|organiser|organizer|tray|duct|sleeve)|'
    r'kabelbinder|cable\s+(?:tester|stripper|crimp)|cable\s+holder|\block\b|cable\s+modem', I)

# number + unit. Avoid the "3M" brand: a bare "M" directly after the digits with no space is a brand
# unless followed by end/comma/dash etc. Handle separately.
LEN_RX = re.compile(
    r'(?:(?<![\w.,/×x-])|(?<=[-,])(?=\d+(?:[.,]\d+)?\s*-?\s*(?:M(?![\w])|met(?:er|re)s?\b|cm\b|ft\b|feet\b)))(\d+(?:[.,]\d+)?)\s*-?\s*'
    r'(meters?|metres?|mètres?|metros?|metri|mtr|M|m|'
    r'centimet(?:er|re)s?|cm|millimet(?:er|re)s?|mm|M|'
    r'feet|foot|ft|ft\.|inches|inch|in\.|"|″|zoll)'
    r'(?![\w"″])',
    I,
)
BRAND_3M = re.compile(r'(?<![\w-])3M(?=\s+[A-Z])')   # not a '-3M' length suffix in a model code


def _sku_len_ok(t, n):
    """'-3M' inside a model code is a length when the title states it elsewhere as '3 m' / '3M' after a separator."""
    ns = ('%g' % n)
    return bool(re.search(r'(?<![\w.-])' + re.escape(ns) + r'\s*(?:m|meters?|metres?)\b', t, re.I))

TO_M = {
    'm': 1, 'meter': 1, 'meters': 1, 'metre': 1, 'metres': 1, 'mètre': 1, 'mètres': 1, 'metro': 1, 'metros': 1,
    'metri': 1, 'mtr': 1,
    'cm': 0.01, 'centimeter': 0.01, 'centimeters': 0.01, 'centimetre': 0.01, 'centimetres': 0.01,
    'mm': 0.001, 'millimeter': 0.001, 'millimeters': 0.001, 'millimetre': 0.001, 'millimetres': 0.001,
    'ft': FT, 'ft.': FT, 'feet': FT, 'foot': FT,
    'in': 0.0254, 'in.': 0.0254, 'inch': 0.0254, 'inches': 0.0254, '"': 0.0254, '″': 0.0254, 'zoll': 0.0254,
}


def cable_length_m(title: str):
    """Canonical length in metres for a cable, or None. Title only (slugs lose decimal separators)."""
    t = title or ''
    if not CABLE_WORD.search(t) or NOT_CABLE.search(t):
        return None
    t2 = BRAND_3M.sub(' ', t)
    cands = []
    for m in LEN_RX.finditer(t2):
        num = m.group(1).replace(',', '.')
        try:
            n = float(num)
        except ValueError:
            continue
        unit = m.group(2).lower()
        f = TO_M.get(unit)
        if f is None:
            continue
        # SKU-style "PP6U-3M" / "…-1.5M": capital M glued to digits right after a hyphen is a model code, unless the
        # same length is also written with a space or lowercase ("... 3 m") or the title is a cable with 'cable' near it
        if unit == 'm' and re.search(r'\dM$', m.group(0)) and m.start() > 0 and t2[m.start() - 1] == '-':
            # on a cable, a trailing '-3M' / '-1.5M' model suffix is the stated length (Gembird 'CCBP-HDMI-3M HDMI cable')
            if not _sku_len_ok(t2, n) and not (CABLE_WORD.search(t2) and re.match(r'(?:\s|,|$|\()', t2[m.end():m.end() + 2] or ' ')):
                continue
        # bare capital M glued to digits ("50M", "0.25M"): a length on cables unless it is the 3M brand
        if m.group(2) == 'M' and not re.search(r'\d\s', m.group(0)) and not (n == 3 and BRAND_3M.search(t2[m.start():m.start() + 6] + ' X')):
            if re.match(r'\s+[A-Z][a-z]', t2[m.end():m.end() + 12]) and n == 3:
                continue
        metres = n * f
        # mm/inch on cables is usually a connector/diameter ("3.5mm", "1/4 inch"); skip tiny values
        if unit in ('mm', 'millimeter', 'millimeters', 'millimetre', 'millimetres') and metres < 0.1:
            continue
        if unit in ('in', 'in.', 'inch', 'inches', '"', '″', 'zoll') and metres < 0.1:
            continue
        # context: skip if preceded by a diameter marker
        pre = t2[max(0, m.start() - 12):m.start()].lower()
        if re.search(r'(?:ø|dia|diameter|thick|width|wide)\s*$', pre):
            continue
        if not (0.05 <= metres <= 1000):
            continue
        cands.append((m.start(), metres))
    if not cands:
        return None
    # prefer a stated metric length if both metric and ft are given ("2m/6ft"), else first
    return cands[0][1]


# ---------------------------------------------------------------- connectors / versions / power
CONNECTORS = [
    ('USB-C', r'usb[\s\-]?c\b|type[\s\-]?c\b|usb[\s\-]?type[\s\-]?c\b'),
    ('Lightning', r'\blightning\b(?!\s*(?:strike|bolt|fast))'),
    ('Micro-USB', r'micro[\s\-]?usb'),
    ('USB-A', r'usb[\s\-]?a\b|type[\s\-]?a\b'),
    ('HDMI', r'\bhdmi\b'),
    ('DisplayPort', r'display\s?port|\bmini[\s\-]?dp\b'),
]
CONN_C = [(lab, re.compile(p, I)) for lab, p in CONNECTORS]
USB_VER = re.compile(r'\busb\s*(\d(?:\.\d)?)\s*(?:gen\s*(\d)(?:\s*x\s*\d)?)?\b', I)
HDMI_VER = re.compile(r'\bhdmi\s*(?:v)?\s*(1\.[0-4]|2\.[01])\b', I)
DP_VER = re.compile(r'\b(?:display\s?port|dp)\s*(?:v)?\s*(1\.[1-4]|2\.[01])\b', I)
PORTS = re.compile(r'\b(\d{1,2})\s*(?:x\s*)?(?:ports?|port\b|-port)|\b(\d)\s*x\s*usb', I)
MAH = re.compile(r'(?<![\w.])(\d{1,3}(?:[.,\s]?\d{3})+|\d{3,6})\s*m\s?ah\b', I)
WATTS = re.compile(r'(?<![\w.\-])(\d{1,4}(?:[.,]\d)?)\s*(?:w|watt|watts)\b(?!\s*h)', I)
# Power facet is for chargers / power banks / adapters: not UPS units and not model codes like "HDMA-300W".
NOT_CHARGER = re.compile(r'\bups\b|uninterruptible|\bpower\s+station\b', I)


def connectors(text: str):
    return [lab for lab, rx in CONN_C if rx.search(text or '')]


def usb_version(text: str):
    m = USB_VER.search(text or '')
    if not m:
        return []
    v = m.group(1)
    gen = m.group(2)
    if v.startswith('2'):
        return ['USB 2.0']
    if v.startswith('4'):
        return ['USB4']
    if v.startswith('3'):
        if gen == '2' or v in ('3.1', '3.2') and gen == '2':
            return ['USB 3.2 Gen 2']
        return ['USB 3.x']
    return []


def hdmi_version(text: str):
    m = HDMI_VER.search(text or '')
    if not m:
        return []
    v = m.group(1)
    if v.startswith('1.'):
        return ['HDMI 1.4'] if v == '1.4' else ['HDMI 1.x']
    return ['HDMI ' + v]


def dp_version(text: str):
    m = DP_VER.search(text or '')
    return ['DisplayPort ' + m.group(1)] if m else []


def watts(text: str):
    out = []
    if NOT_CHARGER.search(text or ''):
        return None
    for m in WATTS.finditer(text or ''):
        try:
            w = float(m.group(1).replace(',', '.'))
        except ValueError:
            continue
        if 1 <= w <= 5000:
            out.append(w)
    return max(out) if out else None


def watt_bucket(w):
    if w is None:
        return []
    if w < 10: return ['Under 10 W']
    if w < 20: return ['10–19 W']
    if w < 30: return ['20–29 W']
    if w < 45: return ['30–44 W']
    if w < 65: return ['45–64 W']
    if w < 100: return ['65–99 W']
    if w < 150: return ['100–149 W']
    if w < 250: return ['150–249 W']
    return ['250 W+']


def mah(text: str):
    m = MAH.search(text or '')
    if not m:
        return None
    try:
        v = int(re.sub(r'[.,\s]', '', m.group(1)))
    except ValueError:
        return None
    return v if 100 <= v <= 500000 else None


def mah_bucket(v):
    if v is None:
        return []
    if v < 5000: return ['Under 5,000 mAh']
    if v < 10000: return ['5,000–9,999 mAh']
    if v < 20000: return ['10,000–19,999 mAh']
    if v < 30000: return ['20,000–29,999 mAh']
    return ['30,000 mAh+']


def ports(text: str):
    m = PORTS.search(text or '')
    if not m:
        return []
    n = int(m.group(1) or m.group(2))
    if 1 <= n <= 12:
        return [f'{n} port' + ('s' if n > 1 else '')]
    return []


BATT = [
    ('AA', r'(?<![a-z])aa(?![a-z])'),
    ('AAA', r'(?<![a-z])aaa(?![a-z])|\blr03\b'),
    ('CR2032', r'\bcr\s?2032\b'),
    ('CR2025', r'\bcr\s?2025\b'),
    ('CR1632', r'\bcr\s?1632\b'),
    ('18650', r'\b18650\b'),
    ('21700', r'\b21700\b'),
    ('9V', r'\b9\s?v\s+batter'),
    ('LiFePO4', r'lifepo4|li-?fe-?po-?4'),
    ('Li-ion', r'li[\s\-]?ion|lithium[\s\-]?ion'),
    ('Li-Po', r'li[\s\-]?po\b|lithium[\s\-]?polymer'),
    ('NiMH', r'\bnimh\b'),
    ('Alkaline', r'alkaline|alkalisch'),
]
BATT_C = [(lab, re.compile(p, I)) for lab, p in BATT]


def battery_type(text: str):
    out = [lab for lab, rx in BATT_C if rx.search(text or '')]
    # "AA" inside "AAA" — AAA pattern is separate; drop AA if only matched as part of AAA
    if 'AA' in out and 'AAA' in out and not re.search(r'(?<![a-z])aa(?![a-z])', re.sub(r'(?<![a-z])aaa(?![a-z])', ' ', text or '', flags=I)):
        out.remove('AA')
    # chemistry vs size: keep both (multi)
    return out


WHEEL = re.compile(r'(?<![\w.,/])(12|14|16|18|20|24|26|27[.,]5|28|29)\s*(?:"|″|\'\'|inch\b|zoll\b|-inch\b)', I)
WHEEL_CTX = re.compile(r'\b(?:bike|bicycle|fahrrad|rower|velo|mtb|e-?bike|wheel|wheels|tyre|tire|tube|reifen)\b', I)
NOT_WHEEL = re.compile(r'record|vinyl|jukebox|\blp\b|mini\s+tool|\d+\s*in\s*1', I)


def wheel_size(text: str):
    t = text or ''
    if not WHEEL_CTX.search(t) or NOT_WHEEL.search(t):
        return []
    m = WHEEL.search(t)
    if not m:
        return []
    v = m.group(1).replace(',', '.')
    return [v + '"']


RAM_DDR = re.compile(r'\b(lp)?ddr\s?([2345])l?\b', I)


def ddr_type(text: str):
    m = RAM_DDR.search(text or '')
    if not m:
        return []
    return [('LPDDR' if m.group(1) else 'DDR') + m.group(2)]


# ---------------------------------------------------------------- canonical weight / volume
_WGT = re.compile(r'(?<![\w.,])(?<!\d\s)(\d+(?:[.,]\d+)?)\s*(kg|kilograms?|g|gr|grams?|oz|ounces?|lbs?|pounds?)\b', I)
_WGT_SKIP = re.compile(r'\b(?:gold|silver|platinum|bullion|coin|bar|bars|ingot|krugerrand|maple|britannia)\b', I)
TROY_OZ = 31.1035


def weight_g(text: str, leaf: str = ''):
    t = text or ''
    if leaf.startswith('jewelry/bullion') or _WGT_SKIP.search(t):
        return None
    for m in _WGT.finditer(t):
        n = float(m.group(1).replace(',', '.'))
        u = m.group(2).lower()
        if u.startswith('kg') or u.startswith('kilo'):
            g = n * 1000
        elif u in ('oz', 'ounce', 'ounces'):
            g = n * OZ
        elif u.startswith('lb') or u.startswith('pound'):
            g = n * LB
        else:
            g = n
        if 1 <= g <= 200000:
            return g
    return None


_VOL = re.compile(r'(?<![\w.,])(?<!\d\s)(\d+(?:[.,]\d+)?)\s*(ml|millilit(?:er|re)s?|cl|l|ltr|litres?|liters?|fl\.?\s*oz|gal|gallons?)\b', I)


def volume_ml(text: str):
    for m in _VOL.finditer(text or ''):
        n = float(m.group(1).replace(',', '.'))
        u = re.sub(r'[\s.]', '', m.group(2).lower())
        if u == 'cl':
            ml = n * 10
        elif u in ('l', 'ltr') or u.startswith('lit'):
            ml = n * 1000
        elif u == 'floz':
            ml = n * FLOZ
        elif u.startswith('gal'):
            ml = n * GAL
        else:
            ml = n
        if 1 <= ml <= 1000000:
            return ml
    return None


_OPT_METRIC = re.compile(r'(?<![\w.,/])(\d*[.,]?\d+)\s*(m|meters?|metres?|cm|mm)\b', I)
_OPT_IMP = re.compile(r'(?<![\w.,/])(\d*[.,]?\d+)\s*(ft|feet|foot|\')(?![a-z])', I)
_OPT_IMP_FI = re.compile(r'(\d+)\s*\'\s*(\d+(?:\.\d+)?)\s*(?:"|\u2033|\u201d)', I)
_NOT_LEN_CTX = re.compile(r'\b(?:rack|panel|organi[sz]er|management|case|chassis|belt|coaxial|rg6|gauge|wide|width|diameter|thick|jack|plug)\b', I)


def option_lengths_m(option_values, title=''):
    """Lengths in metres stated by variant option values ('0.5 m', '1 m', '1 meter', '100cm', '2\' 5" (.75m)').
    Metric reading preferred when both are given. Only called for cables (caller checks the title)."""
    out = []
    for v in option_values or []:
        s = str(v)
        if _NOT_LEN_CTX.search(s):
            continue
        x = None
        m = _OPT_METRIC.search(s)
        if m:
            n = float(m.group(1).replace(',', '.')) if m.group(1) not in ('.', ',') else None
            u = m.group(2).lower()
            f = 1.0 if u in ('m',) or u.startswith('met') else 0.01 if u == 'cm' else 0.001
            if n is not None:
                x = n * f
            if u == 'mm' and x is not None and x < 0.05:
                x = None   # connector / conductor diameter
        else:
            fi = _OPT_IMP_FI.search(s)
            if fi:
                x = (int(fi.group(1)) + float(fi.group(2)) / 12) * FT
            else:
                mi = _OPT_IMP.search(s)
                if mi and mi.group(1) not in ('.', ','):
                    x = float(mi.group(1).replace(',', '.')) * FT
        if x is not None and 0.05 <= x <= 1000:
            if not any(abs(x - y) < 1e-6 for y in out):
                out.append(x)
    return out


def cable_lengths_m(title, option_values=None, extra_titles=()):
    """All stated cable lengths (metres): title (+ other titles) and variant option values. [] if none."""
    t = title or ''
    allt = ' | '.join([t] + [x for x in extra_titles if x])
    # audio interconnects named by their connectors ('1.5m Roland XLR (F) - RCA Phono') are cables when a length is stated
    interconnect = bool(INTERCONNECT_RX.search(t)) and not NOT_INTERCONNECT.search(t)
    if not (CABLE_WORD.search(allt) or interconnect) or NOT_CABLE.search(t):
        return []
    out = []
    for tt in [t] + [x for x in extra_titles if x and x != t]:
        x = cable_length_m(tt if CABLE_WORD.search(tt) else tt + ' cable')
        if x is not None and not any(abs(x - y) < 1e-6 for y in out):
            out.append(x)
            break   # title length: one value
    for x in option_lengths_m(option_values, t):
        if not any(abs(x - y) < 1e-6 for y in out):
            out.append(x)
    return out
