#!/usr/bin/env python3
"""Build app/lib/search/xlang-dict.json: the static cross-language dictionary used by lib/search/xlang.ts.
Zero AI. Offline only (never run by the pipeline). Inputs:
  - Wiktionary via kaikki.org raw-wiktextract-data.jsonl.gz, pre-filtered by work/xlang-build/filter2.py into
    en_all.jsonl (English entries + translation tables) and forms_all.jsonl (foreign nouns/adjectives: plurals + English glosses)
  - wordfreq (open word-frequency data) for false-friend checks
  - tools/xlang_curated.json (hand-checked shop/bitcoin terms, exclusions, blocks)
  - product title vocabulary from app/public/ps/p/*.json (which English words matter, which foreign forms occur)
usage: python3 tools/build_xlang.py work/xlang-build"""
import _paths  # noqa: E402
import json, os, re, sys, glob, collections
import orjson
from wordfreq import zipf_frequency
HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from write_product_search import tokens  # same normalize + stem as engine.ts tokens()

SRC = sys.argv[1] if len(sys.argv) > 1 else (_paths.WORK_S + '/xlang-build')
VERSION = 'xlang-2026-11-27.1'
LANGS = ['es', 'de', 'fr', 'it', 'pt', 'nl', 'sv', 'cs', 'pl', 'tr', 'id', 'ru', 'sw', 'vi', 'zh', 'ja', 'ko', 'hi', 'ar', 'bn', 'ur', 'mr', 'te', 'ta']
WF = {l for l in LANGS + ['en'] if l not in ('sw', 'mr', 'te')}
CJK = {'zh', 'ja', 'ko'}
N_TOP = int(os.environ.get('XL_TOP', '6000'))

syn_ts = open(f'{B}/app/lib/search/synonyms.ts', encoding='utf8').read()
m = re.search(r"STOPWORDS = new Set\(\('(.*?)' \+\s*'(.*?)'\)", syn_ts, re.S)
STOP = set((m.group(1) + ' ' + m.group(2)).split())

def key(s):
    """normalized key as the engine sees a query: tokens minus stopwords; '' if more than 2 content words"""
    t = [x for x in tokens(s) if x not in STOP] or tokens(s)
    return ' '.join(t) if 0 < len(t) <= 2 else ''

cur = json.load(open(f'{HERE}/xlang_curated.json', encoding='utf8'))
EXCL = set(cur['exclude_en'])
BLOCK = set(cur['block'])
HINT_ONLY = set(cur.get('hint_only', []))

# --- vocabulary that matters: product title words + curated shop vocab -------------------------------------------
title_df = collections.Counter()
for f in glob.glob(f'{B}/app/public/ps/p/*.json'):
    for rec in json.load(open(f, encoding='utf8')):
        tt = tokens(rec[0] or '')
        for t in set(tt + [tt[i] + ' ' + tt[i + 1] for i in range(len(tt) - 1)]):
            title_df[t] += 1
top_en = [t for t, n in title_df.most_common(60000) if ' ' not in t and re.fullmatch(r'[a-z]{3,}', t) and t not in STOP][:N_TOP]
shop_vocab = set()
for g in re.findall(r"\[([^\[\]]*)\]", syn_ts.split('BROADER')[0]):
    for w in re.findall(r"'([^']+)'", g): shop_vocab.add(key(w))
si = json.load(open(f'{B}/app/data/search-index.json', encoding='utf8'))
for k in (si.get('broad') or {}): shop_vocab.add(key(k))
for t in (si.get('taxo') or []):
    for w in re.split(r'[/_ &-]+', t): shop_vocab.add(key(w))
shop_vocab.discard('')

POS_SENSE = re.compile(r'\b(food|foods|drink|beverage|dish|meal|eaten|edible|flesh|meat|fruit|vegetable|dairy|bean|beans|sweet|confection|baked|cooking|spice|herb|seasoning|liquor|alcoholic|'
                       r'cloth|clothing|garment|worn|wear|wearing|footwear|foot|feet|head|hat|jewel\w*|precious|finger|neck|wrist|ear|timepiece|'
                       r'device|apparatus|electronic|computer|machine|tool|instrument|appliance|gadget|container|vessel|receptacle|bag|money|purse|'
                       r'paper|printed|written|publication|toy|game|furniture|cosmetic|soap|perfume|medicine|supplement|vitamin|battery|cable|'
                       r'vehicle|bicycle|car|flower|metal|gold|silver|fabric|textile|leather|wood|product|gem|gemstone|stone|mineral|crystal|alloy|material|substance|liquid|'
                       r'lamp|lighting|illumination|loudspeaker|audio|sound|vessel|cup|glass|mirror|ornament|decoration|decorative|accessory|utensil|implement|equipment|'
                       r'kitchen|household|garden|sport|sports|exercise|bed|bedding|room|wall|floor|light|fixture|candle|wax|oil|cream|lotion|skin|hair|body|'
                       r'animal|pet|dog|cat|bird|horse|tobacco|smoking|cigar|weapon|firearm|gun|ammunition|knife|blade|paint|painting|picture|image|poster|map|'
                       r'music|musical|record|recording|software|program|data|storage|memory|screen|display|camera|lens|photograph|printer|keyboard|telephone|phone|'
                       r'card|ticket|voucher|coin|currency|art|craft|sewing|yarn|thread|rope|tape|paper|stationery|pen|pencil|ink|clock|time|travel|luggage|suitcase|tent|camping)\b', re.I)
STRONG_SENSE = re.compile(r'\b(food|foods|eaten|edible|flesh|meat|meal|dish|drink|beverage|dairy|bean|beans|garment|worn|clothing|footwear|jewel\w*|finger|timepiece|electronic|computer)\b', re.I)
NEG_SENSE = re.compile(r'\b(one who|person who|someone who|people who|phonetics|phonology|linguistics|law|legal|lawsuit|grammar|grammatical|slang|derogatory|vulgar|archaic|obsolete|programming|algebra|mathematics|'
                       r'figurative|idiom|nautical|military|politics|baseball|cricket|poker|card game|sexual|offensive|dated|rare)\b', re.I)
BAD_TAGS = {'dialectal', 'obsolete', 'archaic', 'rare', 'uncommon', 'slang', 'vulgar', 'derogatory', 'dated', 'humorous', 'pejorative', 'nonstandard', 'euphemistic', 'figuratively',
            'idiomatic', 'literary', 'poetic', 'colloquial', 'informal', 'regional', 'historical', 'offensive', 'familiar', 'neologism', 'abbreviation', 'transliteration', 'in-compounds', 'literally'}
OK_REGIONS = {'Brazil', 'Portugal', 'Spain', 'Mexico', 'Latin-America', 'France', 'Mainland-China', 'Taiwan'}  # standard varieties; other capitalised tags = dialects / local words
LMAP = {'cmn': 'zh'}

# --- foreign entries: plural forms + English glosses ----------------------------------------------------------------
forms = {}   # (lang, word_lower) -> {'f': set(forms), 'g': [glosses]}
for line in open(f'{SRC}/forms_all.jsonl', 'rb'):
    e = orjson.loads(line)
    l = LMAP.get(e['l'], e['l'])
    if l not in LANGS: continue
    k = (l, (e['w'] or '').lower())
    d = forms.setdefault(k, {'f': set(), 'g': []})
    for f in e['f']:
        if '(' not in f and len(f) < 40: d['f'].add(f.lower())
    d['g'] += [g for g in e['g'] if g]

def zipf_frequency_safe(f, l):
    if l in CJK and re.search(r'[a-z]', f): return 0.0
    try: return zipf_frequency(f, l)
    except Exception: return 0.0

def gloss_ok(l, w, en):
    """reverse check: the foreign word's own English glosses name the English word among its first meanings
    ('tinto' = red wine first, coffee only regionally -> False). None = no Wiktionary entry for the word."""
    d = forms.get((l, w.lower()))
    if not d or not d['g']: return None
    pat = re.compile(r'\b' + re.escape(en) + r'(s|es)?\b', re.I)
    return any(pat.search(g) for g in d['g'][:3])

def gloss_rank(l, w, en):
    """0..2 = which of the word's first glosses names the English word (lower = its main meaning); 3 = no entry"""
    d = forms.get((l, w.lower()))
    if not d or not d['g']: return 3
    pat = re.compile(r'\b' + re.escape(en) + r'(s|es)?\b', re.I)
    for i, g in enumerate(d['g'][:3]):
        if pat.search(g): return i
    return 3

# --- English entries: sense groups -> translations -----------------------------------------------------------------
want = set(top_en) | shop_vocab | {key(k) for k in cur['concepts']}
COLORS = {'black', 'white', 'red', 'blue', 'green', 'yellow', 'pink', 'purple', 'orange', 'brown', 'grey', 'gray', 'silver', 'gold', 'beige'}
groups = collections.defaultdict(list)   # en key -> [(sense, [(lang, word, tags)])]
for line in open(f'{SRC}/en_all.jsonl', 'rb'):
    e = orjson.loads(line)
    w = (e['w'] or '')
    if not w or w != w.lower() and w.lower() not in COLORS: continue   # skip proper nouns / acronyms
    if e['pos'] not in ('noun', 'adj'): continue
    if e['pos'] == 'adj' and w not in COLORS: continue
    k = key(w)
    if k not in want or not e['tr']: continue
    by = collections.OrderedDict()
    for c, tw, sense, tags in e['tr']:
        c = LMAP.get(c, c)
        if c not in LANGS: continue
        by.setdefault(sense, []).append((c, tw, tags))
    first_entry = k not in groups
    for i, (s, trs) in enumerate(by.items()): groups[k].append((s, trs, first_entry and i == 0))

concepts = {}   # en key -> {lang: set(forms)}
RANK = {}       # (lang, form, en key) -> gloss rank of the translation (-1 = curated)
src_count = collections.Counter()
for k, gs in groups.items():
    if k in EXCL and k not in {key(x) for x in cur['concepts']}: continue
    curated_vocab = k in shop_vocab or k in COLORS
    # senses used: the word's primary sense (first table of its first entry), the first shopping-like sense, and any
    # strongly shopping sense (food / clothing / jewellery / device). Never law, grammar, slang...
    okg = [g for g in gs if not NEG_SENSE.search(g[0])]
    pos_g = [g for g in okg if POS_SENSE.search(g[0])]
    if not pos_g and not curated_vocab: continue
    pick = [g for g in okg if g[2] or STRONG_SENSE.search(g[0])]
    if pos_g and pos_g[0] not in pick: pick.append(pos_g[0])
    pos = [(g[0], g[1]) for g in pick]
    if not pos: continue
    out = collections.defaultdict(set)
    en_word = k
    for s, trs in pos:
        for c, tw, tags in trs:
            if '(' in tw or any(t in BAD_TAGS or (t[:1].isupper() and t not in OK_REGIONS) for t in tags): continue
            ok = gloss_ok(c, tw, en_word)
            if ok is False: continue
            # no entry of its own: only words that are attested in the language (drops dialect spellings like 'Kafää')
            if ok is None and c in WF and zipf_frequency_safe(tw.lower(), c) < 3.5: continue
            kk = key(tw)
            if not kk: continue
            out[c].add(kk)
            rk = gloss_rank(c, tw, en_word)
            RANK[(c, kk, k)] = min(RANK.get((c, kk, k), 9), rk)
            d = forms.get((c, tw.lower()))
            if d:
                for f in d['f']:
                    if ' ' in f.strip(): continue   # inflection tables: single words only
                    fk = key(f)
                    if fk: out[c].add(fk); RANK[(c, fk, k)] = min(RANK.get((c, fk, k), 9), rk)
    if sum(len(v) for v in out.values()) >= 2:
        concepts[k] = out; src_count['wiktionary'] += 1

CURATED = set()
for en, per in cur['concepts'].items():
    k = key(en)
    c = concepts.setdefault(k, collections.defaultdict(set))
    for l, fs in per.items():
        for f in fs:
            fk = key(f)
            if fk: c[l].add(fk); CURATED.add((l, fk, k)); RANK[(l, fk, k)] = -1
    src_count['curated'] += 1

# --- flags: Q (query word, no hint), V (safe variant, occurs in titles), H (query word with the language hint) ------
# one meaning per word and language: a form listed under several English words keeps only the concept(s) where it is
# the main meaning (curated first, then the foreign word's own first gloss): 'cartera' -> wallet, 'Gutschein' -> gift card
syn_groups = []
for g in re.findall(r"\[([^\[\]]*)\]", syn_ts.split('BROADER')[0]):
    syn_groups.append({key(w) for w in re.findall(r"'([^']+)'", g)} - {''})
by_lf = collections.defaultdict(list)
for k, per in concepts.items():
    for l, fs in per.items():
        for f in fs: by_lf[(l, f)].append(k)
dropped = 0
for (l, f), ks in by_lf.items():
    if len(ks) < 2: continue
    best = min(RANK.get((l, f, k), 9) for k in ks)
    keep = [k for k in ks if RANK.get((l, f, k), 9) == best]
    if len(keep) > 1:
        # near-synonyms (headphones / earphones): keep the one product titles use most
        if any(set(keep) <= g for g in syn_groups) or best == -1:
            keep = [max(keep, key=lambda k: title_df.get(k, 0))]
    for k in ks:
        if k not in keep: concepts[k][l].discard(f); dropped += 1
print('one-meaning resolution dropped', dropped)

owner = collections.defaultdict(set)   # form -> {(lang, concept)}
for k, per in concepts.items():
    owner[k].add(('en', k))
    for l, fs in per.items():
        for f in fs: owner[f].add((l, k))

zc = {}
def z(f, l):
    if l not in WF: return 0.0
    kk = (f, l)
    if kk not in zc:
        if l in CJK and re.search(r'[a-z]', f): zc[kk] = 0.0   # Latin words are not common Chinese/Japanese/Korean words
        else:
            try: zc[kk] = zipf_frequency(f, l)
            except Exception: zc[kk] = 0.0   # tokenizer not installed (MeCab/jieba): no clash data
    return zc[kk]

def flags(f, l, k):
    if f'{l}:{f}' in BLOCK: return 0
    cjk = l in CJK
    if not cjk and len(f.replace(' ', '')) < 3: return 0
    if cjk and len(f) < 2: return 0
    if f == k: return 0   # same as the English word: already an exact match
    mine = {ll for ll, kk in owner[f] if kk == k} | ({'en'} if f == k else set())
    other_concepts = {kk for ll, kk in owner[f] if kk != k}
    # a common word in a language where it does not mean this thing (wordfreq): 'gift' (en), 'vis' (fr screw), 'fall' (en/de)
    def clash(th_en, th):
        for ll in WF:
            if ll in mine: continue
            if z(f, ll) >= (th_en if ll == 'en' else th): return True
        return False
    q = not other_concepts and not clash(4.0, 4.2)
    v = not other_concepts and not clash(3.5 if (l, f, k) in CURATED else 3.0, 4.0) and title_df.get(f, 0) >= 2 and z(f, l) < 5.3
    h = z(f, l) + 0.3 >= z(f, 'en') or z(f, 'en') < 3.5
    if f'{l}:{f}' in HINT_ONLY: return 4
    return (1 if q else 0) | (2 if v else 0) | (4 if h else 0)

out = []
stats = collections.Counter()
for k in sorted(concepts):
    rows = []
    for l in LANGS:
        for f in sorted(concepts[k].get(l, ())):
            fl = flags(f, l, k)
            if fl:
                rows.append([l, f, fl]); stats['forms'] += 1
                stats['Q'] += bool(fl & 1); stats['V'] += bool(fl & 2); stats['H'] += bool(fl & 4)
    # bound the work per query: at most 40 variant forms per concept (the ones most product titles use)
    vs = sorted([r for r in rows if r[2] & 2], key=lambda r: -title_df.get(r[1], 0))
    for r in vs[40:]: r[2] &= ~2
    if rows:
        by = collections.OrderedDict()
        for l, f, fl in rows: by.setdefault(l, []).append(f'{f}~{fl}')
        out.append([k, ';'.join(f'{l}=' + ','.join(v) for l, v in by.items())])
langs = collections.Counter(seg.split('=')[0] for _, enc in out for seg in enc.split(';') for _ in seg.split('=')[1].split(','))
res = {'version': VERSION, 'source': 'Wiktionary translations + forms (kaikki.org, CC BY-SA), wordfreq, tools/xlang_curated.json',
       'format': 'concepts: [english, "lang=form~flags,form~flags;lang=..."], flags 1=Q 2=V 4=H', 'concepts': out}
p = f'{B}/app/lib/search/xlang-dict.json'
json.dump(res, open(p, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print('concepts', len(out), dict(stats), 'src', dict(src_count), 'bytes', os.path.getsize(p))
print('per language', dict(langs))

if os.environ.get('XL_DIAG'):
    have = set(concepts)
    miss_nog = [w for w in top_en[:3000] if w not in groups]
    miss_sense = [w for w in top_en[:3000] if w in groups and w not in have]
    print('top3000: have', sum(1 for w in top_en[:3000] if w in have), 'no-entry', len(miss_nog), 'sense-filtered', len(miss_sense))
    print('no entry:', miss_nog[:150])
    print('filtered:', miss_sense[:300])
