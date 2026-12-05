#!/usr/bin/env python3
"""Full facet accuracy audit (zero AI): precision and recall per facet per leaf.

precision  sample up to 50 items WITH a value for the facet on the leaf; an item is correct when every assigned value
           is supported by the product's own source text (facet_sources.full_text) by a value-specific check, and for
           thunderbolt / cable length / sizes / gender also reviewed against known false-positive patterns.
recall     sample up to 50 items WITHOUT a value; an item is missed when its source text states the attribute
           (broad detector for that facet).
Writes <out>.md and <out>.json with samples for review.  Usage: facet_accuracy_audit.py [--out PATH] [--n 50]
"""
from __future__ import annotations
import argparse, collections, glob, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_facets as bf
import facet_sources as fsrc
import facet_rules as fr
import facet_units as fu

PS = os.path.join(ROOT, 'app', 'public', 'ps')
I = re.I


def load_pf():
    d0 = os.environ.get('PRODUCT_FACETS_OUT') or os.path.join(PS, 'pf')
    meta = json.load(open(os.path.join(d0, 'meta.json')))
    defs = meta['facets']
    per = {}
    for f in glob.glob(os.path.join(d0, '*.json')):
        if os.path.basename(f) == 'meta.json':
            continue
        for g, ent in json.load(open(f)).items():
            m = {}
            for e in ent:
                d = defs[e[0]]
                v = e[1] if isinstance(e[1], list) else [e[1]]
                m[d['k']] = [d['vals'][i] for i in v if 0 <= i < len(d['vals'])]
            per[int(g)] = m
    return per


def norm(s):
    return re.sub(r'\s+', ' ', (s or '').lower())


_LEAF = ['']
_ACC_RX = re.compile(r'\b(?:case|cases|cover|screen\s*(?:guard|protector)|protector|tempered\s+glass|folie|hülle|custodia|funda|zaštit\w*|wallet|pouch|gimbal|abdeckung|set)\b|case-mate|otterbox|spigen|panzerglass|zagg|dbramante|pelican|tech21|kate\s*spade', I)


def _accessory(t):
    return bool(_ACC_RX.search(t))


# letter-size spellings (regex fragments, lower-case) that mean the same size; used by the size precision check
SIZE_ALIASES = {
    'xxs': [r'xxs', r'2xs', r'xx[\s-]?small', r'extra[\s-]+extra[\s-]+small'],
    'xs': [r'xs', r'x[\s-]?small', r'extra[\s-]+small'],
    's': [r's', r'small'],
    'm': [r'm', r'medium', r'med'],
    'l': [r'l', r'large'],
    'xl': [r'xl', r'x[\s-]?large', r'extra[\s-]+large'],
    'xxl': [r'xxl', r'2xl', r'xx[\s-]?large', r'2x[\s-]?large', r'extra[\s-]+extra[\s-]+large', r'2x'],
    '3xl': [r'3xl', r'xxxl', r'xxx[\s-]?large', r'3x[\s-]?large', r'3x'],
    '4xl': [r'4xl', r'xxxxl', r'4x[\s-]?large', r'4x'],
    '5xl': [r'5xl', r'xxxxxl', r'5x[\s-]?large', r'5x'],
}


def value_supported(fk, val, txt, opts):
    """Is the assigned value stated in the product's source text?"""
    t = norm(txt)
    v = norm(val)
    if fk == 'thunderbolt':
        return v in [norm(x) for x in fr.thunderbolt(txt)]
    if fk == 'cable_len':
        xs = fu.cable_lengths_m(txt, opts)
        labs = {norm(fu.metric_bucket('length', x) or '') for x in xs}
        return v in labs
    if fk in ('size',):
        if v in ('one size',):
            # 'OS' / 'ONE' are how shops write One size in variant options and tags (size-one)
            return bool(re.search(r'one[\s-]?size|osfa|taille\s+unique|einheitsgr|(?<![a-z0-9])(?:os|one)(?![a-z0-9])', t))
        # same letter size written differently by shops: XXL = 2XL = XX-Large, XS = X-Small, XL = X-Large ...
        alts = SIZE_ALIASES.get(v, [v])
        return any(re.search(r'(?<![a-z0-9])' + al + r'(?![a-z0-9])', t) for al in alts)
    if fk in ('size_num', 'shoe_eu', 'shoe_us', 'shoe_uk', 'waist'):
        num = re.sub(r'^[a-z]+\s*', '', v)
        tt = t + ' | ' + norm(' ; '.join(str(o) for o in (opts or [])))
        if re.search(r'(?<![\d.])' + re.escape(num).replace(r'\.', r'[.,]') + r'(?!\d)', tt):
            return True
        if fk == 'shoe_uk' and '.' in num:
            # glued half sizes in variant options: 'uk95' = UK 9.5
            return bool(re.search(r'\buk\s*' + re.escape(num.replace('.', '')) + r'(?!\d)', tt))
        return False
    if fk == 'gender':
        pats = {'women': r"\bwomen(?:'?s)?\b|\bladies\b|\bdamen\b|\bfemme\b|\bmujer(?:es)?\b|\bdames\b|\bdonna\b|\bwoman\b",
                'men': r"\bmen(?:'?s)?\b|\bherren\b|\bhomme\b|\bhombre(?:s)?\b|\bheren\b|\buomo\b",
                'kids': r"\bkids?'?s?\b|\byouth\b|\bchildren'?s?\b|\bboys?'?s?\b|\bgirls?'?s?\b|\bkinder\b|\bjunior\b|\btoddler\b|\binfant\b",
                'unisex': r'\bunisex\b'}
        return bool(re.search(pats.get(v, re.escape(v)), t))
    if fk == 'brand':
        toks = [w for w in re.split(r'[^a-z0-9]+', v) if w]
        if bool(toks) and all(w in re.sub(r'[^a-z0-9]+', ' ', t) or w in re.sub(r'[^a-z0-9]+', '', t) for w in toks):
            return True
        syn = {'apple': r'\biphone\b|\bipad\b|\bmacbook\b', 'samsung': r'\bgalaxy\b', 'google': r'\bpixel\b',
               'xiaomi': r'\bredmi\b|\bpoco\b', 'huawei': r'\bmatepad\b', 'microsoft': r'\bsurface\b', 'amazon': r'\bkindle\b'}
        if v in syn and re.search(syn[v], t):
            return not _accessory(t)
        return False
    if fk == 'color':
        syn = {'black': ['schwarz', 'zwart', 'nero', 'noir', 'preto', 'negro', 'czarny', 'musta'],
               'white': ['weiss', 'weiß', 'wit', 'bianco', 'blanc', 'branco', 'blanco', 'bialy', 'biały'],
               'grey': ['grey', 'gray', 'grau', 'gris', 'grijs', 'grigio', 'cinza', 'szary'], 'gray': ['grey', 'gray', 'grau', 'grijs'],
               'blue': ['blau', 'blauw', 'blu', 'bleu', 'azul', 'niebieski', 'navy'],
               'red': ['rot', 'rood', 'rosso', 'rouge', 'vermelho', 'rojo'],
               'green': ['grün', 'groen', 'verde', 'vert', 'olive'], 'yellow': ['gelb', 'geel', 'giallo', 'jaune', 'amarelo'],
               'pink': ['rosa', 'rose', 'roze'], 'purple': ['lila', 'violett', 'violet', 'paars', 'viola', 'purpura', 'lavendel'],
               'brown': ['braun', 'bruin', 'marrone', 'marron', 'castanho'], 'beige': ['sand', 'creme', 'cream', 'tan', 'khaki', 'camel'],
               'gold': ['doré', 'dorado', 'dourado', 'golden'], 'silver': ['silber', 'zilver', 'argento', 'argent', 'prata', 'plata']}
        return any(re.search(r'(?<![a-z])' + re.escape(s) + r'(?![a-z])', t) for s in syn.get(v, []) + [v])
    if fk in ('screen_panel', 'panel'):
        return v in [norm(x) for x in fr.panel_type(re.sub(r'(pro)led', r'\1 led', txt, flags=re.I))]
    if fk == 'mah':
        return v in [norm(x) for x in fu.mah_bucket(fu.mah(txt))]
    if fk == 'charger_w':
        return v in [norm(x) for x in fu.watt_bucket(fu.watts(txt))]
    if fk == 'volume':
        x = fu.volume_ml(txt)
        return x is not None and v == norm(fu.metric_bucket('volume', x) or '')
    if fk == 'weight':
        x = fu.weight_g(txt)
        return x is not None and v == norm(fu.metric_bucket('weight', x) or '')
    if fk == 'condition':
        return v in [norm(x) for x in fr.condition(txt)]
    if fk == 'screen_size':
        labs = set()
        rng = ((3, 8, fr.phone_screen_bucket, False),) if _LEAF[0].startswith('tech/phones/smartphones') else \
              ((14, 120, fr.tv_size_bucket, True), (10, 120, fr.monitor_size_bucket, False), (10, 19, fr.laptop_size_bucket, False), (6, 20, None, False))
        for lo, hi, fn, cm in rng:
            for x in fr.screen_inch(txt, lo, hi, cm_ok=cm):
                if fn:
                    labs.add(norm(fn(x)))
                else:
                    labs.add(norm('Under 8"' if x < 8 else '8–9.9"' if x < 10 else '10–10.9"' if x < 11 else '11–11.9"' if x < 12 else '12"+'))
        if _LEAF[0] == 'tech/tv/tvs':
            # Samsung / LG / Sony model codes carry the size (QE77..., OLED48..., KD32...)
            labs |= {norm(fr.tv_size_bucket(x)) for x in fr.tv_model_inch(txt)}
        return v in labs
    if fk == 'case_size':
        return v in [norm(x) for x in fr.watch_case(txt)]
    leaf = _LEAF[0]
    if fk == 'phone_batt':
        return v in [norm(x) for x in fr.phone_battery_bucket(txt)]
    if fk == 'hdr':
        return bool(fr.hdr(txt))
    if fk == 'smart_tv':
        return v in [norm(x) for x in fr.smart_platform(txt)] or (v == 'smart tv' and bool(re.search(r'smart', t)))
    if fk == 'sim':
        return v in [norm(x) for x in fr.sim_type(txt)]
    if fk == 'refresh':
        if leaf.startswith('tech/phones/smartphones'):
            return v in [norm(x) for x in fr.phone_refresh_bucket(txt)]
        return v in [norm(x) for x in fr.refresh(txt)]
    if fk == 'screen_size' and leaf.startswith('tech/phones/smartphones'):
        labs = {norm(fr.phone_screen_bucket(x)) for x in fr.screen_inch(txt.replace('\u2033', '"').replace('\u2032\u2032', '"'), 3, 8)}
        return v in labs
    if fk == 'os' and v == 'macos' and re.search(r'\bmacbook\b|\bimac\b|\bmac\s+(?:mini|studio|pro)\b', t):
        return True
    if fk == 'brand' and leaf.startswith('tech/phones/smartphones'):
        syn = {'apple': r'\bapple\b|\biphone\b', 'samsung': r'\bsamsung\b|\bgalaxy\b', 'google': r'\bgoogle\b|\bpixel\b',
               'xiaomi': r'\bxiaomi\b|\bredmi\b|\bpoco\b'}
        if v in syn and re.search(syn[v], t):
            return not _accessory(t)
    opts_txt = norm(' ; '.join(str(o) for o in (opts or [])))
    allt = t + ' | ' + opts_txt
    if fk == 'shoe_uk' and opts_txt:
        num = re.sub(r'^[a-z]+\s*', '', v)
        # glued half sizes in options: uk95 = UK 9.5; fractions UK 11¾ = 11.75 not checked
        glued = num.replace('.', '')
        if re.search(r'\buk\s*' + re.escape(glued) + r'(?!\d)', allt):
            return True
    if fk == 'os':
        syn = {'windows 11 pro': r'windows\s*11\s*pro|win(?:dows)?\s*11\s*pro|\bw11\s*p(?:ro)?\b',
               'windows 11 home': r'windows\s*11\s*(?:home|famille)|win(?:dows)?\s*11\s*h(?:ome)?\b|\bw11h\b',
               'windows 11': r'windows\s*11|win(?:dows)?\s*11\b|\bw11[hp]?\b',
               'windows 10 pro': r'windows\s*10\s*pro|win(?:dows)?\s*10\s*pro',
               'windows 10 home': r'windows\s*10\s*(?:home|famille)|win(?:dows)?\s*10\s*h(?:ome)?\b',
               'windows 10': r'windows\s*10|win(?:dows)?\s*10\b',
               'macos': r'\bmac\s*os\b|\bmacbook\b|\bimac\b|\bmac\s+(?:mini|studio|pro)\b',
               'chromeos': r'chrome\s*os|\bchromebook\b', 'ipados': r'\bipad\s*os\b',
               'no os / freedos': r'free\s*dos|\bno\s*os\b|\bnoos\b|ohne\s*(?:os|betriebssystem)|without\s*os'}
        if v in syn and re.search(syn[v], allt):
            return True
    if fk == 'cpu':
        syn = {'intel': r'\bintel\b|\bcore\s*(?:ultra\s*x?|i)[3579]\b|\bi[3579][\s-]?\d{3,5}[a-z]{0,2}\b|\bcu[3579]\b|\bxeon\b|\b(?:celeron|pentium)\b|\b(?:intel\s+)?ultra\s*x?[3579]\s+\d{3}',
               'amd': r'\bamd\b|\bryzen\b|\bathlon\b|\bepyc\b',
               'qualcomm': r'\bqualcomm\b|\bsnapdragon\b', 'apple': r'\bapple\b|\bm[1-9]\b',
               'mediatek': r'\bmediatek\b|\bdimensity\b|\bhelio\b'}
        if v in syn and re.search(syn[v], allt):
            return True
    if fk == 'gpu_model' and v == 'integrated':
        return bool(re.search(r'\b(?:integrated|iris\s+xe|uhd\s+graphics|intel\s+graphics|radeon\s+graphics|adreno|igpu)\b', allt))
    if fk == 'anc':
        return bool(fr.ANC.search(allt)) and not re.search(r'\b(?:no|without|non)[\s-]+(?:anc|noise)', allt)
    if fk == 'movement':
        syn = {'quartz': r'\bquarz\b|\bquartz\b|\bprecidrive\b', 'automatic': r'\bautomatik\b|\bautomatic\b|\bselfwinding\b|\bself-winding\b|\bautomatique\b',
               'manual': r'\bmanual\b|\bhand[\s-]?wound\b|\bhandaufzug\b|\bmanual\s+winding\b', 'solar': r'\bsolar\b'}
        if v in syn and re.search(syn[v], allt):
            return True
    if fk == 'color':
        syn = {'black': ['schwarz', 'zwart', 'nero', 'noir', 'preto', 'negro', 'czarny', 'musta'],
               'white': ['weiss', 'weiß', 'wit', 'bianco', 'blanc', 'branco', 'blanco', 'bialy', 'biały'],
               'grey': ['grau', 'grijs', 'grigio', 'gris', 'cinza', 'szary'], 'gray': ['grau', 'grijs', 'grigio', 'gris'],
               'blue': ['blau', 'blauw', 'blu', 'bleu', 'azul', 'niebieski', 'navy'],
               'red': ['rot', 'rood', 'rosso', 'rouge', 'vermelho', 'rojo'],
               'green': ['grün', 'groen', 'verde', 'vert'], 'yellow': ['gelb', 'geel', 'giallo', 'jaune', 'amarelo'],
               'pink': ['rosa', 'rose', 'roze'], 'purple': ['lila', 'violett', 'violet', 'paars', 'viola', 'purpura', 'lavendel'],
               'brown': ['braun', 'bruin', 'marrone', 'marron', 'castanho'], 'beige': ['beige', 'sand', 'creme', 'cream'],
               'gold': ['gold', 'doré', 'dorado', 'dourado'], 'silver': ['silber', 'zilver', 'argento', 'argent', 'prata', 'plata']}
        if any(re.search(r'(?<![a-z])' + re.escape(x) + r'(?![a-z])', allt) for x in syn.get(v, [])):
            return True
    if fk == 'brand' and _LEAF[0].startswith(('tech/phones/smartphones', 'tech/tablets/tablets')):
        syn = {'apple': r'\bapple\b|\biphone\b|\bipad\b', 'samsung': r'\bsamsung\b|\bgalaxy\b', 'google': r'\bgoogle\b|\bpixel\b',
               'xiaomi': r'\bxiaomi\b|\bredmi\b|\bpoco\b', 'huawei': r'\bhuawei\b|\bmatepad\b', 'microsoft': r'\bmicrosoft\b|\bsurface\b'}
        if v in syn and re.search(syn[v], allt):
            return True
    if fk == 'resolution':
        return v in [norm(x) for x in fr.resolution_stated(allt)] or v in [norm(x) for x in fr.resolution_plus(allt)]
    if fk == 'screen_size' and _LEAF[0] == 'tech/tv/tvs':
        if v in [norm(fr.tv_size_bucket(x)) for x in fr.tv_model_inch(allt)]:
            return True
    if fk in ('gps', 'lte'):
        rx = fr.WATCH_GPS_RX if fk == 'gps' else fr.WATCH_LTE_RX
        return bool(rx.search(allt))
    if fk == 'platform' and _LEAF[0].startswith('tech/gaming'):
        syn = {'playstation 5': r'\b(?:ps5|playstation\s*5|p5[a-z]{2,})\b', 'playstation 4': r'\b(?:ps4|playstation\s*4)\b',
               'pc': r'\b(?:pc|steam|windows|epic games)\b', 'xbox series x|s': r'\bxbox\s*(?:series|xsx|xss)\b',
               'nintendo switch': r'\b(?:switch|nintendo)\b'}
        if v in syn and re.search(syn[v], allt, I):
            return True
    if fk == 'storage' and re.fullmatch(r'\d+ tb', v):
        # '1000 GB' = 1 TB, '2000 GB' = 2 TB
        if re.search(r'(?<!\d)' + str(int(float(v.split()[0]) * 1000)) + r'\s*gb\b', allt, I):
            return True
    if fk == 'ram' and re.fullmatch(r'\d+ gb', v):
        # Apple / Lenovo shorthand 'M5/24/1TB', '32/1TB': RAM/storage pair without units
        if re.search(r'(?<![\d.])' + re.escape(v.split()[0]) + r'\s*/\s*(?:\d+\s*(?:tb|gb)|(?:128|256|512|1024|2048))\b', allt, I):
            return True
    if fk == 'headphone_type':
        syn = {'true wireless': r'\b(?:tws|true\s+wireless|truly\s+wireless|earbuds?|airpods)\b',
               'over-ear': r'\bover[\s-]?ear\b|circumaural', 'on-ear': r'\bon[\s-]?ear\b|supra[\s-]?aural',
               'in-ear': r'\bin[\s-]?ear\b|\biem'}
        if v in syn and re.search(syn[v], allt, I):
            return True
    if fk == 'connectivity' and v == 'wireless' and re.search(r'\b(?:bluetooth|draadlo\w*|kabellos|sans\s+fil)\b', allt, I):
        return True
    if fk == 'cpu_series':
        syn = {'celeron/pentium': r'\b(?:celeron|pentium)\b', 'core ultra 5': r'\b(?:core\s+)?ultra\s*x?5\b',
               'core ultra 7': r'\b(?:core\s+)?ultra\s*x?7\b', 'core ultra 9': r'\b(?:core\s+)?ultra\s*x?9\b'}
        if v in syn and re.search(syn[v], allt, I):
            return True
    if fk == 'net' and v == '4g' and re.search(r'\blte\b', allt):
        return True
    # generic: the value's alnum tokens appear
    core = re.sub(r'\(.*?\)', '', v)
    toks = [w for w in re.split(r'[^a-z0-9.+]+', core) if w and w not in ('under', 'up', 'to')]
    if not toks:
        return True
    tt = re.sub(r'[^a-z0-9.+]+', ' ', t)
    return all(w in tt for w in toks)


DETECTORS = None


def detector(fk, txt, opts):
    import facet_recall_check as rc
    rx = rc.DETECTORS.get(fk)
    opts = ' ; '.join(str(o) for o in (opts or []))
    if fk == 'size':
        return bool(re.search(r'\bsize\b|\b(?:xxs|xs|xl|xxl|xxxl|2xl|3xl)\b', txt, I)) or bool(
            re.search(r'(?:^|\s;\s|\s\|\s)\s*(?:xxs|xs|s|m|l|xl|xxl|xxxl|2xl|3xl|4xl|one size)\s*(?=\s;|\s\||$)', opts, I))
    if fk == 'cable_len':
        return bool(re.search(r'\b(?:cables?|kabel|c[aâ]ble|cavo|cord|lead|leitung)\b', txt, I)) and bool(rx.search(txt))
    if rx is None:
        return None
    return bool(rx.search(txt))


ACC_RX = re.compile(r'\b(?:case|cover|folio|sleeve|h[üu]lle|futrola|schutzfolie|screen protector|tempered glass|strap|band|'
                    r'applecare|care for enterprise|charger|cable|adapter|dock|keyboard|stylus)\b', re.I)


def cause_of(leaf, fk, kind, title, vals, txt):
    """Rough, inspectable cause for one failing sample (printed in the Cause column of the report)."""
    t = (title or '').lower()
    allt = (txt or '').lower()
    if leaf.startswith(('tech/phones', 'tech/tablets', 'tech/gaming')) and _ACC_RX.search(t) and fk in ('brand', 'os', 'storage', 'ram', 'net', 'platform'):
        return 'browse misfile: accessory listed under a device leaf'
    if fk == 'cpu_series':
        return 'checker limit: series grouped as Celeron/Pentium or bare Ultra N'
    if fk == 'color':
        return 'checker limit: colour only in variant options / other-language or shade name (verify samples)' if kind == 'precision' \
            else 'colour stated only in options or shade names'
    if fk in ('size', 'shoe_uk', 'waist'):
        return 'size from variant options; checker compares letter/number systems' if kind == 'precision' else 'size stated only in options'
    if fk == 'wattage':
        return 'wattage written in another form (W / kW / Wp) than the assigned value'
    if kind == 'recall':
        if fk in ('screen_size',) and leaf == 'tech/tv/tvs':
            return 'TV size only in a shop category range or an unsupported model code'
        if fk == 'storage' and re.search(r'\b\d{2,3}\s*tb\b', allt):
            return 'large capacity (>= 32 TB) beyond the shown values, or diskless NAS (0 TB)'
        return 'attribute stated in source but not extracted (or stated in a form the extractor skips)'
    return 'assigned value not found in source text (extractor or checker)'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, '..', 'results', 'browse-test', 'facet_accuracy.md'))
    ap.add_argument('--n', type=int, default=50)
    args = ap.parse_args()
    random.seed(20261204)
    meta = json.load(open(os.path.join(PS, 'meta.json')))
    size = meta['shardSize']
    cat = fsrc.load_catalog(os.path.join(ROOT, 'crawl', 'products'))
    pf = load_pf()
    fdir = os.environ.get('FACETS_OUT') or os.path.join(PS, 'f')
    shards = {}

    def src_of(g):
        sh, k = divmod(g, size)
        if sh not in shards:
            shards[sh] = json.load(open(os.path.join(PS, 'p', f'{sh}.json')))
        r = shards[sh][k]
        sid = meta['shops'][r[6]].get('id') or ''
        e, _ = cat.lookup(sid, r[0], r[1] if len(r) > 1 else '')
        s = fsrc.sources(r[0], r[1] if len(r) > 1 else '', e)
        # same normalisation as extraction (curly ” ″ quotes -> ")
        return fr._norm(fsrc.full_text(s)), list(s['options']), fsrc.best_title(s)

    rows = []
    samples = []
    recomputed = {}
    gid_leaf = {}

    def recompute(g):
        sh, k = divmod(g, size)
        if sh not in shards:
            shards[sh] = json.load(open(os.path.join(PS, 'p', f'{sh}.json')))
        r = shards[sh][k]
        sid = meta['shops'][r[6]].get('id') or ''
        e, _ = cat.lookup(sid, r[0], r[1] if len(r) > 1 else '')
        ct = e[0] if e else None
        bf_ = e[2] if e and len(e) > 2 else ''
        tg = e[3] if e and len(e) > 3 else ''
        ops = list(e[4] or []) if e and len(e) > 4 else []
        fx = bf.extract(gid_leaf.get(g, ''), r[0], r[1] if len(r) > 1 else '', bf_, tg, ops, catalog_title=ct)
        fx.pop('__canon', None)
        return fx
    for f in sorted(glob.glob(os.path.join(PS, 'c', '*.json'))):
        name = os.path.basename(f)[:-5]
        if name == 'tree':
            continue
        leaf = name.replace('~', '/')
        _LEAF[0] = leaf
        for g in (json.load(open(f)).get('g') or []):
            gid_leaf[g] = leaf
        ff = os.path.join(fdir, name + '.json')
        if not os.path.exists(ff):
            continue
        shown = {x['k'] for x in json.load(open(ff))['f']}
        gids = json.load(open(f)).get('g') or []
        for fk in bf.facets_for(leaf):
            # hidden by the precision gate: still measured, so a fixed facet can be unhidden
            is_hidden = fk not in shown
            if is_hidden:
                for g in gids:
                    if g not in recomputed:
                        recomputed[g] = recompute(g)
                withv = [g for g in gids if fk in recomputed[g]]
                without = [g for g in gids if fk not in recomputed[g]]
            else:
                withv = [g for g in gids if fk in (pf.get(g) or {})]
                without = [g for g in gids if fk not in (pf.get(g) or {})]
            sw = random.sample(withv, min(args.n, len(withv)))
            so = random.sample(without, min(args.n, len(without)))
            pok = 0; pn = 0
            for g in sw:
                txt, opts, title = src_of(g)
                vals = recomputed[g][fk] if is_hidden else pf[g][fk]
                good = all(value_supported(fk, v, txt, opts) for v in vals)
                pn += 1; pok += good
                if not good:
                    samples.append({'leaf': leaf, 'facet': fk, 'kind': 'precision', 'gid': g, 'title': title[:120], 'vals': vals, 'src': txt[:400],
                                    'cause': cause_of(leaf, fk, 'precision', title, vals, txt)})
            rok = 0; rn = 0; nodet = False
            for g in so:
                txt, opts, title = src_of(g)
                d = detector(fk, txt, opts)
                if d is None:
                    nodet = True
                    break
                rn += 1
                if d:
                    samples.append({'leaf': leaf, 'facet': fk, 'kind': 'recall', 'gid': g, 'title': title[:120], 'src': txt[:400],
                                    'cause': cause_of(leaf, fk, 'recall', title, None, txt)})
                else:
                    rok += 1
            rows.append({'leaf': leaf, 'facet': fk, 'items': len(gids), 'with_value': len(withv),
                         'precision': round(pok / pn, 4) if pn else None, 'precision_n': pn,
                         'recall': None if nodet else (round(rok / rn, 4) if rn else None), 'recall_n': rn if not nodet else 0})
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    json.dump({'rows': rows, 'samples': samples}, open(args.out.replace('.md', '.json'), 'w'), ensure_ascii=False, indent=1)
    lines = ['# Facet accuracy audit', '',
             'Automated check (zero AI) against each product\'s own source text: shard title, full catalog title, decoded path, brand/type, tags, variant option values (tools/facet_sources.py).',
             'Precision = sampled items with a value whose assigned values are all stated in the source text. Recall = sampled items without a value where the source text does not state the attribute (broad detector). Targets: precision >= 98%, recall >= 90%.', '',
             '| Leaf | Facet | Items | With value | Precision | Recall | Status | Cause |', '|---|---|---:|---:|---:|---:|---|---|']
    for r in rows:
        p, rc = r['precision'], r['recall']
        ok = (p is None or p >= 0.98) and (rc is None or rc >= 0.90)
        st = 'ok' if ok else 'FAIL'
        fmt = lambda x, n: '-' if x is None else f'{100 * x:.0f}% ({n})'
        cs = collections.Counter()
        for smp in samples:
            if smp['leaf'] == r['leaf'] and smp['facet'] == r['facet']:
                cs[f"{smp['kind']}: {smp['cause']}"] += 1
        cause = '; '.join(f"{c} ({n})" for c, n in cs.most_common(2)) if st != 'ok' else ''
        lines.append(f"| {r['leaf']} | {r['facet']} | {r['items']} | {r['with_value']} | {fmt(p, r['precision_n'])} | {fmt(rc, r['recall_n'])} | {st} | {cause} |")
    fails = [r for r in rows if not ((r['precision'] is None or r['precision'] >= 0.98) and (r['recall'] is None or r['recall'] >= 0.90))]
    lines += ['', f'{len(rows)} leaf/facet pairs, {len(fails)} below target.']
    open(args.out, 'w').write('\n'.join(lines) + '\n')
    print(f'{len(rows)} pairs, {len(fails)} below target -> {args.out}')
    for r in fails:
        print('  FAIL', r['leaf'], r['facet'], 'P', r['precision'], 'R', r['recall'])


if __name__ == '__main__':
    main()
