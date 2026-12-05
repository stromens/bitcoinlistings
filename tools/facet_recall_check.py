#!/usr/bin/env python3
"""Facet recall monitor (zero AI). Runs in the pipeline after build_facets.py.

For every browse leaf and every facet configured for it (tools/build_facets.py LEAF_FACETS):
  stated    items with a value for the facet (from app/public/ps/pf, the per-product index used by search too)
  detected  items where a broad detector regex fires on ALL source text (tools/facet_sources.py: shard title, full
            catalog title, decoded path, brand/type, tags, variant option values)
  recall    stated-and-detected / detected   (items whose own data states the attribute but the facet has no value)
  coverage  stated / items in the leaf, compared with the previous run (logs/facet_recall_prev.json)

Writes logs/facet_recall.json. When any facet's recall is below 90% (with >= 10 detected items) or its coverage drops
by more than 10% relative to the previous run, logs/FACET_RECALL_ALERT is written; tools/health_check.py merges it
into logs/HEALTH_ALERT. Nothing is hidden or changed in the data.
"""
from __future__ import annotations
import collections, datetime as dt, glob, json, os, re, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_facets as bf
import facet_sources as fsrc

PS = os.path.join(ROOT, 'app', 'public', 'ps')
F_DIR = os.environ.get('FACETS_OUT') or os.path.join(PS, 'f')
PF_DIR = os.environ.get('PRODUCT_FACETS_OUT') or os.path.join(PS, 'pf')
LOGS = os.path.join(ROOT, 'logs')
OUT = os.environ.get('FACET_RECALL_OUT') or os.path.join(LOGS, 'facet_recall.json')
PREV = OUT.replace('.json', '_prev.json')
ALERT = os.environ.get('FACET_RECALL_ALERT') or os.path.join(LOGS, 'FACET_RECALL_ALERT')
MIN_RECALL = 0.90
MAX_COV_DROP = 0.10
MIN_DETECTED = 10

I = re.I
OPT_NUM = {
    'size_num': re.compile(r'^(?:w\s*)?(?:2[4-9]|[3-5]\d|60)(?:[.,]5)?(?:\s*[wl])?$', I),
    'shoe_eu': re.compile(r'^(?:eu\s*)?(?:3[4-9]|4\d|5[0-2])(?:[.,]5)?$', I),
    'shoe_us': re.compile(r'^us\s*\d{1,2}(?:[.,]5)?$', I),
    'shoe_uk': re.compile(r'^uk\s*\d{1,2}(?:[.,]5)?$', I),
}
# Broad detectors: deliberately looser than the extractors (they say "the data mentions this attribute").
DETECTORS = {
    'thunderbolt': re.compile(r'thunder\s*bolt|(?<![a-z0-9])tb\s*[345](?![0-9.,]\d)(?![0-9])|(?<![a-z0-9])usb\s*-?\s*4(?:\.0)?(?![0-9a-z])(?!\s*k\b)(?!\s*-?\s*ports?\b)(?![.,]\d)', I),
    'cable_len': re.compile(r'(?<![\w.,/])\d+(?:[.,]\d+)?\s*(?:m|meters?|metres?|cm|ft|feet|foot)\b(?!\s*(?:ah|hz))', I),
    # single letters (s/m/l) are too noisy in titles; count multi-letter size words, 'Size', or bare letter options
    'size': re.compile(r'(?<![a-z0-9])(?:xxs|xs|xl|xxl|xxxl|2xl|3xl|4xl)(?![a-z0-9])|\b(?:size|taille|gr(?:ö|o)ße|talla|taglia)\b', I),
    # numeric sizes count only when labelled ('Size 32', 'EU 42') or given as a bare numeric variant option
    'size_num': re.compile(r'\b(?:size|taille|gr(?:ö|o)ße|talla|taglia)\s*[:\-]?\s*(?:[2-5]\d)(?:[.,]5)?\b', I),
    'shoe_eu': re.compile(r'\b(?:eu|eur)\s*[:\-]?\s*(?:3[4-9]|4\d|5[0-2])(?:[.,]5)?\b', I),
    'shoe_us': re.compile(r'\b(?:us|usa)\s*[:\-]?\s*\d{1,2}(?:[.,]5)?\b', I),
    'shoe_uk': re.compile(r'\buk\s*[:\-]?\s*\d{1,2}(?:[.,]5)?\b', I),
    'gender': re.compile(r"\b(?:women(?:'?s)?|men(?:'?s)?|ladies|unisex|kids?'?|boys?'?|girls?'?|damen|herren|femme|homme|mujer|hombre|dames|heren|junior|youth|children'?s?)\b", I),
    'color': re.compile(r'\b(?:black|white|grey|gray|blue|red|green|yellow|orange|pink|purple|brown|beige|gold|silver|navy|schwarz|weiß|weiss|noir|blanc|negro|blanco|zwart|wit)\b', I),
    'os': re.compile(r'\b(?:windows\s*1[01]|windows|win\s*11|win\s*10|mac\s*os|macos|chrome\s*os|linux|ubuntu|android|ipados|freedos|free\s*dos)\b', I),
    'ram': re.compile(r'\b\d{1,3}\s*gb\s*(?:ddr\d\w*\s*)?(?:ram|memory|lpddr\d\w*)\b|\b(?:ram|memory)\s*[:\-]?\s*\d{1,3}\s*gb\b|\b\d{1,3}\s*gb\s*ddr\d', I),
    # a bare GB/TB is not storage (VRAM on GPUs, RAM kits); count labelled storage, TB, or storage-device words
    'storage': re.compile(r'\b\d+(?:[.,]\d+)?\s*(?:gb|tb)\s*(?:ssd|hdd|nvme|storage|emmc|ufs|pcie)\b|\b(?:ssd|hdd|nvme|storage|emmc|ufs)\s*[:\-]?\s*\d+(?:[.,]\d+)?\s*(?:gb|tb)\b|\b\d+(?:[.,]\d+)?\s*tb\b(?!\s*[345]\b)', I),
    'screen_size': re.compile(r'(?<![\w.])\d{1,2}(?:[.,]\d)?\s*(?:"|”|″|inch|in\b|-inch|zoll)', I),
    'resolution': re.compile(r'\b(?:\d{3,4}\s*[x×]\s*\d{3,4}|fhd|uhd|qhd|wqhd|4k|5k|8k|1080p|1440p|2160p|full\s*hd|wuxga|wqxga|retina)\b', I),
    'refresh': re.compile(r'\b\d{2,3}\s*hz\b', I),
    'cpu': re.compile(r'\b(?:intel|amd|apple\s*m\d|core\s*(?:i[3579]|ultra)|ryzen|celeron|pentium|snapdragon|athlon|xeon)\b', I),
    'connector': re.compile(r'\b(?:usb[\s\-]?c|type[\s\-]?c|usb[\s\-]?a|micro[\s\-]?usb|lightning|hdmi|display\s?port)\b', I),
    'touchscreen': re.compile(r'\btouch\s*screen\b|\btouchscreen\b', I),
    'condition': re.compile(r'\b(?:refurbish(?:ed)?|renewed|used|open[\s-]?box|gebraucht|pre[\s-]?owned)\b', I),
    'movement': re.compile(r'\b(?:automatic|quartz|manual[\s-]?wind(?:ing)?|solar|kinetic|mechanical|eco[\s-]?drive)\b', I),
    'anc': re.compile(r'\b(?:anc|noise[\s-]cancel+ing|noise[\s-]cancel+ation)\b', I),
    'connectivity': re.compile(r'\b(?:wireless|bluetooth|wired)\b', I),
}


def load_pf():
    meta = json.load(open(os.path.join(PF_DIR, 'meta.json')))
    defs = meta['facets']
    per = {}
    for f in glob.glob(os.path.join(PF_DIR, '*.json')):
        if os.path.basename(f) == 'meta.json':
            continue
        for g, ent in json.load(open(f)).items():
            per[int(g)] = {defs[e[0]]['k'] for e in ent}
    return per


def main():
    t0 = dt.datetime.now()
    tree = json.load(open(os.path.join(PS, 'c', 'tree.json')))
    meta = json.load(open(os.path.join(PS, 'meta.json')))
    size = meta['shardSize']
    cat = fsrc.load_catalog(os.path.join(ROOT, 'crawl', 'products'))
    pf = load_pf()
    shards = {}
    rows_out = []
    alerts = []
    prev = {}
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT))
            prev = {(r['leaf'], r['facet']): r for r in old.get('rows', [])}
            shutil.copy2(OUT, PREV)
        except Exception:
            prev = {}
    lookup_stats = collections.Counter()
    for f in sorted(glob.glob(os.path.join(PS, 'c', '*.json'))):
        name = os.path.basename(f)[:-5]
        if name == 'tree':
            continue
        leaf = name.replace('~', '/')
        want = [k for k in bf.facets_for(leaf) if k in DETECTORS]
        if not want or leaf.count('/') < 1:
            continue
        d = json.load(open(f))
        gids = d.get('g') or []
        n = len(gids)
        if not n:
            continue
        det = collections.Counter(); stated = collections.Counter(); both = collections.Counter()
        for g in gids:
            sh, k = divmod(g, size)
            if sh not in shards:
                shards[sh] = json.load(open(os.path.join(PS, 'p', f'{sh}.json')))
            r = shards[sh][k]
            sid = meta['shops'][r[6]].get('id') or ''
            e, how = cat.lookup(sid, r[0], r[1] if len(r) > 1 else '')
            lookup_stats[how] += 1
            src = fsrc.sources(r[0], r[1] if len(r) > 1 else '', e)
            txt = fsrc.full_text(src)
            opts = ' ; '.join(src['options'])
            have = pf.get(g) or set()
            for fk in want:
                rx_ = DETECTORS[fk]
                if fk == 'size':
                    # wearable size stated: a size word in the title, or a letter / one-size variant option
                    fires = bool(re.search(r'(?<!full[\s-])(?<!compact[\s-])(?<!mid[\s-])(?<!full-)\bsize\b|\b(?:xxs|xs|xl|xxl|xxxl|2xl|3xl)\b', txt, I)) or bool(
                        re.search(r'(?:^|\s;\s|\s\|\s)\s*(?:xxs|xs|s|m|l|xl|xxl|xxxl|2xl|3xl|4xl|one size)\s*(?=\s;|\s\||$)', opts, I))
                elif fk == 'cable_len':
                    fires = bool(re.search(r'\b(?:cables?|kabel|c[aâ]ble|cavo|cord|lead|leitung)\b', txt, I)) and bool(rx_.search(txt))
                elif fk in OPT_NUM:
                    fires = bool(rx_.search(txt)) or any(OPT_NUM[fk].match(str(o).strip()) for o in src['options'])
                else:
                    fires = bool(rx_.search(txt))
                st = fk in have
                if fires:
                    det[fk] += 1
                if st:
                    stated[fk] += 1
                if fires and st:
                    both[fk] += 1
        for fk in want:
            rec = both[fk] / det[fk] if det[fk] else None
            cov = stated[fk] / n
            p = prev.get((leaf, fk))
            pcov = p.get('coverage') if p else None
            drop = ((pcov - cov) / pcov) if pcov else None
            row = {'leaf': leaf, 'facet': fk, 'items': n, 'stated': stated[fk], 'detected': det[fk],
                   'stated_and_detected': both[fk], 'recall': round(rec, 4) if rec is not None else None,
                   'coverage': round(cov, 4), 'prev_coverage': pcov, 'coverage_drop': round(drop, 4) if drop is not None else None}
            flags = []
            if rec is not None and det[fk] >= MIN_DETECTED and rec < MIN_RECALL:
                flags.append('recall<90%')
            if drop is not None and drop > MAX_COV_DROP and stated[fk] + (p.get('stated') or 0) > 0:
                flags.append('coverage drop>10%')
            row['flags'] = flags
            if flags:
                alerts.append(row)
            rows_out.append(row)
    now = dt.datetime.now().astimezone().isoformat(timespec='seconds')
    out = {'at': now, 'f_dir': F_DIR, 'pf_dir': PF_DIR, 'min_recall': MIN_RECALL, 'max_coverage_drop': MAX_COV_DROP,
           'catalog_lookup': dict(lookup_stats), 'alerts': len(alerts), 'rows': rows_out}
    json.dump(out, open(OUT + '.tmp', 'w'), ensure_ascii=False, indent=1)
    os.replace(OUT + '.tmp', OUT)
    if alerts:
        lines = [f'FACET_RECALL_ALERT {now}'] + [
            f"- {a['leaf']} / {a['facet']}: " + ', '.join(a['flags']) +
            f" (recall {a['recall'] if a['recall'] is not None else '-'}, stated {a['stated']}/{a['items']}, detected {a['detected']}" +
            (f", prev coverage {a['prev_coverage']}" if a['prev_coverage'] is not None else '') + ')'
            for a in alerts]
        open(ALERT, 'w').write('\n'.join(lines) + '\n')
    elif os.path.exists(ALERT):
        os.remove(ALERT)
    print(f'facet recall check: {len(rows_out)} leaf/facet rows, {len(alerts)} alerts -> {OUT} ({(dt.datetime.now() - t0).seconds}s)')
    for a in alerts[:40]:
        print('  ALERT', a['leaf'], a['facet'], a['flags'], 'recall', a['recall'], 'stated', a['stated'], 'detected', a['detected'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
