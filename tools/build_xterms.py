#!/usr/bin/env python3
"""Build app/lib/search/xterms.json: the static multilingual product-noun map used at INDEX time
(tools/write_product_search.py adds '~<english>' terms) and at query time (app/lib/search/xterms.ts).
Zero AI. Offline only (never run by the pipeline; the pipeline only reads the JSON). Inputs:
  - Wiktionary via kaikki.org (CC BY-SA), pre-filtered into work/xlang-build/en_all.jsonl + forms_all.jsonl
    (English nouns + translation tables; foreign nouns with plural forms + English glosses)
  - wordfreq (open word-frequency data) for false-friend / common-word checks
  - tools/xterms_curated.json: hand-checked product nouns (hardware, garden, food...) in 12 languages + blocks
  - product title vocabulary (which English nouns matter)
Rules: a form is kept only if it names ONE thing across all languages (Dutch 'vis' = fish, French 'vis' = screw:
dropped), is not a common English word, and is not a common word with another meaning in another language.
Compound heads (Dutch/German/Scandinavian: houtSCHROEVEN, HolzSCHRAUBEN) only for forms of 4+ letters.
usage: python3 tools/build_xterms.py [work/xlang-build]"""
import _paths  # noqa: E402
import json, os, re, sys, glob, collections
import orjson
from wordfreq import zipf_frequency
HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from write_product_search import tokens  # same normalize + stem as engine.ts tokens()

SRC = sys.argv[1] if len(sys.argv) > 1 else (_paths.WORK_S + '/xlang-build')
VERSION = 'xterms-2026-12-02.1'
LANGS = ['nl', 'de', 'fr', 'es', 'it', 'pt', 'sv', 'da', 'nb', 'fi', 'pl', 'cs']
WF = {'nl', 'de', 'fr', 'es', 'it', 'pt', 'sv', 'da', 'nb', 'fi', 'pl', 'cs', 'en', 'tr', 'id', 'ro', 'hu'}
HEAD_LANGS = {'nl', 'de', 'sv', 'da', 'nb', 'fi'}   # languages that write compounds as one word
BAD_TAGS = {'dialectal', 'obsolete', 'archaic', 'rare', 'uncommon', 'slang', 'vulgar', 'derogatory', 'dated', 'humorous', 'pejorative', 'nonstandard',
            'euphemistic', 'figuratively', 'idiomatic', 'literary', 'poetic', 'colloquial', 'informal', 'regional', 'historical', 'offensive', 'familiar',
            'neologism', 'abbreviation', 'transliteration', 'in-compounds', 'literally', 'diminutive'}
OK_REGIONS = {'Brazil', 'Portugal', 'Spain', 'Mexico', 'Latin-America', 'France', 'Belgium', 'Netherlands', 'Germany', 'Austria', 'Switzerland', 'Sweden', 'Finland'}
NON_THING = re.compile(r'\b(supporter|enthusiast|admirer|devotee|follower|stratum|geolog\w*|layer|deposit|riverbed|seabed|channel|electrical panel|switchboard|committee|council|organi[sz]ation|company|business|chain of|store chain|series|group of|arena|boxing|propeller|letter|alphabet|typograph\w*|font|licen[cs]e plate|registration|canal|waterway|lawsuit|court|attorney|police|prison|guard|criminal|military|army|navy|ship|nautical|sailing|politic\w*|government|abstract|feeling|emotion|quantity|amount|period|season|weather|time of|person|people|man|woman|child|insult|slang|jail|path|route|road|journey|race|contest|competition|sport|stroke|hit|blow|movement|act of|action|process|state of|condition)\b', re.I)
NEG_SENSE = re.compile(r'\b(one who|person who|someone who|people who|phonetics|linguistics|law|legal|grammar|slang|derogatory|vulgar|archaic|obsolete|'
                       r'programming|mathematics|figurative|idiom|politics|baseball|cricket|poker|sexual|offensive|dated|rare|prison|sex|copulat\w*|intercourse)\b', re.I)
PRODUCT_SENSE = re.compile(r'\b(food|drink|beverage|dish|meal|edible|meat|fruit|vegetable|dairy|bean|sweet|confection|baked|cooking|spice|herb|seasoning|liquor|alcoholic|'
    r'cloth|clothing|garment|worn|wear|footwear|foot|head|hat|jewel\w*|finger|neck|wrist|ear|timepiece|device|apparatus|electronic|computer|machine|tool|instrument|'
    r'appliance|gadget|container|vessel|receptacle|bag|purse|paper|printed|publication|toy|game|furniture|cosmetic|soap|perfume|medicine|supplement|vitamin|battery|cable|'
    r'vehicle|bicycle|car|flower|plant|tree|shrub|seed|metal|gold|silver|fabric|textile|leather|wood|timber|product|gem|stone|mineral|crystal|material|substance|liquid|'
    r'lamp|light|loudspeaker|audio|sound|cup|glass|mirror|ornament|decorat\w*|accessory|utensil|implement|equipment|kitchen|household|garden|sport|exercise|bed|room|'
    r'wall|floor|fixture|candle|wax|oil|cream|lotion|skin|hair|animal|pet|dog|cat|bird|horse|tobacco|smoking|weapon|knife|blade|paint|picture|poster|map|music|record|'
    r'software|storage|memory|screen|display|camera|lens|printer|keyboard|telephone|phone|card|ticket|voucher|coin|art|craft|sewing|yarn|thread|rope|tape|stationery|'
    r'pen|pencil|ink|clock|travel|luggage|tent|camping|fastener|fasten\w*|building|construction|structure|shelter|fence|enclosure|board|plank|beam|pipe|tube|hose|'
    r'wire|chain|lock|key|nail|pin|screw|bolt|nut|hinge|handle|brush|broom|bucket|basket|box|bottle|jar|pot|pan|bowl|plate|spoon|fork|grill|fire|fuel|coal|heat|'
    r'water|pool|bath|shower|toilet|towel|blanket|pillow|cushion|mat|carpet|rug|curtain|window|door|roof|tile|brick|cement|concrete|glue|adhesive|soil|fertili\w*)\b', re.I)

cur = json.load(open(f'{HERE}/xterms_curated.json', encoding='utf8'))
BLOCK = set(cur.get('block', []))          # 'lang:form' never used
EXCL_EN = set(cur.get('exclude_en', []))

def key1(s):
    t = tokens(s)
    return t[0] if len(t) == 1 else ''

def z(f, l):
    try: return zipf_frequency(f, l)
    except Exception: return 0.0

# --- which English nouns matter: product title vocabulary --------------------------------------------------------
df = collections.Counter()
for fp in glob.glob((os.environ.get('XT_PS') or f'{B}/app/public/ps') + '/p/*.json'):
    for rec in json.load(open(fp, encoding='utf8')):
        if rec:
            for t in set(tokens(rec[0] or '')): df[t] += 1
title_vocab = {t for t, n in df.items() if n >= 3}
cand_en = [t for t, n in df.most_common(40000) if n >= 15 and re.fullmatch(r'[a-z]{3,}', t)][:12000]

# --- foreign entries: forms + glosses ---------------------------------------------------------------------------
forms = {}
for line in open(f'{SRC}/forms_all.jsonl', 'rb'):
    e = orjson.loads(line)
    l = {'no': 'nb'}.get(e['l'], e['l'])
    if l not in LANGS or e['pos'] != 'noun': continue
    w = (e['w'] or '').lower()
    d = forms.setdefault((l, w), {'f': set(), 'g': []})
    for f in e['f']:
        if '(' not in f and ' ' not in f.strip() and len(f) < 40: d['f'].add(f.lower())
    d['g'] += [g for g in e['g'] if g]

def gloss_rank(l, w, en):
    d = forms.get((l, w.lower()))
    if not d or not d['g']: return None
    pat = re.compile(r'\b' + re.escape(en) + r'(s|es)?\b', re.I)
    for i, g in enumerate(d['g'][:3]):
        if pat.search(g): return i
    return 9

# --- English entries -> translations ------------------------------------------------------------------------------
ALLOW = {key1(w) for w in open(f'{HERE}/xterms_allow.txt', encoding='utf8').read().split()} - {''}
# precision first: Wiktionary translations only for allow-listed product nouns (tools/xterms_allow.txt) + curated concepts
want = ALLOW | {key1(k) for k in cur['concepts'] if key1(k)}
concepts = collections.defaultdict(lambda: collections.defaultdict(set))
RANK = {}
for line in open(f'{SRC}/en_all.jsonl', 'rb'):
    e = orjson.loads(line)
    w = e['w'] or ''
    if e['pos'] != 'noun' or not w or w != w.lower() or ' ' in w: continue
    k = key1(w)
    if not k or k not in want or k in EXCL_EN or not e['tr']: continue
    first_gloss = (e.get('senses') or [''])[0] or ''
    first_label = next((t[2] for t in e['tr'] if t[2]), '')
    for c, tw, sense, tags in e['tr']:
        # only the senses that are a thing you can buy: the sense label names one, or it is the entry's first sense and
        # the first gloss names one ('screw' fastener yes, ship's propeller no; 'board' plank yes, committee no)
        if not PRODUCT_SENSE.search(sense or ''): continue
        if NON_THING.search(sense or ''): continue
        c = {'no': 'nb'}.get(c, c)
        if c not in LANGS or '(' in tw or ' ' in tw.strip(): continue
        if sense and NEG_SENSE.search(sense): continue
        if any(t in BAD_TAGS or (t[:1].isupper() and t not in OK_REGIONS) for t in tags): continue
        rk = gloss_rank(c, tw, w)
        if rk is None or rk > 0: continue   # the foreign word's MAIN meaning must be the English word          # the foreign word's own entry must name the English word among its first meanings
        fk = key1(tw)
        if not fk: continue
        concepts[k][c].add(fk); RANK[(c, fk, k)] = min(RANK.get((c, fk, k), 9), rk)
        for f in forms.get((c, tw.lower()), {}).get('f', ()):
            ff = key1(f)
            if ff and ff in title_vocab: concepts[k][c].add(ff); RANK[(c, ff, k)] = min(RANK.get((c, ff, k), 9), rk)

def kname(s):
    t = tokens(s)
    return ' '.join(t) if 1 <= len(t) <= 3 else ''

for en, per in cur['concepts'].items():
    k = kname(en)   # multi-word concepts ('olive tree') index as ~olive + ~tree
    if not k: continue
    for l, fs in per.items():
        for f in fs:
            fk = key1(f)
            if fk: concepts[k][l].add(fk); RANK[(l, fk, k)] = -1

# --- one meaning per form across ALL languages --------------------------------------------------------------------
owners = collections.defaultdict(set)
for k, per in concepts.items():
    for l, fs in per.items():
        for f in fs: owners[f].add(k)
en_heads = set(concepts)
# an English word whose plural-stem is a foreign form ('series' -> 'sery' = cheeses in Czech) would match it
from wordfreq import top_n_list
EN_STEM = set()
for w in top_n_list('en', 40000):
    t = tokens(w)
    if len(t) == 1 and t[0] != w and z(w, 'en') >= 3.0: EN_STEM.add(t[0])
out, heads, stats = {}, set(), collections.Counter()
cur_heads = set()   # hand-picked product nouns (schroeven, Schrauben, honig, sokken): any compound ending in one is that product
for k in sorted(concepts):
    keep = {}
    for l in LANGS:
        for f in sorted(concepts[k].get(l, ())):
            if f == k: continue                                   # same word as English: already an exact match
            if f'{l}:{f}' in BLOCK or f'*:{f}' in BLOCK: stats['blocked'] += 1; continue
            if len(f) < 3 or not re.fullmatch(r'[a-z]+', f): stats['short'] += 1; continue
            if len(owners[f]) > 1:                                  # 'vis': fish (nl) and screw (fr)
                best = min(RANK.get((ll, f, kk), 9) for kk in owners[f] for ll in LANGS)
                mine = min(RANK.get((ll, f, k), 9) for ll in LANGS)
                if not (best == -1 and mine == -1 and len([kk for kk in owners[f] if min(RANK.get((ll, f, kk), 9) for ll in LANGS) == -1]) == 1):
                    stats['ambiguous'] += 1; continue
            if f in en_heads and f != k: stats['is_english_concept'] += 1; continue
            if f in EN_STEM: stats['english_stem'] += 1; continue
            curated = any(RANK.get((ll, f, k), 9) == -1 for ll in LANGS)
            if z(f, 'en') >= (4.0 if curated else 3.2): stats['common_english'] += 1; continue
            mine_l = {ll for ll in LANGS if f in concepts[k].get(ll, ())}
            if any(z(f, ll) >= 3.9 for ll in WF if ll not in mine_l and ll != 'en'): stats['false_friend'] += 1; continue
            keep[f] = 1
            if l in HEAD_LANGS and (len(f) >= 5 or (len(f) >= 4 and curated)):
                heads.add(f)
                if curated and len(f) >= 5: cur_heads.add(f)
    if keep:
        out[k] = sorted(keep); stats['forms'] += len(keep)
# compounds seen in titles: 'houtschroeven' -> 'schroeven' when the rest is itself a word ('hout') in a compounding
# language, maybe with a linking s/e/n ('Waldhonig', 'Sportsokken'); 'supposte' (suppo+oste) and 'Himunostar' are not
HL = [l for l in HEAD_LANGS if l in WF]
FORMS_ALL = {f for fs in out.values() for f in fs}
comp = {}
# heads that end too many unrelated words ('romanTISCH', 'tigersHARK', 'kompOSTER', 'snelsPANNER')
HEAD_BLOCK = {'hark', 'skur', 'oster', 'ostar', 'oste', 'matta', 'meel', 'tisch', 'tische', 'panner', 'sten', 'tera', 'anka', 'ruder', 'grind', 'liha', 'lamp', 'spiel', 'laar', 'jord', 'raker', 'poort', 'hange', 'pumper', 'vante', 'vogel', 'pferd', 'hund', 'kaar', 'chal', 'kage', 'kaka', 'bocker', 'filt', 'egger', 'slang', 'baum'}
COMP_BLOCK = {'everchosen', 'stonechosen', 'brennenstuhl', 'hugendubel', 'niederegger', 'tenenbaum', 'bryanbaum', 'koelewijn', 'gastrozen', 'montelapio', 'metrosilber', 'delevante', 'boomslang'}
for tok in sorted(df):
    if len(tok) < 8 or not tok.isalpha() or tok in FORMS_ALL or tok in en_heads or tok in COMP_BLOCK: continue
    if any(z(tok, ll) >= 2.5 for ll in WF if ll not in HEAD_LANGS): continue
    if max(z(tok, ll) for ll in HL) >= 3.3: continue   # a word of its own ('praktische'), not a product compound
    for i in range(4, len(tok) - 3):
        h = tok[i:]
        if h not in heads or h in HEAD_BLOCK: continue
        p_ = tok[:i]
        cands = [p_] + [p_[:-len(s_)] for s_ in ('s', 'e', 'n', 'en', 'er', 'es') if p_.endswith(s_)]
        # the rest is a word of a compounding language, and not just an English word ('seedshark', 'advancedgrind')
        if h in cur_heads and not any(z(tok, ll) >= 2.0 for ll in WF if ll not in HEAD_LANGS):
            comp[tok] = h; break
        if any(len(c_) >= 4 and max(z(c_, ll) for ll in HL) >= 3.0 and max(z(c_, ll) for ll in HL) >= z(c_, 'en') - 0.3 for c_ in cands):
            comp[tok] = h; break
stats['compounds'] = len(comp)
res = {'version': VERSION,
       'source': 'Wiktionary translations + plural forms (kaikki.org, CC BY-SA), wordfreq, tools/xterms_curated.json',
       'format': 'm: {english: [foreign forms]} (normalized like tokens()); h: forms that may end a compound word',
       'm': out, 'h': sorted(heads), 'c': comp}
p = os.environ.get('XT_OUT') or f'{B}/app/lib/search/xterms.json'
json.dump(res, open(p, 'w', encoding='utf8'), ensure_ascii=False, separators=(',', ':'))
print('concepts', len(out), dict(stats), 'heads', len(heads), 'bytes', os.path.getsize(p))
