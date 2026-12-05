"""Deterministic facet extraction for /admin/browse (zero AI).

Every facet value comes from text the shop itself wrote: the product title, the product
path (slug), the shop's brand/type field and the shop's tags. Nothing is inferred from a
model or a spec sheet: when a value is not stated the item simply has no value for that
facet. Multi-value facets (a product offered in S, M and L) keep every stated value.
"""
import re, unicodedata, html

def _norm(s):
    if not s:
        return ''
    s = html.unescape(s)
    s = s.replace('\u2033', '"').replace('\u201d', '"').replace('\u201c', '"').replace('\u2032', "'").replace('\u2019', "'")
    s = s.replace('\u00d7', 'x').replace('\u2013', '-').replace('\u2014', '-')
    return s

def _slug_text(path):
    if not path:
        return ''
    p = path.split('?')[0].split('#')[0]
    p = re.sub(r'\.(html?|php|aspx?)$', '', p)
    p = p.replace('/', ' ').replace('_', ' ').replace('-', ' ')
    return p

I = re.I

# ---------------------------------------------------------------- generic helpers
def _uniq(seq):
    out = []
    for x in seq:
        if x is not None and x not in out:
            out.append(x)
    return out

# ---------------------------------------------------------------- CPU
CPU_PATTERNS = [
    # (regex, brand, series-template)
    (r'\b(?:amd\s+)?ryzen\s+threadripper(?:\s+pro)?\s*(\d{4}\w*)?', 'AMD', 'Ryzen Threadripper'),
    (r'\b(?:amd\s+)?ryzen\s*[™®]?\s*(?:ai\s+)?([3579])\b', 'AMD', 'Ryzen {0}'),
    (r'\b(?:amd\s+)?ryzen\s+ai\b', 'AMD', 'Ryzen AI'),
    (r'\bamd\s+epyc\b|\bepyc\s+\d{4}', 'AMD', 'EPYC'),
    (r'\b(?:amd\s+)?athlon\b', 'AMD', 'Athlon'),
    (r'\b(?:intel\s+)?core\s+ultra\s*x?([3579])\b', 'Intel', 'Core Ultra {0}'),
    # 'Ultra 7 268V', 'Intel Ultra 7', 'Core Ultra X7 368H': Intel Core Ultra model numbers are 3 digits (+ suffix)
    (r'(?<!book\s)(?<!galaxy\s)\b(?:intel\s+)?ultra\s*x?([3579])\s+(?:\d{3}[a-z]{0,2}\b|(?=-|\||$))', 'Intel', 'Core Ultra {0}'),
    (r'\b(?:intel\s+)?core\s*i([3579])\b', 'Intel', 'Core i{0}'),
    # shorthand: 'i7-1265u', 'i5 6th Gen', '10875H-INTEL-CORE-I7'
    (r'\b(?:intel[\s-]*)?core[\s-]+i[3579]\b|(?<![a-z0-9])i[3579](?=[\s-]?\d{3,5}\w*\b|\s+\d{1,2}(?:st|nd|rd|th)\s+gen\b)', 'Intel', 'Core i'),
    (r'\bamd\s+ryzen\b', 'AMD', 'Ryzen'),
    (r'\bamd\s+a(?:4|6|8|9|10|12)(?:[\s-]\d{4}\w*)?\b', 'AMD', 'AMD A-series'),
    (r'\b(?:intel\s+)?core\s+([3579])\b(?!\s*(?:gpu|core\s+cpu))', 'Intel', 'Core {0}'),
    (r'\b(?:intel\s+)?xeon\b', 'Intel', 'Xeon'),
    (r'\b(?:intel\s+)?(?:celeron|pentium)\b', 'Intel', 'Celeron/Pentium'),
    (r'\b(?:intel\s+)?(?:processor\s+)?n(?:95|97|100|150|200|305)\b', 'Intel', 'Intel N-series'),
    (r'\bapple\s+m([1-9])(?:\s+(pro|max|ultra))?\b', 'Apple', 'Apple M{0}'),
    (r'\bm([1-9])\s+(pro|max|ultra)\b', 'Apple', 'Apple M{0}'),
    (r'\bsnapdragon\b', 'Qualcomm', 'Snapdragon'),
    (r'\bmediatek\b|\bdimensity\b|\bhelio\s+[pg]\d', 'MediaTek', 'MediaTek'),
]
CPU_RX = [(re.compile(p, I), b, s) for p, b, s in CPU_PATTERNS]
# bare CPU model numbers used by shops in spec strings: "9800X3D", "i7-13700H", "Ultra 7 155H"
BARE_AMD = re.compile(r'\b(9[5-9]\d0x3d|[3579]\s?\d{3}(?:x3d|x|g|ge|u|h|hx|hs)?)\b', I)
INTEL_MODEL = re.compile(r'\b(?:i[3579][\s-]?)?(1[0-4])(\d{3})(k|kf|ks|f|h|hx|hk|u|t|hq)?\b', I)

def cpu(text):
    brands, series = [], []
    for rx, b, s in CPU_RX:
        m = rx.search(text)
        if m:
            brands.append(b)
            try:
                series.append(s.format(*[g for g in m.groups()]))
            except Exception:
                series.append(s)
    # "AMD" / "Intel" stated alone next to a processor word
    if re.search(r'\bamd\b', text, I) and re.search(r'\b(processor|cpu|apu|prozessor|processeur)\b', text, I):
        brands.append('AMD')
    if re.search(r'\bintel\b', text, I) and re.search(r'\b(processor|cpu|prozessor|processeur)\b', text, I):
        brands.append('Intel')
    return _uniq(brands), _uniq(series)

# ---------------------------------------------------------------- GPU
GPU_RX = [
    (re.compile(r'\b(?:nvidia\s+)?(?:geforce\s+)?rtx\s*(?:pro\s*)?\d{3,4}', I), 'NVIDIA'),
    (re.compile(r'\b(?:nvidia\s+)?(?:geforce\s+)?gtx\s*\d{3,4}', I), 'NVIDIA'),
    (re.compile(r'\bnvidia\b|\bquadro\b', I), 'NVIDIA'),
    (re.compile(r'\b(?:amd\s+)?radeon\s+(?:rx\s*)?\d{3,4}', I), 'AMD'),
    (re.compile(r'\brx\s*(?:5[5-9]\d0|6[4-9]\d0|7[6-9]\d0|9[0-7]\d0)\s*(?:xt|xtx|gre)?\b', I), 'AMD'),
    (re.compile(r'\bintel\s+arc\b|\barc\s+[ab]\d{3}\b', I), 'Intel'),
]
VRAM_AFTER = re.compile(r'\b(?:rtx|gtx|rx|arc)\s*(?:pro\s*)?\d{3,4}\s*(?:ti|xt|xtx|super|gre|s)?\s*[\-/,(]?\s*(\d{1,2})\s*gb\b(?!\s*(?:ram|ddr|lpddr|system))', I)
VRAM_LABEL = re.compile(r'\b(\d{1,2})\s*gb\s*(?:gddr\d\w*|vram|hbm\d?\w*)\b', I)

def gpu(text):
    makers = [m for rx, m in GPU_RX if rx.search(text)]
    vram = []
    if makers:
        for rx in (VRAM_AFTER, VRAM_LABEL):
            for m in rx.finditer(text):
                v = int(m.group(1))
                if 1 <= v <= 96:
                    vram.append(f'{v} GB')
    return _uniq(makers), _uniq(vram)

# ---------------------------------------------------------------- RAM / storage
GB_TOK = re.compile(r'(?<![\w.])(\d{1,4})\s*(gb|tb|go|to)\b', I)
RAM_LBL = re.compile(r'(?<![\w.])(\d{1,3})\s*(?:gb|go)\s*(?:ram|ddr[345]l?|lpddr\d\w*|memory|arbeitsspeicher|mémoire|memoria|werkgeheugen|unified\s+memory)\b', I)
# "RAM 16GB" only when the label is not preceded by a capacity ("4GB RAM 128GB" = RAM 4, storage 128)
RAM_PRE = re.compile(r'(?<!\d)(?<!\d\s)(?<!gb)(?<!gb\s)(?<!go)(?<!go\s)\b(?:ram|memory|arbeitsspeicher)\s*[:\-]?\s*(\d{1,3})\s*(?:gb|go)\b', I)
PAIR = re.compile(r'(?<![\w.])(\d{1,3})\s*(?:gb|go)?\s*(?:[/+]|\s)\s*(\d{1,4})\s*(gb|tb|go|to)\b', I)
STO_LBL = re.compile(r'(?<![\w.])(\d{1,4})\s*(gb|tb|go|to)\s*(?:ssd|nvme|hdd|emmc|ufs|storage|rom|internal|speicher|stockage|opslag|flash)\b', I)
STO_PRE = re.compile(r'\b(?:storage|ssd|rom|speicher)\s*[:\-]?\s*(\d{1,4})\s*(gb|tb)\b', I)
# 512SSD / 1TBSSD (unit omitted) and 16GB/512SSD combos — computer titles
STO_BARE = re.compile(r'(?<![\w.])(\d{3,4})\s*(ssd|nvme|hdd)\b', I)
SLASH_SSD = re.compile(r'(?<![\w.])(\d{1,3})\s*(?:gb|go)\s*[/+]\s*(\d{3,4})\s*(?:(?:gb|tb|go|to)\s*)?(ssd|nvme|hdd)\b', I)

def _gb(n, unit):
    n = int(n)
    return n * 1000 if unit.lower() in ('tb', 'to') else n

def _fmt_sto(gb):
    if gb >= 1000 and gb % 1000 == 0:
        return f'{gb // 1000} TB'
    return f'{gb} GB'

APPLE_CFG = re.compile(r'\bm\d(?:\s+(?:pro|max|ultra))?\s*/\s*(\d{1,3})\s*/\s*(\d{1,2}(?:[.,]\d)?)\s*(tb|gb)\b', I)
SLASH_PAIR = re.compile(r'(?<![\w./])(\d{1,3})\s*/\s*(\d{3,4})(?![\w.]|\s*(?:hz|w\b|v\b|mm|cm|mah|mp))', I)

MULTI_DRIVE_RX = re.compile(r'\b\d+\s*x\s*(\d+(?:[.,]\d+)?)\s*(gb|tb)\b', I)


def drop_iface_noise(text, sto):
    """Storage devices: drop 'USB 3.0' (-> 3.0 TB), network speeds ('2,5GB Ethernet') and a decimal that only restates a
    whole capacity ('4TB ... 4.1 TB')."""
    out = []
    for v in sto:
        num, unit = v.split(' ')
        if unit == 'TB' and '.' in num and re.search(r'\busb\s*' + re.escape(num) + r'\b', text or '', I):
            continue
        if '.' in num and unit == 'TB':
            whole = num.split('.')[0]
            if whole + ' TB' in sto and abs(float(num) - float(whole)) < 0.5:
                continue
        if unit == 'GB' and float(num.replace(',', '.')) < 8:
            continue
        out.append(v)
    return out


def drop_ram_as_storage(title, ram, sto):
    """Computers: a storage value equal to the RAM is dropped when the title states it only as RAM."""
    if not ram:
        return sto
    tt = _norm(title or '')
    out = []
    for v in sto:
        if v in ram and len(sto) > 1:
            num = re.escape(v.split(' ')[0])
            if not re.search(num + r'\s*(gb|tb)\s*(ssd|hdd|nvme|emmc|storage|pcie)', tt, I) and \
                    not re.search(r'(ssd|hdd|nvme|emmc)\s*' + num + r'\s*(gb|tb)\b', tt, I):
                continue
        out.append(v)
    return out


def drop_per_drive(text, sto):
    """'32TB OWC ThunderBlade X8, 8 x 4TB' -> the 4TB is per drive; keep it only when no total is stated."""
    per = set()
    for m in MULTI_DRIVE_RX.finditer(text or ''):
        per.add(f"{m.group(1).replace(',', '.')} {m.group(2).upper()}")
    if per and [x for x in sto if x not in per]:
        return [x for x in sto if x not in per]
    return sto


STO_DEV_TOK = re.compile(r'(?<![\w.])(\d{1,4}(?:[.,]\d{1,2})?)\s*(gb|tb)\b(?!\s*(?:/?\s*s\b|ps\b|it\b|ethernet|lan\b))', I)
STO_DEV_OK = {32, 64, 120, 128, 240, 250, 256, 480, 500, 512, 960, 1000, 2000, 3000, 4000, 5000, 6000, 8000,
              10000, 12000, 14000, 16000, 18000, 20000, 22000, 24000, 26000, 28000, 30000, 32000, 36000, 40000, 44000, 48000}
# large whole-number GB drives ('3840GB') and big NAS / expansion units (64 TB ... 288 TB)
STO_DEV_OK |= {1920, 3840, 7680, 15360} | {x * 1000 for x in range(50, 301, 2)}
KIT_TOTAL = re.compile(r'(?<![\w.])(\d{1,4})\s*(gb|tb)\s*(?:\(\s*)?\d\s*x\s*(\d{1,3})\s*(gb|tb)\b', I)

def memory(text, kind):
    """kind: 'phone' | 'computer' | 'storage-device'. Returns (ram list, storage list) of stated values."""
    ram, sto = [], []
    # memory kits: "32 GB (2 x 16 GB)" -> 32 GB total, never the per-module 16 GB
    kit_parts = set()
    for m in KIT_TOTAL.finditer(text):
        tot = _gb(m.group(1), m.group(2)); part = _gb(m.group(3), m.group(4))
        if kind != 'phone' and tot > part:
            ram.append(_fmt_sto(tot)); kit_parts.add(part)
    for rx in (RAM_LBL, RAM_PRE):
        for m in rx.finditer(text):
            v = int(m.group(1))
            if 1 <= v <= 512 and v not in kit_parts:
                ram.append(f'{v} GB')
    for m in PAIR.finditer(text):
        r, s, u = int(m.group(1)), int(m.group(2)), m.group(3)
        sg = _gb(s, u)
        # "16/512GB" or "8GB/256GB": first is RAM when it is a plausible RAM size and smaller than storage
        sep_space = '/' not in m.group(0) and '+' not in m.group(0)
        labelled = re.search(r'\d\s*(?:gb|go)\s*(?:[/+]|\s)\s*\d', m.group(0), I) is not None
        if sep_space and not labelled:
            continue   # two bare numbers side by side are not a RAM/storage pair
        if r in (2, 3, 4, 6, 8, 12, 16, 18, 24, 32, 36, 48, 64) and sg >= 32 and sg >= r * 2:
            ram.append(f'{r} GB'); sto.append(_fmt_sto(sg))
    for m in APPLE_CFG.finditer(text):
        r = int(m.group(1)); sg = _gb(float(m.group(2).replace(',', '.')), m.group(3))
        if r in (8, 16, 18, 24, 32, 36, 48, 64, 96, 128):
            ram.append(f'{r} GB'); sto.append(_fmt_sto(int(sg)))
    if kind != 'phone':
        for m in SLASH_PAIR.finditer(text):
            r, sg = int(m.group(1)), int(m.group(2))
            if r in (4, 8, 12, 16, 24, 32, 36, 48, 64, 96, 128) and sg in (128, 256, 512, 1000, 1024, 2000, 2048):
                ram.append(f'{r} GB'); sto.append(_fmt_sto(1000 if sg == 1024 else 2000 if sg == 2048 else sg))
        for m in SLASH_SSD.finditer(text):
            r, sg = int(m.group(1)), int(m.group(2))
            if r in (4, 8, 12, 16, 18, 24, 32, 36, 48, 64, 96, 128) and sg in (128, 256, 512, 1000, 1024, 2000, 2048):
                ram.append(f'{r} GB'); sto.append(_fmt_sto(1000 if sg == 1024 else 2000 if sg == 2048 else sg))
    if kind in ('phone', 'ereader'):
        # bare capacities on phones/tablets are storage (8GB+ RAM is almost always labelled)
        for m in GB_TOK.finditer(text):
            v, u = int(m.group(1)), m.group(2)
            tail = text[m.end():m.end() + 12].lower()
            if re.match(r'\s*(ram|ddr|lpddr|memory)', tail):
                continue
            g = _gb(v, u)
            if (g in (16, 32, 64, 128, 256, 512, 1000, 2000) or (g == 8 and kind == 'ereader')) and not (g == 16 and f'16 GB' in ram):
                sto.append(_fmt_sto(g))
    else:
        for rx in (STO_LBL, STO_PRE):
            for m in rx.finditer(text):
                g = _gb(m.group(1), m.group(2))
                if g in (8, 16, 32, 64, 120, 128, 240, 250, 256, 480, 500, 512, 960, 1000, 1024, 2000, 2048, 4000, 4096, 8000, 8192, 10000, 12000, 16000, 18000, 20000, 22000, 24000):
                    sto.append(_fmt_sto(1000 if g == 1024 else 2000 if g == 2048 else 4000 if g == 4096 else 8000 if g == 8192 else g))
        for m in STO_BARE.finditer(text):
            g = int(m.group(1))  # implied GB
            if g in (128, 240, 250, 256, 480, 500, 512, 960, 1000, 1024, 2000, 2048):
                sto.append(_fmt_sto(1000 if g == 1024 else 2000 if g == 2048 else g))
        if kind == 'storage-device':
            for m in STO_DEV_TOK.finditer(text):
                num = float(m.group(1).replace(',', '.'))
                g = num * 1000 if m.group(2).lower() in ('tb', 'to') else num
                tail = text[m.end():m.end() + 12].lower()
                if re.match(r'\s*(ram|ddr|lpddr|/\s*s\b|s\b)', tail):
                    continue   # '6Gb/s' interface speed is not a capacity
                if re.search(r'[.,]', m.group(1)):
                    # decimal capacity as stated: 3.84TB, 1,92 TB
                    if 0 < num < 1000:
                        sto.append(f"{m.group(1).replace(',', '.')} {'TB' if m.group(2).lower() in ('tb', 'to') else 'GB'}")
                    continue
                g = int(g)
                if g in STO_DEV_OK:
                    sto.append(_fmt_sto(g))
    if kind == 'computer' and not sto:
        # Mac-style config list: '... M5 10C CPU, 16GB, 512GB, 8C GPU' -> RAM 16 GB, storage 512 GB (only when no
        # storage is labelled elsewhere and the pair is in CPU/GPU spec context)
        if re.search(r'\b\d+c\s*(?:cpu|gpu)\b|\bmacbook\b|\bimac\b|\bmac\s+(?:mini|studio)\b', text, I):
            for m in COMMA_PAIR.finditer(text):
                r, sg = int(m.group(1)), _gb(m.group(2), m.group(3))
                if r in (8, 16, 18, 24, 32, 36, 48, 64, 96, 128) and sg in (128, 256, 512, 1000, 2000, 4000, 8000) and sg >= r * 4:
                    ram.append(f'{r} GB'); sto.append(_fmt_sto(sg))
    return _uniq(ram), _uniq(sto)

COMMA_PAIR = re.compile(r'(?<![\d.])(\d{1,3})\s*gb\s*,\s*(\d{1,4})\s*(gb|tb)\b(?!\s*(?:ram|ddr|vram))', I)

# ---------------------------------------------------------------- screen / panel
OLED_RX = re.compile(r'(?<![a-z])(?:qd[\s-]?oled|amoled|oled)(?![a-z])', I)
LCD_RX = re.compile(r'\b(?:lcd|ips(?:\s+lcd)?|tft|pls|ltps)\b', I)
PANEL_RX = [
    (re.compile(r'\b(?:qd[\s-]?oled|oled)\b', I), 'OLED'),
    (re.compile(r'\b(?:neo\s*qled|qled|qd[\s-]?mini[\s-]?led)\b', I), 'QLED'),
    (re.compile(r'\bmini[\s-]?led\b', I), 'Mini LED'),
    (re.compile(r'\b(?:led|lcd|ips|va|crystal\s+uhd)\b', I), 'LED/LCD'),
]
def panel_phone(text):
    o, l = OLED_RX.search(text), LCD_RX.search(text)
    if o and not l:
        return ['OLED']
    if l and not o:
        return ['LCD']
    return []

def panel_tv(text):
    out = []
    for rx, lab in PANEL_RX:
        if rx.search(text):
            if lab == 'Mini LED' and 'QLED' in out:
                continue
            if lab == 'LED/LCD' and out:
                continue
            out.append(lab)
            if lab in ('OLED', 'QLED'):
                break
    return out[:1]

INCH_RX = re.compile(r'(?<![\w.])(\d{1,3}(?:[.,]\d{1,2})?)\s*[-–]?\s*(?:"|″|inch(?:es)?\b|zoll\b|pouces\b|pollici\b|in\b(?!\s*(?:1|the|a)\b)|\'\')', I)
CM_RX = re.compile(r'(?<![\w.])(\d{2,3}(?:[.,]\d)?)\s*cm\b(?!\s*x)', I)

def screen_inch(text, lo, hi, cm_ok=False):
    vals = []
    for m in INCH_RX.finditer(text):
        try:
            v = float(m.group(1).replace(',', '.'))
        except ValueError:
            continue
        if lo <= v <= hi:
            vals.append(v)
    if cm_ok and not vals:
        for m in CM_RX.finditer(text):
            v = float(m.group(1).replace(',', '.')) / 2.54
            if lo <= v <= hi:
                vals.append(round(v))
    return vals[:1]

TV_MODEL_RX = re.compile(
    r'\b(?:qe|ue|gq|gu|tq|qn|un)(\d{2,3})[a-z]'          # Samsung QE75LS03..., UE32F6000...
    r'|\boled(\d{2,3})[a-z]\d'                           # LG OLED83C67LA
    r'|\b(?:k|xr)d?(\d{2})[a-z]'                          # Sony K77XR8A..., XR55A84L..., KD32W804...
    r'|\bsony\s+(\d{2})\s*[-–]\s*\d{2}x\d', I)          # Sony 55 – 55X7500H


def tv_model_inch(text):
    """Screen size carried by a Samsung / LG / Sony TV model code. Shop category ranges ('(70 - 79 Zoll)') are not sizes."""
    out = []
    for m in TV_MODEL_RX.finditer(text or ''):
        v = int(next(g for g in m.groups() if g))
        if 19 <= v <= 120:
            out.append(float(v))
    return out[:1]


def tv_size_bucket(v):
    if v < 32: return 'Under 32"'
    if v < 40: return '32–39"'
    if v < 50: return '40–49"'
    if v < 55: return '50–54"'
    if v < 65: return '55–64"'
    if v < 75: return '65–74"'
    if v < 85: return '75–84"'
    return '85"+'

def monitor_size_bucket(v):
    if v < 24: return 'Under 24"'
    if v < 27: return '24–26"'
    if v < 32: return '27–31"'
    if v < 34: return '32–33"'
    return '34"+'

def laptop_size_bucket(v):
    if v < 13: return 'Under 13"'
    if v < 14: return '13–13.9"'
    if v < 15: return '14–14.9"'
    if v < 16: return '15–15.9"'
    if v < 17: return '16–16.9"'
    return '17"+'

RES_RX = [
    (re.compile(r'\b8k\b|\b7680\s*x\s*4320\b', I), '8K'),
    # 'Intel UHD Graphics' / 'UHD Graphics 620' is a GPU, not a 4K screen
    (re.compile(r'\b(?:4k|ultra\s+hd|2160p)\b|\buhd\b(?!\s*(?:graphics|gpu|620|630|6[0-9]0|7[0-9]0))|\b3840\s*x\s*2160\b', I), '4K'),
    (re.compile(r'\b5k\b|\b5120\s*x\s*(?:2880|2160)\b', I), '5K'),
    (re.compile(r'\b6k\b', I), '6K'),
    (re.compile(r'\b(?:wqhd|qhd|1440p|2k)\b|\b2560\s*x\s*1440\b|\b3440\s*x\s*1440\b', I), 'QHD'),
    (re.compile(r'\b(?:fhd|full\s+hd|1080p)\b|\b1920\s*x\s*1080\b', I), 'Full HD'),
    (re.compile(r'\b(?:hd\s+ready|720p)\b|\b1366\s*x\s*768\b', I), 'HD'),
]
def resolution(text):
    for rx, lab in RES_RX:
        if rx.search(text):
            return [lab]
    return []

HZ_RX = re.compile(r'(?<!\d)(\d{2,3})\s*hz\b', I)
def refresh(text):
    vals = [int(m.group(1)) for m in HZ_RX.finditer(text)]
    vals = [v for v in vals if 30 <= v <= 600]
    if not vals:
        return []
    v = max(vals)
    if v < 75: return ['60 Hz']
    if v < 120: return ['75–100 Hz']
    if v < 165: return ['120–144 Hz']
    if v < 240: return ['165–200 Hz']
    return ['240 Hz+']

FIVE_G = re.compile(r'\b5g\b', I)
FOUR_G = re.compile(r'\b(?:4g|lte)\b', I)

# ---------------------------------------------------------------- brands
def _brand_rx(words):
    return re.compile(r'(?<![\w])(?:' + words + r')(?![\w])', I)

PHONE_BRANDS = [
    ('Apple', r'apple|iphone'), ('Samsung', r'samsung|galaxy'), ('Google', r'google\s+pixel|pixel\s+\d'),
    ('Xiaomi', r'xiaomi|redmi|poco'), ('OnePlus', r'oneplus'), ('Nothing', r'nothing\s+phone'), ('Motorola', r'motorola|moto\s+[gez]\d'),
    ('Sony', r'sony\s+xperia|xperia'), ('Honor', r'honor'), ('Huawei', r'huawei'), ('Oppo', r'oppo'), ('Realme', r'realme'),
    ('Nokia', r'nokia'), ('Asus', r'asus|rog\s+phone|zenfone'), ('Fairphone', r'fairphone'), ('Vivo', r'vivo'), ('Tecno', r'tecno'),
    ('Infinix', r'infinix'), ('ZTE', r'zte|nubia|redmagic'), ('TCL', r'tcl'), ('HMD', r'hmd'), ('Blackview', r'blackview'),
    ('Doogee', r'doogee'), ('Oukitel', r'oukitel'), ('Ulefone', r'ulefone'), ('Cubot', r'cubot'), ('Cat', r'cat\s+s\d\d'),
]
LAPTOP_BRANDS = [
    ('Apple', r'apple|macbook'), ('Lenovo', r'lenovo|thinkpad|ideapad|legion|yoga'), ('HP', r'hp|hewlett|elitebook|probook|omen|victus|pavilion'),
    ('Dell', r'dell|alienware|xps|latitude|inspiron'), ('Asus', r'asus|zenbook|vivobook|rog\s+strix|tuf'), ('Acer', r'acer|aspire|nitro|predator|swift'),
    ('Microsoft', r'microsoft|surface'), ('Samsung', r'samsung|galaxy\s+book'), ('MSI', r'msi'), ('Razer', r'razer'), ('Gigabyte', r'gigabyte|aorus'),
    ('LG', r'lg\s+gram'), ('Huawei', r'huawei|matebook'), ('Framework', r'framework'), ('Toshiba', r'toshiba|dynabook'), ('Medion', r'medion'),
]
TV_BRANDS = [
    ('Samsung', r'samsung'), ('LG', r'lg'), ('Sony', r'sony|bravia'), ('TCL', r'tcl'), ('Hisense', r'hisense'), ('Philips', r'philips'),
    ('Panasonic', r'panasonic'), ('Skyworth', r'skyworth'), ('Toshiba', r'toshiba'), ('Sharp', r'sharp'), ('Xiaomi', r'xiaomi'),
    ('Grundig', r'grundig'), ('Thomson', r'thomson'), ('JVC', r'jvc'), ('Syinix', r'syinx|syinix'), ('Vitron', r'vitron'), ('Vision Plus', r'vision\s+plus'),
    ('Solarmax', r'solarmax'), ('Metz', r'metz'), ('Loewe', r'loewe'), ('Blaupunkt', r'blaupunkt'), ('Vizio', r'vizio'), ('Nokia', r'nokia'),
]
MONITOR_BRANDS = [
    ('Samsung', r'samsung'), ('LG', r'lg'), ('Dell', r'dell|alienware'), ('HP', r'hp'), ('Asus', r'asus|rog'), ('Acer', r'acer|predator'),
    ('AOC', r'aoc|agon'), ('MSI', r'msi'), ('BenQ', r'benq|zowie'), ('Philips', r'philips|evnia'), ('ViewSonic', r'viewsonic'),
    ('Gigabyte', r'gigabyte|aorus'), ('Lenovo', r'lenovo|thinkvision'), ('iiyama', r'iiyama'), ('Xiaomi', r'xiaomi'), ('Apple', r'apple'),
    ('Eizo', r'eizo'), ('Huawei', r'huawei'), ('Corsair', r'corsair'), ('Cooler Master', r'cooler\s*master'), ('AG Neovo', r'ag\s*neovo'),
]
CLOTHING_BRANDS = [
    ('Nike', r'nike'), ('Adidas', r'adidas'), ('Jordan', r'jordan'), ('Puma', r'puma'), ('New Era', r'new\s+era'), ('Under Armour', r'under\s+armou?r'),
    ('The North Face', r'(?:the\s+)?north\s+face'), ('Columbia', r'columbia'), ('Levi\'s', r'levi\'?s'), ('Tommy Hilfiger', r'tommy(?:\s+hilfiger)?'),
    ('Ralph Lauren', r'(?:polo\s+)?ralph\s+lauren|polo\s+bear'), ('Calvin Klein', r'calvin\s+klein'), ('Lacoste', r'lacoste'), ('Carhartt', r'carhartt'),
    ('Patagonia', r'patagonia'), ('Vans', r'vans'), ('Converse', r'converse'), ('Supreme', r'supreme'), ('Stüssy', r'st[uü]ssy'), ('Dickies', r'dickies'),
    ('Champion', r'champion'), ('Reebok', r'reebok'), ('New Balance', r'new\s+balance'), ('Asics', r'asics'), ('Hugo Boss', r'hugo(?:\s+boss)?|boss'),
    ('Gucci', r'gucci'), ('Louis Vuitton', r'louis\s+vuitton'), ('Balenciaga', r'balenciaga'), ('Prada', r'prada'), ('Dior', r'dior'),
    ('Burberry', r'burberry'), ('Moncler', r'moncler'), ('Stone Island', r'stone\s+island'), ('Off-White', r'off-white|off\s+white\s+(?:c/o|clothing|logo|arrow|industrial|t-?shirt|hoodie|sweatshirt|sneakers)|(?:t-?shirt|hoodie)\s+off-white'), ('Palm Angels', r'palm\s+angels'),
    ('Fear of God', r'fear\s+of\s+god|essentials\s+fear'), ('Mitchell & Ness', r'mitchell\s+(?:&|and)\s+ness'), ('Pro Standard', r'pro\s+standard'),
    ('Ed Hardy', r'ed\s+hardy'), ('Culture Kings', r'culture\s+kings'), ('Gymshark', r'gymshark'), ('Lululemon', r'lululemon'), ('Arc\'teryx', r'arc\'?teryx'),
    ('Kiton', r'kiton'), ('Brunello Cucinelli', r'brunello\s+cucinelli'), ('Versace', r'versace'), ('Diesel', r'diesel'), ('Guess', r'guess'),
    ('Timberland', r'timberland'), ('Dr. Martens', r'dr\.?\s*martens'), ('Birkenstock', r'birkenstock'), ('Crocs', r'crocs'), ('UGG', r'ugg'),
    ('Salomon', r'salomon'), ('Hoka', r'hoka'), ('On', r'on\s+running'), ('Skechers', r'skechers'), ('Fila', r'fila'), ('Kappa', r'kappa'),
    ('Ellesse', r'ellesse'), ('Napapijri', r'napapijri'), ('Helly Hansen', r'helly\s+hansen'), ('Mammut', r'mammut'), ('Fjällräven', r'fj[aä]llr[aä]ven'),
    ('Wrangler', r'wrangler'), ('Lee', r'lee\s+(?:jeans|rider)'), ('Replay', r'replay'), ('Scotch & Soda', r'scotch\s+(?:&|and)\s+soda'),
    ('Jack & Jones', r'jack\s+(?:&|and)\s+jones'), ('Zara', r'zara'), ('Uniqlo', r'uniqlo'), ('Volcom', r'volcom'), ('Billabong', r'billabong'),
    ('Quiksilver', r'quiksilver'), ('Rip Curl', r'rip\s*curl'), ('O\'Neill', r'o\'neill'), ('Hurley', r'hurley'), ('Element', r'element\s+skate'),
    ('Thrasher', r'thrasher'), ('Santa Cruz', r'santa\s+cruz'), ('Fox', r'fox\s+racing'), ('Alpinestars', r'alpinestars'), ('Dainese', r'dainese'),
]
GAME_PLATFORMS = [
    ('PlayStation 5', r'ps5|playstation\s*5'), ('PlayStation 4', r'ps4|playstation\s*4'), ('PlayStation 3', r'ps3|playstation\s*3'),
    ('Xbox Series X|S', r'xbox\s+series(?:\s*[xs](?:\s*[|/]\s*[xs])?)?|\bsx\b(?=\s|$)'), ('Xbox One', r'xbox\s+one'), ('Xbox 360', r'xbox\s+360'),
    ('Nintendo Switch 2', r'(?:nintendo\s+)?switch\s*2\b|\bns2\b'), ('Nintendo Switch', r'(?:nintendo\s+)?switch(?!\s*2)\b|\bns1\b'),
    ('PC', r'\bpc\b|steam(?:\s+key|\s+code|\s+gift)?\b|\bwindows\b|epic\s+games|gog\b'), ('Nintendo 3DS', r'3ds'), ('Wii U', r'wii\s*u'), ('Wii', r'\bwii\b(?!\s*u)'),
    ('Nintendo DS', r'\bds\b(?!\s*lite)'), ('Game Boy', r'game\s*boy'), ('SNES', r'snes|super\s+nintendo'), ('NES', r'\bnes\b'), ('Nintendo 64', r'n64|nintendo\s+64'),
    ('GameCube', r'gamecube'), ('Sega', r'sega|mega\s+drive|genesis|dreamcast|saturn'), ('Meta Quest', r'(?:meta\s+)?quest\s*[23]?|oculus'),
    ('PlayStation VR', r'ps\s*vr\s*2?'),
]
def _compile_list(lst):
    return [(lab, re.compile(r'(?<![\w])(?:' + pat + r')(?![\w])', I)) for lab, pat in lst]
PHONE_B = _compile_list(PHONE_BRANDS); LAPTOP_B = _compile_list(LAPTOP_BRANDS); TV_B = _compile_list(TV_BRANDS)
MONITOR_B = _compile_list(MONITOR_BRANDS); CLOTH_B = _compile_list(CLOTHING_BRANDS); PLAT_B = _compile_list(GAME_PLATFORMS)

def brands(text, table):
    return _uniq([lab for lab, rx in table if rx.search(text)])[:1]

def platforms(text):
    out = []
    for lab, rx in PLAT_B:
        if rx.search(text):
            out.append(lab)
    if 'Nintendo Switch 2' in out and 'Nintendo Switch' in out and not re.search(r'switch\s*(?:1|oled|lite)\b|\bns1\b|switch\s*(?:/|and|&)\s*(?:switch\s*)?2|switch\s*2\s*(?:/|and|&|\\)\s*1', text, I):
        out.remove('Nintendo Switch')
    if 'Wii U' in out and 'Wii' in out:
        out.remove('Wii')
    return _uniq(out)

# ---------------------------------------------------------------- clothing
SIZE_WORDS = {
    'xxs': 'XXS', '2xs': 'XXS', 'xs': 'XS', 'extra small': 'XS', 'x-small': 'XS', 'xsmall': 'XS',
    's': 'S', 'small': 'S', 'm': 'M', 'medium': 'M', 'l': 'L', 'large': 'L',
    'xl': 'XL', 'x-large': 'XL', 'xlarge': 'XL', 'extra large': 'XL',
    'xxl': 'XXL', '2xl': 'XXL', 'xx-large': 'XXL', '3xl': '3XL', 'xxxl': '3XL', '4xl': '4XL', '5xl': '5XL',
}
LETTER_ORDER = ['XXS', 'XS', 'S', 'M', 'L', 'XL', 'XXL', '3XL', '4XL', '5XL']
TAG_SIZE = re.compile(r'(?:^|[,|])\s*(?:cf-size-|size[-:]|taille[-:]|gr[öo][ßs]e[-:]|maat[-:])\s*([a-z0-9][a-z0-9\-\.\s/]*?)\s*(?=[,|]|$)', I)
TITLE_SIZE = re.compile(r'(?:^|[\s\-\|/(,])(?:size(?!s)|taille|gr(?:ö|oe|o)ße|talla|maat|taglia)\s*[:\-]?\s*(xxs|xs|s|m|l|xl|xxl|xxxl|2xl|3xl|4xl|5xl|small|medium|large|extra\s+small|extra\s+large|\d{2}(?:[.,]5)?)\b', I)
PAREN_SIZE = re.compile(r'[\(\[,]\s*(xxs|xs|xl|xxl|xxxl|2xl|3xl|4xl)\s*[\)\],]?\s*$', I)

def _letter(v):
    v = v.strip().lower().replace('_', ' ')
    v = re.sub(r'\s+', ' ', v)
    if v in SIZE_WORDS:
        return SIZE_WORDS[v]
    v2 = v.replace('-', ' ')
    if v2 in SIZE_WORDS:
        return SIZE_WORDS[v2]
    v3 = v.replace(' ', '-')
    return SIZE_WORDS.get(v3)

def clothing_sizes(title, tags, option_sizes=None):
    letter, numeric = [], []
    if option_sizes:
        from size_options import bucket_sizes
        b = bucket_sizes(option_sizes, 'clothing')
        letter.extend(b.get('size') or [])
        numeric.extend(b.get('size_num') or [])
        # waist/length is its own facet; One size already lands in 'size'
    for m in TAG_SIZE.finditer(tags or ''):
        v = m.group(1).strip().lower()
        lt = _letter(v)
        if lt:
            letter.append(lt); continue
        mm = re.fullmatch(r'(\d{2})(?:[-\.](\d))?', v)
        if mm:
            n = int(mm.group(1))
            if 24 <= n <= 60:
                numeric.append(mm.group(1) + ('.5' if mm.group(2) == '5' else ''))
    m = TITLE_SIZE.search(title)
    if m:
        v = m.group(1)
        lt = _letter(v)
        if lt:
            letter.append(lt)
        elif re.fullmatch(r'\d{2}(?:[.,]5)?', v):
            n = int(float(v.replace(',', '.')))
            if 24 <= n <= 60:
                numeric.append(v.replace(',', '.'))
    m = PAREN_SIZE.search(title)
    if m:
        lt = _letter(m.group(1))
        if lt:
            letter.append(lt)
    return _uniq(letter), _uniq(numeric)

GENDER_RX = [
    ('Women', r"\bwomen(?:'?s)?\b|\bladies\b|\bdamen\b|\bfemme\b|\bmujer(?:es)?\b|\bdames\b|\bdonna\b|\bdam(?:e|en)?\b|\bgender:women\b|\bgender-womens\b|\bwoman\b"),
    ('Men', r"\b(?<!yellow)men(?:'?s)?\b|\bherren\b|\bhomme\b|\bhombre(?:s)?\b|\bheren\b|\buomo\b|\bgender:man\b|\bgender-mens\b|\bcol:uomo\b"),
    ('Kids', r"(?<!fat )(?<!powerpuff )(?<!spice )(?<!material )\b(?<!fat-)kids?'?s?\b|\byouth\b|\bchildren'?s?\b|\b(?<!beach )(?<!home)boys?'?s?\b(?!\s+(?:club|scout|don'?t))|\bkinder\b(?!\s+(?:bueno|surprise|joy|egg))|\benfants?\b(?!\s+riches)|\bjunior\b|\btoddler\b|\binfant\b|\(gs\)|\bgs\b(?=\s*\))"),
    ('Unisex', r'\bunisex\b'),
]
GENDER_C = [(lab, re.compile(p, I)) for lab, p in GENDER_RX]
GENDER_NOISE = re.compile(r"\bsonic\s+youth\b|\bfat\s+boy\b|\bbig\s+boy\b|\bbad\s+boy\w*\b|\bplay\s*boy\b|\bbeastie\s+boys\b|\bbackstreet\s+boys\b|\bmatty\s+boy\b|\bboy\s+london\b|\bcowboy\w*\b|\bhomeboy\b|\bold\s+boy\b|\bfan\s*boy\b", I)
ADULT_RX = re.compile(r"\bmen(?:'?s)?\b|\bwomen(?:'?s)?\b|\bladies\b|\bherren\b|\bdamen\b|\bhomme\b|\bfemme\b", I)
SINGULAR_KID = re.compile(r"\b(?:kid|boy)\b", I)
PLURAL_KIDS = re.compile(r"\b(?:kids|boys)\b|\bkids?'s\b|\bboys'\b", I)
GIRL_RX = re.compile(r"\bgirls?'?s?\b", I)
KIDS_CONTEXT = re.compile(
    r"\bkids?'?s?\b|\byouth\b|\bchildren'?s?\b|\btoddler\b|\binfant\b|\bjunior\b|"
    r"\bkinder\b(?!\s+(?:bueno|surprise|joy|egg))|\benfants?\b(?!\s+riches)|"
    r"\b\d{1,2}\s*(?:[-–/to]+\s*\d{1,2})?\s*(?:\+|plus)?\s*(?:years?|yrs?|anni|ans|jahre|jaar|let|años?|anos?)\b|"
    r"\b(?:age|età|edad|leeftijd|alters?)\s*[:\-]?\s*\d{1,2}|"
    r"\(\s*\d{1,2}\s*(?:[-–]\s*\d{1,2})?\s*(?:y|yr|yrs|years?)\s*\)|"
    r"\b\d{1,2}\s*[-–]\s*\d{1,2}\s*y(?:ears?)?\b",
    I,
)
def gender(text):
    text = GENDER_NOISE.sub(' ', text)
    out = [lab for lab, rx in GENDER_C if rx.search(text)]
    # girl/girls count as Kids only with kids context (size in years, toddler, youth, kids)
    if 'Kids' not in out and GIRL_RX.search(text) and KIDS_CONTEXT.search(text):
        out.append('Kids')
    if 'Kids' in out:
        # singular "Kid/Boy" in a slogan is not a kids' product without plural/context words
        if not PLURAL_KIDS.search(text) and not KIDS_CONTEXT.search(text):
            if SINGULAR_KID.search(text) and (ADULT_RX.search(text) or len(SINGULAR_KID.findall(text)) == 1):
                out = [x for x in out if x != 'Kids']
    if len(out) > 1 and 'Unisex' in out:
        out = ['Unisex']
    # "Men" and "Women" both stated -> both kept (multi-value)
    return _uniq(out)

COLORS = [
    ('Black', r'black|schwarz|noir|nero|negro|zwart|preto|černá|czarny|svart|sort'),
    ('White', r'white|weiß|weiss|blanc|bianco|blanco|wit|branco|bílá|biały|vit|hvid'),
    ('Grey', r'grey|gray|grau|gris|grigio|grijs|cinza|šedá|szary|grå'),
    ('Blue', r'blue|navy|blau|bleu|blu|azul|blauw|azul|modrá|niebieski|blå'),
    ('Red', r'red|rot|rouge|rosso|rojo|rood|vermelho|červená|czerwony|röd|rød'),
    ('Green', r'green|olive|grün|vert|verde|groen|zelená|zielony|grön|grøn'),
    ('Pink', r'pink|rosa|rose|roze|růžová|różowy'),
    ('Purple', r'purple|violet|lila|violett|morado|paars|fialová|fioletowy'),
    ('Yellow', r'yellow|gelb|jaune|giallo|amarillo|geel|žlutá|żółty|gul'),
    ('Orange', r'orange|naranja|oranje|oranžová|pomarańczowy'),
    ('Brown', r'brown|braun|marron|marrone|marrón|bruin|castanho|hnědá|brązowy|brun'),
    ('Beige', r'beige|cream|tan|khaki|sand|creme|crème|camel'),
    ('Gold', r'gold|golden'),
    ('Silver', r'silver|silber|argent'),
]
COLOR_C = [(lab, re.compile(r'(?<![\w])(?:' + p + r')(?![\w])', I)) for lab, p in COLORS]
COLOR_TAG = re.compile(r'(?:^|[,|])\s*(?:colou?r[-:]|cf-colou?r-|farbe[-:])\s*([a-z][a-z\-\s/]*?)\s*(?=[,|]|$)', I)
def colors(title, tags):
    out = []
    for m in COLOR_TAG.finditer(tags or ''):
        v = m.group(1)
        for lab, rx in COLOR_C:
            if rx.search(v):
                out.append(lab)
    for lab, rx in COLOR_C:
        if rx.search(title):
            out.append(lab)
    return _uniq(out)

# ---------------------------------------------------------------- shoes
SHOE_EU = re.compile(r'\b(?:eu|eur)\s*[:\-]?\s*(3[4-9]|4\d|5[0-2])(?:[.,]5)?\b|\b(?:size|taille|größe|talla|maat)\s*[:\-]?\s*(3[4-9]|4\d|5[0-2])(?:[.,]5)?\b', I)
SHOE_US = re.compile(r'\bus\s*[:\-]?\s*(\d{1,2}(?:[.,]5)?)\b', I)
SHOE_UK = re.compile(r'\buk\s*[:\-]?\s*(\d{1,2}(?:[.,]5)?)\b', I)
SHOE_UK_TAG = re.compile(r'(?:^|[,|])\s*(?:cf-size-|size[-:])\s*uk\s*[:\-]?\s*(\d{1,2}(?:[.,]5)?)\s*(?=[,|]|$)', I)
SHOE_TAG = re.compile(r'(?:^|[,|])\s*(?:cf-size-|size[-:])\s*(\d{1,2})(?:[-.](\d))?\s*(?=[,|]|$)', I)
def shoe_sizes(title, tags, option_sizes=None):
    eu, us, uk = [], [], []
    if option_sizes:
        from size_options import bucket_sizes, normalize_glued_half
        option_sizes = [normalize_glued_half(o, option_sizes) for o in option_sizes]
        b = bucket_sizes(option_sizes, 'shoes')
        eu.extend(b.get('shoe_eu') or [])
        us.extend(b.get('shoe_us') or [])
        uk.extend(b.get('shoe_uk') or [])
    for m in SHOE_EU.finditer(title):
        v = m.group(1) or m.group(2)
        eu.append(v)
    for m in SHOE_US.finditer(title):
        us.append(m.group(1).replace(',', '.'))
    for m in SHOE_UK.finditer(title):
        uk.append(m.group(1).replace(',', '.'))
    for m in SHOE_UK_TAG.finditer(tags or ''):
        uk.append(m.group(1).replace(',', '.'))
    for m in SHOE_TAG.finditer(tags or ''):
        n = int(m.group(1)); half = m.group(2) == '5'
        lab = f'{n}.5' if half else str(n)
        if 34 <= n <= 52:
            eu.append(lab)
        elif 3 <= n <= 16:
            us.append(lab)
    # combined option values stating each system with its label: 'US 8.5 - EU 41.5 - UK 7.5 (in the sole)', 'US 6 / EU36'
    for raw in option_sizes or []:
        r = str(raw)
        for m in _SHOE_COMB_RX.finditer(r):
            sysk = m.group(1).lower()
            v = m.group(2).replace(',', '.')
            if '.' not in v and m.group(3):
                v += '.5'
            num = float(v)
            lab = v if '.' in v else str(int(num))
            if sysk in ('eu', 'eur') and 34 <= num <= 52:
                eu.append(lab)
            elif sysk == 'us' and 1 <= num <= 18:
                us.append(lab)
            elif sysk == 'uk' and 1 <= num <= 16:
                uk.append(lab)
    return _uniq(eu), _uniq(us), _uniq(uk)

# labelled shoe size inside a combined option value (label must directly precede the number)
_SHOE_COMB_RX = re.compile(r'(?<![a-z])(eu|eur|us|uk)\s*[:\-]?\s*(\d{1,2}(?:[.,]5)?)(?:\s*(1/2|½))?(?![\d])', I)

# ---------------------------------------------------------------- storage devices
STO_TYPE = [
    ('NVMe SSD', r'\bnvme\b|\bm\.?2\s+(?:pcie|nvme)|pcie\s+(?:gen\s*[345]\s+)?(?:nvme|ssd)'),
    ('SATA SSD', r'\bsata\s+ssd\b|\bssd\b.*\bsata\b|\b2\.5"?\s+ssd\b'),
    ('SSD', r'\bssd\b'),
    ('HDD', r'\bhdd\b|hard\s+(?:disk\s+)?drive|festplatte|disque\s+dur'),
    ('microSD', r'micro\s*sd'),
    ('SD card', r'\bsd\s*(?:hc|xc)?\s+card|\bsd[hx]c\b'),
    ('USB flash drive', r'usb\s+(?:flash\s+)?(?:drive|stick)|\bflash\s+drive\b|\bpendrive\b|usb-stick'),
    ('NAS', r'\bnas\b'),
    ('External drive', r'\bexternal\b|\bportable\s+(?:ssd|drive)|\bexterne\b'),
]
STO_TYPE_C = [(lab, re.compile(p, I)) for lab, p in STO_TYPE]
def storage_type(text):
    out = []
    for lab, rx in STO_TYPE_C:
        if rx.search(text):
            out.append(lab)
    if 'NVMe SSD' in out or 'SATA SSD' in out:
        out = [x for x in out if x != 'SSD']
    return out[:1]

# ---------------------------------------------------------------- headphones / audio
HP_TYPE = [
    # 'Headphones & Earbuds' is a shop category, not a statement that the product is an earbud
    ('True wireless', r'true\s+wireless|\btws\b|airpods|(?<!headphones & )(?<!headphones and )\bearbuds\b|\btruly\s+wireless'),
    ('In-ear', r'\bin[\s-]?ear\b'),
    ('Over-ear', r'\bover[\s-]?ear\b|circumaural'),
    ('On-ear', r'\bon[\s-]?ear\b|supra[\s-]?aural'),
]
HP_TYPE_C = [(lab, re.compile(p, I)) for lab, p in HP_TYPE]
def headphone_type(text):
    t = text or ''
    labs = [lab for lab, rx in HP_TYPE_C if rx.search(t)]
    if 'True wireless' in labs and 'In-ear' in labs:
        labs.remove('In-ear')
    # wired in-ear headphones are not 'true wireless'
    if labs[:1] == ['True wireless'] and re.search(r'\b(?:wired|kabelgebunden|cableado|filaire)\b', t, re.I) \
            and not re.search(r'true\s+wireless|\btws\b', t, re.I):
        labs = ['In-ear'] if re.search(r'\bin[\s-]?ear\b', t, re.I) else []
    # clip-on / open-ear / bone-conduction earbuds are not true wireless (in-ear) earbuds
    if labs[:1] == ['True wireless'] and HP_OPEN_RX.search(t):
        labs = []
    return labs[:1]
HP_OPEN_RX = re.compile(r'\bclip[\s-]?on\b|\bear[\s-]?clip|\bclip[\s-]?in[\s-]?ear\b|\b\w*freeclip\b|\bsoundgear\s+clips?\b|'
                        r'\bopen[\s-]?ear\b|\bbone\s+conduction\b|\bknochenleitung\b', I)
ANC = re.compile(r'\b(?:anc|active\s+noise\s+cancel\w*|noise[\s-]cancel\w*|geräuschunterdrückung)\b', I)
WIRELESS = re.compile(r'\b(?:wireless|bluetooth|kabellos|sans\s+fil|inal[aá]mbric\w*)\b', I)
WIRED = re.compile(r'\b(?:wired|kabelgebunden|3\.5\s*mm|6\.35\s*mm)\b', I)

# ---------------------------------------------------------------- watches
WATCH_BRANDS = [
    ('Rolex', r'rolex'), ('Omega', r'omega'), ('TAG Heuer', r'tag\s+heuer'), ('Seiko', r'seiko'), ('Casio', r'casio|g-shock|gshock'),
    ('Tissot', r'tissot'), ('Cartier', r'cartier'), ('Breitling', r'breitling'), ('Patek Philippe', r'patek'), ('Audemars Piguet', r'audemars\s+piguet'),
    ('IWC', r'iwc'), ('Panerai', r'panerai'), ('Hublot', r'hublot'), ('Tudor', r'tudor'), ('Longines', r'longines'), ('Citizen', r'citizen'),
    ('Orient', r'orient'), ('Hamilton', r'hamilton'), ('Garmin', r'garmin'), ('Apple', r'apple\s+watch'), ('Samsung', r'galaxy\s+watch|samsung'),
    ('Swatch', r'swatch'), ('Fossil', r'fossil'), ('Oris', r'oris'), ('Zenith', r'zenith'), ('Jaeger-LeCoultre', r'jaeger'), ('Vacheron Constantin', r'vacheron'),
    ('Richard Mille', r'richard\s+mille'), ('Bulgari', r'bulgari|bvlgari'), ('Chopard', r'chopard'), ('Montblanc', r'montblanc'), ('Timex', r'timex'),
    ('Festina', r'festina'), ('Certina', r'certina'), ('Mido', r'mido'), ('Rado', r'rado'), ('Maurice Lacroix', r'maurice\s+lacroix'),
]
WATCH_B = _compile_list(WATCH_BRANDS)
WATCH_CASE = re.compile(r'(?<![\w.])(\d{2}(?:[.,]\d)?)\s*mm\b', I)
def watch_case(text):
    for m in WATCH_CASE.finditer(text):
        v = float(m.group(1).replace(',', '.'))
        if 20 <= v <= 55:
            if v < 36: return ['Under 36 mm']
            if v < 40: return ['36–39 mm']
            if v < 42: return ['40–41 mm']
            if v < 44: return ['42–43 mm']
            return ['44 mm+']
    return []
MOVEMENT = [
    ('Automatic', r'\bautomatic\b|\bautomatik\b|\bautomatique\b|\bself[\s-]winding\b'),
    ('Quartz', r'\bquartz\b|\bquarz\b'),
    ('Manual', r'\bmanual[\s-]wind\w*\b|\bhand[\s-]wound\b'),
    ('Solar', r'\bsolar\b|\btough\s+solar\b'),
]
MOVEMENT_C = [(lab, re.compile(p, I)) for lab, p in MOVEMENT]
def movement(text):
    return [lab for lab, rx in MOVEMENT_C if rx.search(text)][:1]

# ---------------------------------------------------------------- books / music
BOOK_FMT = [
    ('Hardcover', r'\bhardcover\b|\bhardback\b|\bgebundene\s+ausgabe\b|\brelié\b|\btapa\s+dura\b'),
    ('Paperback', r'\bpaperback\b|\btaschenbuch\b|\bbroche\b|\btapa\s+blanda\b|\bsoftcover\b'),
    ('E-book', r'\be-?book\b|\bepub\b|\bkindle\b|\bpdf\b'),
    ('Audiobook', r'\baudiobook\b|\bhörbuch\b|\blivre\s+audio\b'),
]
BOOK_FMT_C = [(lab, re.compile(p, I)) for lab, p in BOOK_FMT]
MUSIC_FMT = [
    ('Vinyl', r'\bvinyl\b|\blp\b|\b\d?x?lp\b|\b12"|\b7"|\bschallplatte\b|\bvinyle\b|\bpicture\s+disc\b'),
    ('CD', r'\bcd\b|\bcds\b|\b2cd\b|\bdigipak\b|\bdigipack\b'),
    ('Cassette', r'\bcassette\b|\bmc\b|\bkassette\b'),
]
MUSIC_FMT_C = [(lab, re.compile(p, I)) for lab, p in MUSIC_FMT]
def first_of(text, table):
    for lab, rx in table:
        if rx.search(text):
            return [lab]
    return []

# ---------------------------------------------------------------- tyres
TYRE = re.compile(r'\b(\d{3})\s*/\s*(\d{2,3})\s*z?r\s*(\d{2}(?:[.,]5)?)\b', I)
def tyre(text):
    m = TYRE.search(text)
    if not m:
        return [], []
    return [m.group(1)], [m.group(3).replace(',', '.')]

# ---------------------------------------------------------------- generic brand from shop brand field
GENERIC_BRAND_SKIP = re.compile(r'^(default|standard|generic|no brand|none|n/?a|unbranded|other|shopify|test)$', I)
def clean_brand(b):
    b = (b or '').strip()
    if not b or GENERIC_BRAND_SKIP.match(b) or len(b) > 40 or len(b) < 2:
        return None
    if re.search(r'\d{4,}|https?:|@', b):
        return None
    return b

# ---------------------------------------------------------------- generic brand (title must name the brand)
GENERIC_BRANDS = [
    ('Samsung', r'samsung'), ('Western Digital', r'western\s+digital|\bwd\b'), ('Seagate', r'seagate'), ('Kingston', r'kingston'),
    ('SanDisk', r'sandisk'), ('Crucial', r'crucial'), ('Toshiba', r'toshiba|kioxia'), ('Lexar', r'lexar'), ('Transcend', r'transcend'),
    ('ADATA', r'adata|xpg'), ('Corsair', r'corsair'), ('Intel', r'intel'), ('PNY', r'pny'), ('Patriot', r'patriot'), ('Silicon Power', r'silicon\s+power'),
    ('Synology', r'synology'), ('QNAP', r'qnap'), ('LaCie', r'lacie'), ('Verbatim', r'verbatim'), ('TeamGroup', r'teamgroup|team\s+group'),
    ('SK hynix', r'sk\s*hynix|solidigm'), ('Gigabyte', r'gigabyte|aorus'), ('MSI', r'msi'), ('Asus', r'asus'), ('Sony', r'sony'),
    ('JBL', r'jbl'), ('Bose', r'bose'), ('Sennheiser', r'sennheiser'), ('Sony', r'sony'), ('Audio-Technica', r'audio[\s-]technica'),
    ('Beats', r'beats'), ('Anker', r'anker|soundcore'), ('Apple', r'apple|airpods'), ('Marshall', r'marshall'), ('Bang & Olufsen', r'bang\s+(?:&|and)\s+olufsen|b&o'),
    ('Bowers & Wilkins', r'bowers\s+(?:&|and)\s+wilkins|b&w'), ('Shure', r'shure'), ('Beyerdynamic', r'beyerdynamic'), ('Skullcandy', r'skullcandy'),
    ('Jabra', r'jabra'), ('Logitech', r'logitech'), ('HyperX', r'hyperx'), ('Razer', r'razer'), ('SteelSeries', r'steelseries'), ('Edifier', r'edifier'),
    ('Sonos', r'sonos'), ('Harman Kardon', r'harman\s*kardon'), ('Denon', r'denon'), ('Yamaha', r'yamaha'), ('Pioneer', r'pioneer'), ('Klipsch', r'klipsch'),
    ('Michelin', r'michelin'), ('Continental', r'continental'), ('Bridgestone', r'bridgestone'), ('Goodyear', r'goodyear'), ('Pirelli', r'pirelli'),
    ('Hankook', r'hankook'), ('Dunlop', r'dunlop'), ('Yokohama', r'yokohama'), ('Falken', r'falken'), ('Nokian', r'nokian'), ('Kumho', r'kumho'),
    ('Toyo', r'toyo'), ('Vredestein', r'vredestein'), ('Firestone', r'firestone'), ('BFGoodrich', r'bf\s*goodrich'), ('Maxxis', r'maxxis'),
    ('AMD', r'amd|ryzen'), ('NVIDIA', r'nvidia|geforce'), ('ASRock', r'asrock'), ('G.Skill', r'g\.?skill'), ('be quiet!', r'be\s*quiet'),
    ('Noctua', r'noctua'), ('Seasonic', r'seasonic'), ('Cooler Master', r'cooler\s*master'), ('Thermaltake', r'thermaltake'), ('NZXT', r'nzxt'),
    ('Arctic', r'arctic'), ('DeepCool', r'deepcool'), ('Fractal Design', r'fractal\s*design'), ('Lian Li', r'lian\s*li'), ('Zotac', r'zotac'),
    ('Sapphire', r'sapphire'), ('PowerColor', r'powercolor'), ('XFX', r'xfx'), ('Palit', r'palit'), ('Gainward', r'gainward'), ('Inno3D', r'inno3d'),
]
GENERIC_B = _compile_list(GENERIC_BRANDS)
SILICON_BRANDS = {'Intel', 'AMD', 'NVIDIA'}
# A motherboard naming a chipset is not "brand Intel/AMD".
MB_RX = re.compile(
    r'motherboard|moederbord|mainboard|placa(?:\s+base|\-m[aã]e)?|p(?:ły|l)yta\s+gł[oó]wna|'
    r'mati[cč]n|\bmobo\b|chipset|\b(?:micro[\s-]?)?atx\b|\bitx\b|\bmini[\s-]?itx\b|'
    r'\blga\s*\d+|\bsocket\s+(?:am|lga|tr)?\d',
    I,
)
def generic_brand(title, brand_field='', component=False):
    """Curated brand list matched in the title only (shop brand fields are often product types)."""
    labs = _uniq([lab for lab, rx in GENERIC_B if rx.search(title)])
    if component:
        makers = [l for l in labs if l not in SILICON_BRANDS]
        if makers:
            return makers[:1]
        # chipset-only on a board is not the product's maker; leave the item out of Brand
        if MB_RX.search(title or ''):
            return []
        return labs[:1]
    return labs[:1]

# ---------------------------------------------------------------- volume / weight / pack / wattage / material / age / roast
_VOL = re.compile(r'(?<![\w.])(\d+(?:[.,]\d+)?)\s*(ml|cl|l|ltr|litres?|liters?|fl\.?\s*oz)\b', I)
def volume_bucket(text):
    m = _VOL.search(text or "")
    if not m:
        return []
    n = float(m.group(1).replace(",", "."))
    u = re.sub(r"\s+", "", m.group(2).lower())
    ml = n*10 if u=="cl" else n*1000 if u.startswith("l") else n*29.5735 if "oz" in u else n
    if ml < 50: lab = "Under 50 ml"
    elif ml < 100: lab = "50–99 ml"
    elif ml < 250: lab = "100–249 ml"
    elif ml < 500: lab = "250–499 ml"
    elif ml < 1000: lab = "500–999 ml"
    elif ml < 2000: lab = "1–1.9 L"
    else: lab = "2 L+"
    return [lab]

_WATT = re.compile(r"(?<![\w.])(\d{2,5})\s*(?:w|watts?)\b", I)
def wattage_bucket(text):
    m = _WATT.search(text or "")
    if not m:
        return []
    w = int(m.group(1))
    if w < 3: return []
    if w < 25: lab = "Under 25 W"
    elif w < 60: lab = "25–59 W"
    elif w < 100: lab = "60–99 W"
    elif w < 250: lab = "100–249 W"
    elif w < 600: lab = "250–599 W"
    elif w < 1200: lab = "600–1199 W"
    else: lab = "1200 W+"
    return [lab]

_WGT = re.compile(r"(?<![\w.])(\d+(?:[.,]\d+)?)\s*(kg|g|gr|oz|lbs?|lb)\b", I)
def weight_bucket(text):
    # skip karat/carat "18k" already not matched; skip "9mm" etc.
    best = None
    for m in _WGT.finditer(text or ""):
        n = float(m.group(1).replace(",", "."))
        u = m.group(2).lower()
        grams = n*1000 if u=="kg" else n*28.3495 if u in ("oz",) else n*453.592 if u.startswith("lb") else n
        if grams < 5 or grams > 100000:
            continue
        best = grams
        break
    if best is None:
        return []
    g = best
    if g < 50: lab = "Under 50 g"
    elif g < 150: lab = "50–149 g"
    elif g < 300: lab = "150–299 g"
    elif g < 600: lab = "300–599 g"
    elif g < 1000: lab = "600–999 g"
    elif g < 2000: lab = "1–1.9 kg"
    elif g < 5000: lab = "2–4.9 kg"
    else: lab = "5 kg+"
    return [lab]

_PACK = re.compile(r"\b(?:pack\s+of\s+|set\s+of\s+|bo[iî]te\s+de\s+)?(\d{1,3})\s*[-–]?\s*(?:pack|pcs|pc\b|pieces|count|stk|stuks|kom(?:ada)?)\b", I)
def pack_size(text):
    m = _PACK.search(text or "")
    if not m:
        return []
    n = int(m.group(1))
    if n < 2 or n > 200:
        return []
    return [str(n)]

MATERIALS = [
    ("Cotton", r"cotton|baumwolle|coton|algod[oó]n|cotone"),
    ("Leather", r"leather|leder|cuir|pelle|cuero|nappa"),
    ("Wool", r"\bwool\b|wolle|laine|lana|merino|cashmere|kaschmir"),
    ("Silk", r"\bsilk\b|seide|soie|seta"),
    ("Linen", r"linen|leinen|lin\b|lino"),
    ("Polyester", r"polyester|polyamid|nylon"),
    ("Stainless steel", r"stainless\s+steel|edelstahl|acier\s+inoxydable|inox"),
    ("Steel", r"\bsteel\b|stahl|acier(?!\s+inox)|acciaio"),
    ("Wood", r"\bwood\b|wooden|holz|bois|legno|madera"),
    ("Glass", r"\bglass\b|glas\b|verre|vetro|vidrio"),
    ("Ceramic", r"ceramic|keramik|c[eé]ramique|ceramica"),
    ("Plastic", r"plastic|kunststoff|plastique|plastica|pl[aá]stico|acrylic|abs\b"),
    ("Aluminium", r"aluminii?[u]?m|aluminium"),
    ("Gold", r"\bgold\b|or\b|oro\b|goldplated|gold-plated"),
    ("Silver", r"\bsilver\b|silber|argent(?!ina)|plata"),
    ("Marble", r"marble|marmor|marbre|marmo"),
    ("Rattan", r"rattan|wicker|ratan"),
    ("Bamboo", r"bamboo|bambus|bambou"),
    ("Carbon fibre", r"carbon\s*fib(?:re|er)|karbon|carbonio"),
]
MAT_C = [(lab, re.compile(r"(?<![\w])(?:" + p + r")(?![\w])", I)) for lab, p in MATERIALS]
def material(text):
    return _uniq([lab for lab, rx in MAT_C if rx.search(text or "")])[:2]

_AGE = re.compile(
    r"\b(?:ages?|alters?|età|edad)\s*[:\-]?\s*(\d{1,2}(?:[.,]\d)?)\s*(?:\+|plus|[-–]\s*(\d{1,2}(?:[.,]\d)?))?\b|"
    r"\b(\d{1,2})\s*\+(?!\d)|"
    r"\b(\d{1,2})\s*[-–]\s*(\d{1,2})\s*(?:years?|yrs?|ans)\b",
    I,
)
_AGE_TAG = re.compile(
    r"(?:^|[,|;])\s*(\d{1,2})\s*\+\s*(?:years?|yrs?|ans|jahre)?\b|"
    r"(?:^|[,|;])\s*(\d{1,2})\s*[-–]\s*(\d{1,2})\s*(?:years?|yrs?|ans)?\b",
    I,
)
def age_range(text):
    out = []
    blob = text or ""
    for m in _AGE.finditer(blob):
        a = m.group(1) or m.group(3) or m.group(4)
        b = m.group(2) or m.group(5)
        if not a:
            continue
        lo = int(float(a.replace(',', '.')))
        if lo > 18:
            continue
        if b:
            hi = int(float(b.replace(',', '.')))
            out.append(f"{lo}+" if hi <= lo or hi > 18 else f"{lo}–{hi}")
        else:
            out.append(f"{lo}+")
    for m in _AGE_TAG.finditer(blob):
        if m.group(1):
            lo = int(m.group(1))
            if 0 <= lo <= 18:
                out.append(f"{lo}+")
        elif m.group(2):
            lo, hi = int(m.group(2)), int(m.group(3))
            if 0 <= lo <= 18 and lo < hi <= 18:
                out.append(f"{lo}–{hi}")
    out = _uniq(out)
    ranged = {v.split('–')[0] for v in out if '–' in v}
    return [v for v in out if not (v.endswith('+') and v[:-1] in ranged)]

ROAST_C = [
    ("Light", re.compile(r"\b(?:light(?:[\s-]+(?:city|medium))?|cinnamon|blond(?:e)?|nordic)\s+roast\b", I)),
    ("Medium", re.compile(r"\b(?:medium(?:[\s-]+dark)?|city|american|breakfast)\s+roast\b", I)),
    ("Dark", re.compile(r"\b(?:dark|espresso|french|italian|vienna|full[\s-]+city|continental)\s+roast\b", I)),
]
def roast(text):
    return _uniq([lab for lab, rx in ROAST_C if rx.search(text or "")])

WINE_TYPE = [
    ("Red", re.compile(r"\b(?:red\s+wine|vino\s+tinto|vin\s+rouge|rotwein)\b|\btinto\b", I)),
    ("White", re.compile(r"\b(?:white\s+wine|vino\s+blanco|vin\s+blanc|weißwein|weisswein)\b", I)),
    ("Rosé", re.compile(r"\bros[eé]\b", I)),
    ("Sparkling", re.compile(r"\bsparkling\b|\bprosecco\b|\bchampagne\b|\bcava\b|\bsekt\b", I)),
]
def wine_type(text):
    return _uniq([lab for lab, rx in WINE_TYPE if rx.search(text or "")])[:1]


# gift card region: "Gift Card (Ireland)", "UK Gift Card", "AT Online Gift Card",
# path /gift-card/dicks-sporting-goods-us or /gift-cards/airbnb_at. Never currency codes.
_GIFT = re.compile(r'gift\s*card|e-?gift|geschenkkarte|carte\s+cadeau|tarjeta\s+regalo', I)
_GIFT_SET = re.compile(r'gift\s*set|gift\s*tag|gift\s*box|gift\s*wrap|necklace\s+gift|surprise\s+gift\b', I)
_GIFT_REG_PAREN = re.compile(r'\(([^)]{2,28})\)')
# ISO2 / UK next to "Gift Card" or "Online Gift Card"
_GIFT_ISO_TITLE = re.compile(r'\b([A-Z]{2}|UK)\b(?=\s+(?:Online\s+)?Gift\s+Card)|\bGift\s+Card\s+\(([A-Z]{2}|UK)\)|\b([A-Z]{2}|UK)\s+Gift\s+Card', I)
# path /gift-card/name-us or /gift-cards/brand_at or /gift-cards/acash_my
_GIFT_ISO_PATH = re.compile(r'(?:gift-?cards?|e-?gift)[^/]*[-_/]([a-z]{2})$', I)
_CURRENCY = {'eur','usd','gbp','sat','btc','jpy','cad','aud','chf','sek','nok','dkk','pln','czk','huf','ron','try','zar','inr','cny','hkd','sgd','nzd','krw','mxn','brl'}
_ISO_REGION = {
    'at':'Austria','au':'Australia','be':'Belgium','br':'Brazil','ca':'Canada','ch':'Switzerland',
    'cz':'Czechia','de':'Germany','dk':'Denmark','es':'Spain','fi':'Finland','fr':'France',
    'gb':'United Kingdom','uk':'United Kingdom','ie':'Ireland','it':'Italy','jp':'Japan',
    'kr':'South Korea','lu':'Luxembourg','my':'Malaysia','nl':'Netherlands','no':'Norway',
    'nz':'New Zealand','pl':'Poland','pt':'Portugal','se':'Sweden','sg':'Singapore',
    'us':'United States','za':'South Africa','ae':'United Arab Emirates','hk':'Hong Kong',
    'in':'India','mx':'Mexico','ph':'Philippines','th':'Thailand','tw':'Taiwan','vn':'Vietnam',
    'hu':'Hungary','ro':'Romania','sk':'Slovakia','si':'Slovenia','hr':'Croatia','gr':'Greece',
    'lt':'Lithuania','lv':'Latvia','ee':'Estonia','bg':'Bulgaria','cy':'Cyprus','mt':'Malta',
    'is':'Iceland','li':'Liechtenstein','mc':'Monaco','ua':'Ukraine','ar':'Argentina','cl':'Chile',
    'co':'Colombia','id':'Indonesia','il':'Israel','sa':'Saudi Arabia','tr':'Turkey','eg':'Egypt',
}
_COUNTRY_NAME = re.compile(
    r'\b(austria|australia|belgium|brazil|canada|switzerland|czechia|czech\s+republic|germany|'
    r'denmark|spain|finland|france|united\s+kingdom|ireland|italy|japan|south\s+korea|luxembourg|'
    r'malaysia|netherlands|norway|new\s+zealand|poland|portugal|sweden|singapore|united\s+states|'
    r'south\s+africa|hong\s+kong|india|mexico|philippines|thailand|taiwan|vietnam|hungary|'
    r'romania|slovakia|slovenia|croatia|greece|lithuania|latvia|estonia|bulgaria|iceland|'
    r'ukraine|argentina|chile|indonesia|israel|turkey)\b', I)

def _gift_card_text(title, path='', tags=''):
    blob = ' '.join(x for x in (title, path, tags) if x)
    if not _GIFT.search(blob):
        return ''
    # a "gift set" or "gift tag" without "gift card" is not a card
    if not _GIFT.search(title or '') and not _GIFT.search(path or ''):
        return ''
    if _GIFT_SET.search(title or '') and not _GIFT.search(title or ''):
        return ''
    return blob

def _norm_region(raw):
    s = re.sub(r'\s+', ' ', (raw or '').strip())
    if not s or len(s) > 28:
        return None
    low = s.lower()
    if low in _CURRENCY or low in ('electronic delivery','digital','email delivery','online','instant','physical'):
        return None
    if low in _ISO_REGION:
        return _ISO_REGION[low]
    if len(s) == 2 and s.isalpha():
        return _ISO_REGION.get(low)
    m = _COUNTRY_NAME.search(s)
    if m and m.group(0).lower() == low:
        # title-case the matched name
        return m.group(0).title().replace('Of', 'of')
    # "Czech Republic" etc. already in the name list — accept paren country names
    if _COUNTRY_NAME.fullmatch(s):
        return s.title().replace('Of', 'of')
    if re.fullmatch(r"[A-Za-z][A-Za-z\s\-']{1,26}", s) and low not in ('gift card','online','delivery'):
        # already a proper country word from the paren, e.g. "Austria"
        return s
    return None

def gift_region(title, path='', tags=''):
    if not _gift_card_text(title, path, tags):
        return []
    out = []
    for m in _GIFT_REG_PAREN.finditer(title or ''):
        lab = _norm_region(m.group(1))
        if lab:
            out.append(lab)
    for m in _GIFT_ISO_TITLE.finditer(title or ''):
        raw = next((g for g in m.groups() if g), '')
        lab = _norm_region(raw)
        if lab:
            out.append(lab)
    if path:
        # last segment country suffix
        seg = path.rstrip('/').split('/')[-1]
        m = re.search(r'[-_]([a-z]{2})$', seg, I)
        if m and re.search(r'gift', path, I):
            lab = _norm_region(m.group(1))
            if lab:
                out.append(lab)
        m = _COUNTRY_NAME.search(path.replace('-', ' ').replace('_', ' '))
        if m and re.search(r'gift', path, I):
            lab = _norm_region(m.group(0))
            if lab:
                out.append(lab)
    if tags:
        m = _COUNTRY_NAME.search(tags)
        if m and _GIFT.search(tags):
            lab = _norm_region(m.group(0))
            if lab:
                out.append(lab)
    return _uniq(out)[:1]

_DENOM = re.compile(
    r'(?:gift\s*card|e-?gift).{0,48}?(?:[$€£]|usd|eur|gbp)\s*(\d{1,4})\b|'
    r'\b(\d{1,4})\s*(?:usd|eur|gbp|usd\$|€|£)\s*(?:gift\s*card|e-?gift)|'
    r'\bsubscription\s+(\d{1,4})\s+gift\s+card\b|'
    r'\bgift\s+card\s+(?:of\s+)?(?:[$€£])\s*(\d{1,4})\b',
    I,
)
def gift_denom(title, path='', tags=''):
    if not _gift_card_text(title, path, tags):
        return []
    blob = ' '.join(x for x in (title, path, tags) if x)
    m = _DENOM.search(blob)
    if not m:
        return []
    n = int(next(g for g in m.groups() if g))
    if n < 5 or n > 1000:
        return []
    return [str(n)]

# waist/length stated in the title or shop tags (never a bare number)
WAIST_TXT = re.compile(r'\\b(?:w(?:aist)?\\s*[:\\-]?\\s*)(\\d{2})\\s*(?:[/x×,\\s]+l(?:ength)?\\s*[:\\-]?\\s*(\\d{2}))?\\b', I)
WAIST_TAG = re.compile(r'(?:^|[,|])\\s*(?:cf-size-|size[-:]|waist[-:])\\s*(?:w\\s*)?(\\d{2})\\s*[x/]\\s*(?:l\\s*)?(\\d{2})\\s*(?=[,]|$)', I)

def waist_sizes(title, tags, option_sizes=None):
    out = []
    if option_sizes:
        from size_options import bucket_sizes
        out.extend((bucket_sizes(option_sizes, 'clothing').get('waist') or []))
    for m in WAIST_TXT.finditer(title or ''):
        w = m.group(1); ln = m.group(2)
        if 24 <= int(w) <= 50:
            out.append(f'W{w}' + (f'/L{ln}' if ln else ''))
    for m in WAIST_TAG.finditer(tags or ''):
        w, ln = m.group(1), m.group(2)
        if 24 <= int(w) <= 50:
            out.append(f'W{w}' + (f'/L{ln}' if ln else ''))
    return _uniq(out)



# ---------------------------------------------------------------- laptop / computer high-specificity facets (stated only; never guess)
# MacBook => macOS and Chromebook => ChromeOS are the only identity inferences (requested).
_OS_RX = [
    (re.compile(r'\bwindows\s*11\s*(?:home|famille|home\s*single)\b|\bwin(?:dows)?\s*11\s*h(?:ome)?\b', I), 'Windows 11 Home'),
    (re.compile(r'\bwindows\s*11\s*pro(?:fessional)?\b|\bwin(?:dows)?\s*11\s*pro\b|\bwin11pro\b|\bw11\s*pro\b|\bw11p\b', I), 'Windows 11 Pro'),
    (re.compile(r'\bwindows\s*11\b|\bwin(?:dows)?\s*11\b|\bw11h\b', I), 'Windows 11'),
    (re.compile(r'\bwindows\s*10\s*(?:home|famille)\b|\bwin(?:dows)?\s*10\s*h(?:ome)?\b', I), 'Windows 10 Home'),
    (re.compile(r'\bwindows\s*10\s*pro(?:fessional)?\b|\bwin(?:dows)?\s*10\s*pro\b|\bwin10pro\b', I), 'Windows 10 Pro'),
    (re.compile(r'\bwindows\s*10\b|\bwin(?:dows)?\s*10\b', I), 'Windows 10'),
    (re.compile(r'\bmacos\b|\bmac\s*os\b|\bos\s*x\b|\bosx\b', I), 'macOS'),
    (re.compile(r'\bchromeos\b|\bchrome\s*os\b', I), 'ChromeOS'),
    (re.compile(r'\bipad\s*os\b', I), 'iPadOS'),
    (re.compile(r'\bios\b', I), 'iOS'),
    (re.compile(r'\bandroid\b', I), 'Android'),
    (re.compile(r'\bharmonyos\b|\bharmony\s*os\b', I), 'HarmonyOS'),
    (re.compile(r'\bubuntu\b', I), 'Ubuntu'),
    (re.compile(r'\blinux\b|\bcoreboot\b', I), 'Linux'),
    (re.compile(r'\bfree\s*dos\b|\bfreedos\b|\bno\s*os\b|\bohne\s*(?:os|betriebssystem)\b|\bsans\s*os\b|\bwithout\s*os\b|\bdos\b', I), 'No OS / FreeDOS'),
]
def operating_system(text, title=None):
    """Return a single stated OS. MacBook implies macOS; Chromebook implies ChromeOS. Never infer Windows."""
    t = text or ''
    src = title or t
    for rx, lab in _OS_RX:
        if rx.search(t):
            return [lab]
    if re.search(r'\bmacbook\b', src, I):
        return ['macOS']
    if re.search(r'\bchromebook\b', src, I):
        return ['ChromeOS']
    return []

# Thunderbolt / USB4 (stated only). 'Thunderbolt4' (one word) and a standalone 'TB4' count; a storage capacity
# followed by a drive form factor does not ('16 TB 3.5"', '8 TB; 3.5"', slug '8-tb-3-5' -> '8 tb 3.5').
_TB_WORD_RX = re.compile(r'(?<![a-z0-9])thunder\s*bolt\s*([345])(?![0-9])(?![.,]\d)', I)
_TB_SHORT_RX = re.compile(r'(?<![a-z0-9])tb\s*([345])(?![0-9])', I)
_TB_BARE_RX = re.compile(r'(?<![a-z0-9])thunder\s*bolt(?![a-z0-9])', I)
_CAP_BEFORE_RX = re.compile(r'\d\s*$')
_FORM_AFTER_RX = re.compile(r'^\s*[;,/]?\s*(?:2|3)\s*(?:[.,]\s*5|\s+5)(?!\d)\s*(?:["\u2033\u2032\u201d\u201c\u2019\']|inch|in\b|-?inch|zoll|hdd|drive|sata|sas|bay|form|nas|desktop|internal|external|$)', I)
_FORM_AFTER_DEC_RX = re.compile(r'^\s*[.,]\s*\d', I)   # 'TB 3.5', 'TB 3.2 Gen 1' (USB generation)
_USB4_RX = re.compile(r'(?<![a-z0-9])usb\s*-?\s*4(?:\.0(?![0-9]))?(?![0-9a-z])(?!\s*k\b)(?!\s*-?\s*ports?\b)(?![.,]\d)', I)

def thunderbolt(text):
    t = text or ''
    found = set()
    for m in _TB_WORD_RX.finditer(t):
        found.add(m.group(1))
    for m in _TB_SHORT_RX.finditer(t):
        before, after = t[max(0, m.start() - 8):m.start()], t[m.end():m.end() + 16]
        if _CAP_BEFORE_RX.search(before) and (_FORM_AFTER_RX.search(after) or _FORM_AFTER_DEC_RX.search(after)):
            continue   # '8 TB 3.5"' = capacity + 3.5-inch form factor
        if _FORM_AFTER_DEC_RX.search(after):
            continue   # 'TB 3.5' without a capacity is still a decimal size, not Thunderbolt 3
        found.add(m.group(1))
    out = [f'Thunderbolt {v}' for v in sorted(found, reverse=True)]
    if not out and _TB_BARE_RX.search(t):
        out = ['Thunderbolt']
    if _USB4_RX.search(t):
        out.append('USB4')
    return out

def touchscreen(text):
    if re.search(r'\b(touchscreen|touch\s*screen|dotykov\w*|触摸|touch-display|écran\s+tactile|pantalla\s+táctil)\b', text or '', I):
        return ['Touchscreen']
    return []

def two_in_one(text):
    if re.search(r'\b(2[\s-]?in[\s-]?1|two[\s-]?in[\s-]?1|convertible|yoga\s+\d|flip\s+convertible)\b', text or '', I):
        return ['2-in-1']
    return []

_COND_RX = [
    (re.compile(r'\b(refurbish(?:ed)?|renewed|reconditionn[eé]|generalüberholt|renovad[oa]|obnovljen)\b', I), 'Refurbished'),
    (re.compile(r'\b(used|gebraucht|occasione|occasion|gebruikt|použit|rabljen|pre[\s-]?owned)\b', I), 'Used'),
    (re.compile(r'\b(open[\s-]?box|demo\s*unit)\b', I), 'Open box'),
    (re.compile(r'\b(brand\s+new|new[\s-]?in[\s-]?box|neu\b|nuevo\b|nieuw\b|nuovo\b)\b', I), 'New'),
]
def condition(text):
    for rx, lab in _COND_RX:
        if rx.search(text or ''):
            return [lab]
    return []

_KB_RX = [
    (re.compile(r'\b(iso)\b', I), 'ISO'),
    (re.compile(r'\b(ansi)\b', I), 'ANSI'),
    (re.compile(r'\b(azerty)\b', I), 'AZERTY'),
    (re.compile(r'\b(qwertz)\b', I), 'QWERTZ'),
    (re.compile(r'\b(layout\s*)?uk\b|\bbritish\s+keyboard\b', I), 'UK'),
    (re.compile(r'\b(layout\s*)?(us|american)\s*(keyboard|layout)\b|\bus[\s-]?intl\b', I), 'US'),
    (re.compile(r'\b(layout\s*)?de\b|\bgerman\s+(keyboard|layout)|tastatur\s+de\b|\bdeutsches?\s+layout\b', I), 'DE'),
    (re.compile(r'\b(layout\s*)?fr\b|\bfrench\s+(keyboard|layout)|azerty\b', I), 'FR'),
    (re.compile(r'\bnordic\s+(keyboard|layout)|layout\s*nordic\b', I), 'Nordic'),
    (re.compile(r'\b(layout\s*)?(cz|czecht?|sk|slovak)\b', I), 'CZ/SK'),
]
def keyboard_layout(text):
    t = text or ''
    # require a keyboard/layout context for short country codes
    ctx = re.search(r'\b(keyboard|tastatur|layout|clavier|teclado|tipkovnic)\b', t, I)
    out = []
    for rx, lab in _KB_RX:
        if lab in ('UK','US','DE','FR','CZ/SK','ISO','ANSI') and not ctx and lab not in ('AZERTY','QWERTZ','ISO','ANSI'):
            # short codes only when keyboard/layout is mentioned
            if not re.search(r'\b(layout|keyboard|tastatur)\s*'+re.escape(lab.split('/')[0])+r'\b', t, I):
                continue
        if rx.search(t):
            out.append(lab)
    return _uniq(out)[:1]

_GPU_DET = [
    (re.compile(r'\b(?:geforce\s+)?rtx\s*(?:pro\s*)?(50\d0)\s*(ti|super)?\b', I), 'RTX 50{0}'),
    (re.compile(r'\b(?:geforce\s+)?rtx\s*(?:pro\s*)?(40\d0)\s*(ti|super)?\b', I), 'RTX 40{0}'),
    (re.compile(r'\b(?:geforce\s+)?rtx\s*(?:pro\s*)?(30\d0)\s*(ti|super)?\b', I), 'RTX 30{0}'),
    (re.compile(r'\b(?:geforce\s+)?rtx\s*(?:pro\s*)?(20\d0)\s*(ti|super)?\b', I), 'RTX 20{0}'),
    (re.compile(r'\b(?:geforce\s+)?gtx\s*(\d{3,4})\s*(ti)?\b', I), 'GTX {0}'),
    (re.compile(r'\b(?:amd\s+)?radeon\s+rx\s*(\d{3,4})\s*(xt|xtx)?\b', I), 'Radeon RX {0}'),
    (re.compile(r'\bintel\s+arc\b|\barc\s+([ab]\d{3})\b', I), 'Intel Arc'),
    (re.compile(r'\b(iris\s+xe|uhd\s+graphics|intel\s+graphics|radeon\s+graphics|integrated\s+graphics|igpu|adreno)\b', I), 'Integrated'),
]
def gpu_detailed(text):
    """Specific GPU names when stated (RTX 4050, Integrated). Does not guess integrated from a missing dGPU."""
    t = text or ''
    out = []
    for rx, tmpl in _GPU_DET:
        m = rx.search(t)
        if not m:
            continue
        if '{0}' in tmpl:
            g = m.group(1) or ''
            suf = (m.lastindex and m.group(m.lastindex) or '') if m.lastindex and m.lastindex > 1 else ''
            # templates like 'RTX 50{0}' were wrong for 50xx — use full model
            if tmpl.startswith('RTX 50') or tmpl.startswith('RTX 40') or tmpl.startswith('RTX 30') or tmpl.startswith('RTX 20'):
                lab = f'RTX {g}' + (f' {suf.upper()}' if suf else '')
            elif tmpl.startswith('GTX'):
                lab = f'GTX {g}' + (f' {suf.upper()}' if suf else '')
            elif tmpl.startswith('Radeon'):
                lab = f'Radeon RX {g}' + (f' {suf.upper()}' if suf else '')
            else:
                lab = tmpl.format(g)
            out.append(lab.strip())
        else:
            out.append(tmpl)
    return _uniq(out)

def cpu_detailed(text):
    """CPU family + generation/model when the title states it."""
    t = text or ''
    brands, series = cpu(t)
    out = []
    # more specific model strings first, only if present
    for rx, lab in (
        (re.compile(r'\b(?:intel\s+)?core\s+ultra\s*([3579])\s*[- ]?(\d{3}\w*)\b', I), 'Core Ultra {0} {1}'),
        (re.compile(r'\bcu([3579])\s+(\d{3}\w*)\b', I), 'Core Ultra {0} {1}'),
        (re.compile(r'\b(?:intel\s+)?(?:core\s*)?i([3579])\s*[-]?(\d{4,5}\w*)\b', I), 'Core i{0}-{1}'),
        (re.compile(r'\b(?:amd\s+)?ryzen\s*(?:ai\s+)?([3579])\s+(\d{4}\w*)\b', I), 'Ryzen {0} {1}'),
        (re.compile(r'\b(?:apple\s+)?m([1-9])(?:\s+(pro|max|ultra))?\b', I), 'Apple M{0}{1}'),
        (re.compile(r'\bsnapdragon\s*x(?:\s*(elite|plus))?\b', I), 'Snapdragon X{0}'),
    ):
        m = rx.search(t)
        if not m:
            continue
        gs = [g or '' for g in m.groups()]
        if lab.startswith('Apple'):
            extra = f' {gs[1].title()}' if len(gs) > 1 and gs[1] else ''
            out.append(f'Apple M{gs[0]}{extra}'.strip())
        elif lab.startswith('Snapdragon'):
            extra = f' {gs[0].title()}' if gs and gs[0] else ''
            out.append(f'Snapdragon X{extra}'.strip())
        else:
            try:
                out.append(lab.format(*gs))
            except Exception:
                out.append(lab)
    # fill brand from a specific match when the coarse cpu() parser missed a shorthand
    if any(x.startswith(('Core i', 'Core Ultra')) for x in out) and 'Intel' not in brands:
        brands = list(brands) + ['Intel']
    if any(x.startswith('Ryzen') for x in out) and 'AMD' not in brands:
        brands = list(brands) + ['AMD']
    if any(x.startswith('Apple M') for x in out) and 'Apple' not in brands:
        brands = list(brands) + ['Apple']
    if any(x.startswith('Snapdragon') for x in out) and 'Qualcomm' not in brands:
        brands = list(brands) + ['Qualcomm']
    for c in series:
        if c not in out and not any(c in x for x in out):
            out.append(c)
    return brands, _uniq(out)

_SERIES_RX = [
    (re.compile(r'\bmacbook\s+pro\b', I), 'MacBook Pro'),
    (re.compile(r'\bmacbook\s+air\b', I), 'MacBook Air'),
    (re.compile(r'\bmacbook\s+neo\b', I), 'MacBook Neo'),
    (re.compile(r'\bthinkpad\s+(t|x|p|l|e|z)\s*(\d+\w*)', I), 'ThinkPad {0}{1}'),
    (re.compile(r'\bthinkpad\b', I), 'ThinkPad'),
    (re.compile(r'\bthinkbook\b', I), 'ThinkBook'),
    (re.compile(r'\belitebook\b', I), 'EliteBook'),
    (re.compile(r'\bprobook\b', I), 'ProBook'),
    (re.compile(r'\bomnibook\b', I), 'OmniBook'),
    (re.compile(r'\blatitude\b', I), 'Latitude'),
    (re.compile(r'\bxps\b', I), 'XPS'),
    (re.compile(r'\binspiron\b', I), 'Inspiron'),
    (re.compile(r'\bvostro\b', I), 'Vostro'),
    (re.compile(r'\bpavilion\b', I), 'Pavilion'),
    (re.compile(r'\bideapad\b', I), 'IdeaPad'),
    (re.compile(r'\byoga\b', I), 'Yoga'),
    (re.compile(r'\blegion\b', I), 'Legion'),
    (re.compile(r'\bvivobook\b', I), 'Vivobook'),
    (re.compile(r'\bzenbook\b', I), 'Zenbook'),
    (re.compile(r'\brog\b|\bzephyrus\b', I), 'ROG'),
    (re.compile(r'\btuf\b', I), 'TUF'),
    (re.compile(r'\bsurface\s+(laptop|pro|book)\b', I), 'Surface {0}'),
    (re.compile(r'\bchromebook\b', I), 'Chromebook'),
]
def laptop_series(text):
    t = text or ''
    out = []
    for rx, tmpl in _SERIES_RX:
        m = rx.search(t)
        if not m:
            continue
        if tmpl.startswith('ThinkPad') and m.lastindex and m.lastindex >= 2:
            out.append(f"ThinkPad {(m.group(1) or '').upper()}{(m.group(2) or '')}")
        elif '{0}' in tmpl:
            out.append(tmpl.format((m.group(1) or '').upper() if tmpl.startswith('ThinkPad') else (m.group(1) or '').title()))
        else:
            out.append(tmpl)
        break  # most specific first
    return out

def laptop_panel(text):
    t = text or ''
    if re.search(r'\b(?:qd[\s-]?oled|amoled|oled|proled)\b', t, I):
        return ['OLED']
    if re.search(r'\bips\b', t, I):
        return ['IPS']
    if re.search(r'\b(?:va|tn)\s+panel\b|\bva\b(?=.*\b(display|panel|screen)\b)', t, I):
        return ['VA']
    if re.search(r'\bmini[\s-]?led\b', t, I):
        return ['Mini LED']
    return []

def laptop_weight_band(text, grams=None):
    """Weight band only from a stated mass (g/kg)."""
    g = grams
    if g is None:
        m = re.search(r'(?<![\w.])(\d+(?:[.,]\d+)?)\s*kg\b', text or '', I)
        if m:
            g = float(m.group(1).replace(',', '.')) * 1000
        else:
            m = re.search(r'(?<![\w.])(\d{3,4})\s*g(?:rammes?)?\b', text or '', I)
            if m:
                g = float(m.group(1))
            else:
                m = re.search(r'(?<![\w.])(\d+(?:[.,]\d+)?)\s*(?:lb|lbs|pounds?)\b', text or '', I)
                if m:
                    g = float(m.group(1).replace(',', '.')) * 453.592
    if not g:
        return []
    kg = g / 1000.0
    if kg < 1.2: return ['Under 1.2 kg']
    if kg < 1.5: return ['1.2–1.5 kg']
    if kg < 1.8: return ['1.5–1.8 kg']
    if kg < 2.2: return ['1.8–2.2 kg']
    return ['2.2 kg+']

# WUXGA / WQXGA / Retina stated resolutions (in addition to resolution())
def resolution_plus(text):
    t = text or ''
    extra = []
    if re.search(r'\bwuxga\b|\b1920\s*x\s*1200\b', t, I):
        extra.append('WUXGA')
    if re.search(r'\bwqxga\b|\b2560\s*x\s*1600\b', t, I):
        extra.append('WQXGA')
    base = resolution(t)
    # prefer the more specific stated label when present
    return _uniq(extra + base)


# pixel-pair resolutions (stated "5120 x 1440", "3440x1440" ...) -> label
PIXEL_RES = {
    (7680, 4320): '8K', (6016, 3384): '6K', (6144, 3456): '6K', (5120, 2880): '5K', (5120, 2160): '5K2K', (3840, 2160): '4K',
    (3840, 1600): 'UWQHD+', (3440, 1440): 'UWQHD', (5120, 1440): 'DQHD', (2560, 1600): 'WQXGA',
    (2560, 1440): 'QHD', (2560, 1080): 'WFHD', (1920, 1200): 'WUXGA', (1920, 1080): 'Full HD',
    (1600, 900): 'HD+', (1366, 768): 'HD',
}
PIXEL_RX = re.compile(r'(?<![\d.])(\d{3,4})\s*x\s*(\d{3,4})(?![\d.])\s*(?:pixels?)?', I)
WORD_RES = [
    (re.compile(r'\b8k\b', I), '8K'),
    (re.compile(r'\b(?:4k|ultra\s+hd|2160p)\b|\buhd\b(?!\s*(?:graphics|gpu|\d{3}))', I), '4K'),
    (re.compile(r'\b5k2k\b', I), '5K2K'),
    (re.compile(r'\b5k\b', I), '5K'),
    (re.compile(r'\b6k\b', I), '6K'),
    (re.compile(r'\bdqhd\b|\bdual\s+qhd\b', I), 'DQHD'),
    (re.compile(r'\buwqhd\+?(?=\s|$|\)|,)', I), 'UWQHD'),
    (re.compile(r'\b(?:wqhd|qhd|1440p|2k)\b', I), 'QHD'),
    (re.compile(r'\bwqxga\b', I), 'WQXGA'),
    (re.compile(r'\bwuxga\b', I), 'WUXGA'),
    (re.compile(r'\bwfhd\b', I), 'WFHD'),
    (re.compile(r'\b(?:fhd|full\s*hd|1080p)\b', I), 'Full HD'),
    (re.compile(r'\b(?:hd\s+ready|720p)\b', I), 'HD'),
]
RES_FAMILY = {'8K': 'uhd', '6K': 'uhd', '5K': 'uhd', '5K2K': 'uhd', '4K': 'uhd',
              'DQHD': 'uw', 'UWQHD': 'uw', 'UWQHD+': 'uw', 'WFHD': 'uw',
              'QHD': 'qhd', 'WQXGA': 'wqxga', 'WUXGA': 'wuxga', 'Full HD': 'fhd', 'HD': 'hd', 'HD+': 'hd'}


def resolution_stated(text):
    """One stated resolution. Pixel pairs win over marketing words; a word is dropped when it only restates a pixel
    pair of the same family ('2560 x 1440 pixels Wide Quad HD'). 'UHD Graphics' is a GPU, never 4K."""
    t = text or ''
    pix = []
    for m in PIXEL_RX.finditer(t):
        a, b = int(m.group(1)), int(m.group(2))
        lab = PIXEL_RES.get((a, b)) or PIXEL_RES.get((b, a))
        if lab and lab not in pix:
            pix.append(lab)
    words = [lab for rx, lab in WORD_RES if rx.search(t)]
    if pix:
        fams = {RES_FAMILY[x] for x in pix}
        words = [w for w in words if RES_FAMILY[w] not in fams]
        return _uniq(pix + words)[:2]
    # 'UltraWide Quad HD' is UWQHD, not QHD
    if 'QHD' in words and re.search(r'\bultra\s*wide\s+(?:quad\s+hd|qhd)\b', t, I):
        words = ['UWQHD' if w == 'QHD' else w for w in words]
    if 'Full HD' in words and re.search(r'\bultra\s*wide\s+(?:full\s+hd|fhd)\b', t, I):
        words = ['WFHD' if w == 'Full HD' else w for w in words]
    return _uniq(words)[:1]



# Unified panel type (stated only): most specific label wins within a family.
PANEL_TYPE_RX = [
    ('Super AMOLED', r'\bsuper\s*amoled\b'),
    ('AMOLED', r'(?<!super )(?<!super)(?<!super-)\bamoled\b'),
    ('QD-OLED', r'\bqd[\s-]?oled\b'),
    ('OLED', r'(?<![a-z-])oled\b'),
    ('Mini-LED', r'\bmini[\s-]?led\b'),
    ('Micro-LED', r'\bmicro[\s-]?led\b'),
    ('QLED', r'\b(?:neo\s*)?qled\b'),
    ('LTPO', r'\bltpo\b'),
    ('IPS', r'\bips\b'),
    ('VA', r'\bva\b(?=\s*(?:panel|display|screen|lcd|led|monitor|curved|\)|,|$|\||/))|\b(?:panel|display)\s*[:\-]?\s*va\b'),
    ('TN', r'\btn\b(?=\s*(?:panel|display|screen))|\b(?:panel|display)\s*[:\-]?\s*tn\b'),
    ('LCD', r'\blcd\b'),
    ('E-ink', r'\be[\s-]?ink\b|\be[\s-]?paper\b|\bcarta\s*(?:\d{3,4})?\b(?=\s*(?:e|display|screen))'),
]
PANEL_TYPE_C = [(lab, re.compile(rx, I)) for lab, rx in PANEL_TYPE_RX]
PANEL_TYPE_ORDER = [lab for lab, _ in PANEL_TYPE_RX]


def panel_type(text):
    """Panel type values stated in the text. Super AMOLED / AMOLED / QD-OLED / OLED are distinct; LTPO is kept
    alongside the panel it is paired with (LTPO AMOLED). Generic LCD is dropped when a more specific LCD family
    (IPS / VA / TN / Mini-LED / QLED) is stated."""
    t = text or ''
    found = [lab for lab, rx in PANEL_TYPE_C if rx.search(t)]
    fam_oled = [x for x in found if x in ('Super AMOLED', 'AMOLED', 'QD-OLED', 'OLED')]
    if len(fam_oled) > 1:
        keep = fam_oled[0]
        found = [x for x in found if x not in fam_oled or x == keep]
    if 'LCD' in found and any(x in found for x in ('IPS', 'VA', 'TN', 'Mini-LED', 'QLED')):
        found.remove('LCD')
    return found


# ---------------------------------------------------------------- phones: chipset, camera, SIM, carrier lock (stated only)
_CHIP_RX = [
    ('Snapdragon 8 Elite', r'\bsnapdragon\s*(?:®\s*)?8\s*(?:elite|gen\s*5)\b|\b8\s*elite\b(?=.*snapdragon)'),
    ('Snapdragon 8 Gen 3', r'\bsnapdragon\s*(?:®\s*)?8\s*gen\s*3\b'),
    ('Snapdragon 8 Gen 2', r'\bsnapdragon\s*(?:®\s*)?8\s*gen\s*2\b'),
    ('Snapdragon 8 Gen 1', r'\bsnapdragon\s*(?:®\s*)?8\s*(?:gen\s*1|\+\s*gen\s*1)\b'),
    ('Snapdragon 8xx', r'\bsnapdragon\s*(?:®\s*)?8\d\d\b'),
    ('Snapdragon 7 series', r'\bsnapdragon\s*(?:®\s*)?7(?:s)?\s*(?:gen\s*\d)?\b|\bsnapdragon\s*(?:®\s*)?7\d\d\b'),
    ('Snapdragon 6 series', r'\bsnapdragon\s*(?:®\s*)?6(?:s)?\s*(?:gen\s*\d)?\b|\bsnapdragon\s*(?:®\s*)?6\d\d\b'),
    ('Snapdragon 4 series', r'\bsnapdragon\s*(?:®\s*)?4\s*(?:gen\s*\d)?\b|\bsnapdragon\s*(?:®\s*)?4\d\d\b'),
    ('Dimensity', r'\bdimensity\b'),
    ('MediaTek Helio', r'\bhelio\s*[pg]\s*\d+'),
    ('Exynos', r'\bexynos\b'),
    ('Google Tensor', r'\btensor\s*g?\d\b|\bgoogle\s+tensor\b'),
    ('Apple A-series', r'\bapple\s+a1\d\b(?!\s*(?:pro|max)?\s*(?:chip)?\s*(?:mac|ipad))|\ba1\d\s*(?:pro|bionic)\b'),
    ('Unisoc', r'\bunisoc\b|\btiger\s*t\d{3}\b'),
    ('Kirin', r'\bkirin\b'),
]
_CHIP_C = [(lab, re.compile(rx, I)) for lab, rx in _CHIP_RX]
CHIPSET_ORDER = [lab for lab, _ in _CHIP_RX]


def phone_chipset(text):
    t = text or ''
    for lab, rx in _CHIP_C:
        if rx.search(t):
            if lab == 'Snapdragon 8xx' and re.search(r'snapdragon\s*(?:®\s*)?8\s*(?:elite|gen)', t, I):
                continue
            return [lab]
    return []


_CAM_RX = re.compile(r'(?<![\d.])(\d{1,3}(?:[.,]\d)?)\s*\+?\s*(?:mp|megapixel[s]?|mega\s*pixel[s]?|мп)(?![abd-wyz0-9])', I)


def camera_mp_bucket(text):
    """Highest stated camera megapixel figure (main camera), bucketed."""
    best = None
    for m in _CAM_RX.finditer(text or ''):
        try:
            v = float(m.group(1).replace(',', '.'))
        except ValueError:
            continue
        if 0.3 <= v <= 250 and (best is None or v > best):
            best = v
    if best is None:
        return []
    if best < 13: return ['Under 13 MP']
    if best < 48: return ['13–47 MP']
    if best < 64: return ['48–63 MP']
    if best < 108: return ['64–107 MP']
    return ['108 MP+']


CAMERA_ORDER = ['Under 13 MP', '13–47 MP', '48–63 MP', '64–107 MP', '108 MP+']

_SIM_RX = [
    ('eSIM', r'\be[\s-]?sim\b'),
    ('Dual SIM', r'\bdual[\s-]?sim\b|\bdouble\s+sim\b|\b2\s*sim\b|\bdual\s+nano'),
    ('Single SIM', r'\bsingle[\s-]?sim\b|\b1\s*sim\b'),
]
_SIM_C = [(lab, re.compile(rx, I)) for lab, rx in _SIM_RX]


def sim_type(text):
    t = text or ''
    out = [lab for lab, rx in _SIM_C if rx.search(t)]
    if 'Dual SIM' in out and 'Single SIM' in out:
        out.remove('Single SIM')
    return out


_UNLOCK_RX = re.compile(r'\b(?:unlocked|factory\s+unlocked|sim[\s-]?free|unlocked\s+for\s+all\s+carriers|libre|desbloqueado|sbloccato|entsperrt|ohne\s+simlock|bez\s+simlocka)\b', I)
_LOCKED_RX = re.compile(r'\b(?:carrier[\s-]?locked|network[\s-]?locked|locked\s+to\s+\w+|sim[\s-]?locked|verizon\s+locked|at&t\s+locked|t-mobile\s+locked|sprint\s+locked)\b|\b(?:verizon|at&t|t-mobile|sprint|cricket|boost\s+mobile|metro\s+by\s+t-mobile)\b(?=.*\b(?:locked|prepaid)\b)', I)


def carrier_lock(text):
    t = text or ''
    lk, ul = _LOCKED_RX.search(t), _UNLOCK_RX.search(t)
    if lk and not ul:
        return ['Carrier locked']
    if ul and not lk:
        return ['Unlocked']
    return []


_PHONE_BATT_RX = re.compile(r'(?<![\d.])(\d{1,2}[.,]\d{3}|\d{4,5})\s*mah\b', I)


def phone_battery_bucket(text):
    best = None
    for m in _PHONE_BATT_RX.finditer(text or ''):
        v = int(re.sub(r'[.,]', '', m.group(1)))
        if 1000 <= v <= 30000 and (best is None or v > best):
            best = v
    if best is None:
        return []
    if best < 4000: return ['Under 4,000 mAh']
    if best < 5000: return ['4,000–4,999 mAh']
    if best < 6000: return ['5,000–5,999 mAh']
    return ['6,000 mAh+']


PHONE_BATT_ORDER = ['Under 4,000 mAh', '4,000–4,999 mAh', '5,000–5,999 mAh', '6,000 mAh+']


def phone_screen_bucket(x):
    if x < 6: return 'Under 6"'
    if x < 6.5: return '6–6.4"'
    if x < 6.8: return '6.5–6.7"'
    return '6.8"+'


PHONE_SCREEN_ORDER = ['Under 6"', '6–6.4"', '6.5–6.7"', '6.8"+']


def phone_refresh_bucket(text):
    vals = [int(m.group(1)) for m in HZ_RX.finditer(text or '')]
    vals = [v for v in vals if 30 <= v <= 240]
    if not vals:
        return []
    v = max(vals)
    if v <= 60: return ['60 Hz']
    if v <= 90: return ['90 Hz']
    if v <= 120: return ['120 Hz']
    return ['144 Hz+']


PHONE_REFRESH_ORDER = ['60 Hz', '90 Hz', '120 Hz', '144 Hz+']


# ---------------------------------------------------------------- tablets / e-readers brand, TV smart platform, HDR, curved (stated only)
TABLET_BRANDS = [
    ('Apple', r'\bipad\b'), ('Samsung', r'samsung|galaxy\s+tab'), ('Lenovo', r'lenovo'), ('Xiaomi', r'xiaomi|redmi|poco\s+pad'),
    ('Huawei', r'huawei|matepad'), ('Honor', r'\bhonor\b'), ('Amazon', r'kindle|\bamazon\b'), ('Microsoft', r'\bsurface\b'),
    ('Blackview', r'blackview'), ('Teclast', r'teclast'), ('TCL', r'\btcl\b'), ('Nokia', r'nokia'), ('OnePlus', r'oneplus'),
    ('Realme', r'realme'), ('Oppo', r'\boppo\b'), ('Alldocube', r'alldocube'), ('Chuwi', r'chuwi'), ('Ulefone', r'ulefone'),
    ('Doogee', r'doogee'), ('ZTE', r'\bzte\b|redmagic'), ('reMarkable', r'remarkable'), ('Kobo', r'\bkobo\b'),
    ('PocketBook', r'pocketbook'), ('Onyx Boox', r'\bboox\b'), ('InkBook', r'inkbook'),
]
TABLET_B = _compile_list(TABLET_BRANDS)

_SMART_RX = [
    ('Google TV', r'\bgoogle\s*tv\b'),
    ('Android TV', r'\bandroid\s*tv\b'),
    ('Fire TV', r'\bfire\s*tv\b'),
    ('Roku TV', r'\broku\b'),
    ('Tizen', r'\btizen\b'),
    ('webOS', r'\bweb\s*os\b'),
    ('Smart TV', r'\bsmart\s*tv\b|\bsmart\s*television\b|\bsmart\b(?=\s*(?:4k|uhd|full\s*hd|led|oled|qled)\b)'),
]
_SMART_C = [(lab, re.compile(rx, I)) for lab, rx in _SMART_RX]
SMART_ORDER = [lab for lab, _ in _SMART_RX]


def smart_platform(text):
    t = text or ''
    found = [lab for lab, rx in _SMART_C if rx.search(t)]
    specific = [x for x in found if x != 'Smart TV']
    if specific:
        return specific[:1]
    return found[:1]


_HDR_RX = re.compile(r'\bhdr(?:10\+?|10\s*plus)?\b|dolby\s+vision|\bhlg\b', I)


def hdr(text):
    return ['HDR'] if _HDR_RX.search(text or '') else []


_CURVED_RX = re.compile(r'\bcurved\b|\b\d{3,4}r\b(?=.*(?:curv|monitor|screen))', I)


def curved(text):
    return ['Curved'] if _CURVED_RX.search(text or '') else []

# tablet accessories / services filed under tablets: the device brand they name is compatibility, not the maker
TABLET_ACC_RX = re.compile(
    r'\b(?:case|cases|cover|covers|folio|sleeve|h[üu]?lle|tableth[üu]lle|futrola|kotelo|schutzfolie|glasschutzfolie|displayschutz\w*|'
    r'protector|screen\s*protectors?|tempered|hardness|bracket|befestigung|holder|mount|stand|keyboard|tastatur|pencil|stylus|'
    r'adapter|cable|charger|hub|dock|(?:card|sd)\s*reader|mic|microphone|lavalier|capture|mixer|template|bags?|combo\s+touch|click\s+in|'
    r'apple\s*care|care\s+for\s+enterprise|warranty|skin|pouch|grip)\b', I)


def tablet_accessory(title):
    t = title or ''
    # a tablet sold with its keyboard ('Galaxy Tab S10 Plus 5G + Keyboard | 12GB RAM + 256 GB ROM') is still the tablet
    if re.search(r'\+\s*keyboard\b', t, I) and re.search(r'\d+\s*(?:gb|tb)\b', t, I) \
            and not re.search(r'keyboard\s+(?:folio|case|cover)\b', t, I):
        t = re.sub(r'\+\s*keyboard\b', '', t, flags=I)
    if TABLET_ACC_RX.search(t):
        # 'iPad mini Wi-Fi 256GB with standard glass' / 'Nano-Texture Glass' is a tablet finish
        stripped = re.sub(r'(?:standard|nano[- ]?texture|nanotekstur\w*|nano\s+tekstur\w*)\s+glass|glass\s+with', '', t, flags=I)
        return bool(TABLET_ACC_RX.search(stripped))
    return False

WATCH_GPS_RX = re.compile(r'\bgps\b', I)
WATCH_LTE_RX = re.compile(r'\b(?:lte|cellular|4g|5g)\b', I)
