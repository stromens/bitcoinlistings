#!/usr/bin/env python3
"""SEO data for /buy and /lightning pages (zero AI, local files only).
Writes app/data/seo-buy.json: per Wave 1 category (taxonomy node or tag match) the listable shops with >=3 products,
product totals, Lightning shop counts, top countries and up to 24 sample products (max 2 per shop, priced, with image).
Adult, vape and CBD are never included. Counts are unique product URLs per shop."""
import json, os, re, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, 'app')
OUT = os.path.join(APP, 'data', 'seo-buy.json')
idx = json.load(open(os.path.join(APP, 'data', 'search-index.json')))
taxo = idx['taxo']; label = idx['taxoLabel']
vet = json.load(open(os.path.join(APP, 'data', 'vet-status.json')))
meta = json.load(open(os.path.join(APP, 'public', 'ps', 'meta.json')))
docs = {d['id']: d for d in idx['docs']}
mshops = {s['id']: s for s in meta['shops']}
size = meta['shardSize']
BLOCK = re.compile(r'^(adult|vape|health/cbd)')
def listable(d):
    return d and d.get('siteStatus') != 'dead' and not d.get('adult') and (d.get('category') or '').strip().lower() != 'adult'
def ln(sid): return (vet.get(sid) or {}).get('status') in ('PASS_LN', 'PASS_BOTH')

# slug -> (title, [taxo names] | prefix match) ; tag-based: regex on tags
WAVE1 = [
    ('clothing', 'Clothing', {'nodes': ['fashion/clothing']}),
    ('electronics', 'Electronics', {'prefix': 'electronics'}),
    ('phones', 'Phones', {'nodes': ['electronics/phones']}),
    ('computers-laptops', 'Computers & Laptops', {'nodes': ['electronics/computers']}),
    ('groceries', 'Groceries', {'nodes': ['food/pantry']}),
    ('wine', 'Wine', {'nodes': ['food/alcohol/wine']}),
    ('watches', 'Watches', {'nodes': ['fashion/watches']}),
    ('travel', 'Travel', {'nodes': ['travel']}),
    ('vpn', 'VPN', {'tag': r'\bvpn'}),
    ('web-hosting', 'Web Hosting', {'tag': r'\b(web ?hosting|hosting)\b'}),
    ('domains', 'Domains', {'tag': r'\bdomains?\b'}),
    ('bitcoin-hardware', 'Bitcoin Hardware', {'nodes': ['electronics/bitcoin']}),
    ('coffee-tea', 'Coffee & Tea', {'nodes': ['food/coffee']}),
    ('furniture', 'Furniture', {'nodes': ['home/furniture']}),
]
tidx = {n: i for i, n in enumerate(taxo)}
def node_set(spec):
    if 'nodes' in spec: return {tidx[n] for n in spec['nodes']}
    if 'prefix' in spec: return {i for i, n in enumerate(taxo) if (n == spec['prefix'] or n.startswith(spec['prefix'] + '/')) and not BLOCK.match(n)}
    return set()

shards = {}
def shard(i):
    if i not in shards:
        if len(shards) > 4: shards.pop(next(iter(shards)))
        shards[i] = json.load(open(os.path.join(APP, 'public', 'ps', 'p', f'{i}.json')))
    return shards[i]

# one pass over every listable shop: unique products per (shop, node); sample rows
per_shop_node = collections.defaultdict(lambda: collections.defaultdict(dict))  # sid -> node -> path -> row
per_shop_all = collections.defaultdict(dict)
for sid, s in mshops.items():
    if not listable(docs.get(sid)): continue
    for g in range(s['start'] + (s.get('catn') or 0), s['start'] + s['count']):
        row = shard(g // size)[g % size]
        path = row[1]
        if not path: continue
        node = row[7] % 100 if isinstance(row[7], int) and row[7] >= 0 else -1
        if node >= 0 and BLOCK.match(taxo[node]): continue
        per_shop_all[sid].setdefault(path, row)
        if node >= 0: per_shop_node[sid][node].setdefault(path, row)

def sample(rows_by_shop, limit=24, per_shop=2):
    """rows_by_shop: {sid: [rows]} -> priced, imaged, in-stock-first, <= per_shop per shop, shops ordered by size."""
    out = []; order = sorted(rows_by_shop, key=lambda k: -len(rows_by_shop[k]))
    picks = {sid: [] for sid in order}
    for sid in order:
        rows = [r for r in rows_by_shop[sid] if r[3] and r[2] and r[5] != 'out']
        rows.sort(key=lambda r: (r[5] != 'in',))
        picks[sid] = rows[:per_shop]
    for k in range(per_shop):
        for sid in order:
            if k < len(picks[sid]) and len(out) < limit:
                r = picks[sid][k]; s = mshops[sid]
                out.append({'shop': sid, 'title': r[0], 'path': r[1], 'img': (s.get('imgp') or '') + r[2], 'price': r[3], 'cur': r[4], 'stock': r[5]})
    return out

def pack(slug, title, shops_n, rows_by_shop):
    shops = sorted(shops_n.items(), key=lambda kv: -kv[1])
    top_cc = collections.Counter((docs[sid].get('country') or {}).get('code') for sid, _ in shops)
    top_cc = [c for c, _ in top_cc.most_common(8) if c and c not in ('WW', 'EU')][:5]
    return {'slug': slug, 'title': title, 'shops': [{'id': sid, 'n': n} for sid, n in shops],
            'shopCount': len(shops), 'lightning': sum(1 for sid, _ in shops if ln(sid)),
            'products': sum(n for _, n in shops), 'countries': top_cc, 'sample': sample(rows_by_shop)}

pages = {}
for slug, title, spec in WAVE1:
    shops_n = {}; rows_by_shop = {}
    if 'tag' in spec:
        rx = re.compile(spec['tag'], re.I)
        for sid, d in docs.items():
            if not listable(d) or sid not in mshops: continue
            if any(rx.search(t or '') for t in (d.get('tags') or [])):
                n = len(per_shop_all.get(sid, {}))
                shops_n[sid] = n; rows_by_shop[sid] = list(per_shop_all.get(sid, {}).values())
        eligible_shops = len(shops_n)
        p = pack(slug, title, shops_n, rows_by_shop)
        p['indexable'] = eligible_shops >= 8
        p['kind'] = 'tag'
    else:
        ns = node_set(spec)
        for sid, nodes in per_shop_node.items():
            rows = {}
            for nd in ns:
                rows.update(nodes.get(nd, {}))
            if rows:
                shops_n[sid] = len(rows); rows_by_shop[sid] = list(rows.values())
        big = {sid: n for sid, n in shops_n.items() if n >= 3}
        p = pack(slug, title, big, {k: v for k, v in rows_by_shop.items() if k in big})
        p['indexable'] = len(big) >= 10 and p['products'] >= 200
        p['kind'] = 'node'
    pages[slug] = p
    print(slug, p['kind'], 'shops', p['shopCount'], 'ln', p['lightning'], 'products', p['products'], 'index', p['indexable'])


# Brand / product pages: only real matching catalog rows (never accessories-as-device, never guessed).

# Shared "not the product" words: accessories, merch, games-as-codes, gift cards, look-alikes.
ACC = re.compile(
    r'\b(case|cases|cover|covers|sleeve|charger|cable|cables|adapter|adaptor|screen\s*protector|'
    r'tempered|glass|foli[oe]|h[uü]lle|huelle|\bhlle\b|bumper|skin|skins|strap|band|stand|mount|'
    r'holder|pouch|bag|wallet|film|lens\s*protect|silicone|silicon|clear\s*case|leather\s*case|'
    r'magsafe\s*case|charging\s*(dock|station)|dock|sticker|decals?|keychain|charm|lanyard|'
    r'ear\s*tips?|ear\s*cushions?|earpads?|cushion|replacement\s*tips?|headband|hub|dongle|'
    r'parts?|repair|logic\s*board|faceplate|ornament|hoodie|t-?shirt|tee\b|zapatillas|'
    r'gift\s*cards?|giftcard|carte\s+(cadeau|psn)|psn\b|game\s+pass|steam\s+key|\bkeys?\b|'
    r'kup[oó]n|e-?shop\s+card|digitaler\s+code|digital\s+code|schutzfolie|beschermfolie|laadstation|oplaadstandaard|oplaadhouder)\b', re.I)
STORAGE = re.compile(r'\b((64|128|256|512|1024)\s*GB|1\s*TB|2\s*TB)\b', re.I)

def not_acc(title, extra=None):
    if ACC.search(title): return False
    if extra and extra.search(title): return False
    return True

def match_iphone(title):
    if not re.search(r'\biphone\s*(se\b|\d{1,2}|x[sr]?\b|xs\b)', title, re.I): return False
    if re.search(r'\bfor\s+iphone\b', title, re.I): return False
    if re.search(r'\b(pro\s+and\s+pro\s+max|18k\s+icon)\b', title, re.I): return False
    if not not_acc(title, re.compile(r'\b(apps?|coding|book|ebook|template|wallpaper|kids|pelican|voyager)\b', re.I)): return False
    return bool(STORAGE.search(title) or re.search(r'^\s*(apple\s+)?iphone\b', title, re.I) or re.search(r'\biphone\s+(se\b|x[sr]?\b|\d{1,2})(\s+(pro|plus|max|mini))*\b', title, re.I))

def match_galaxy(title):
    if not re.search(r'\b(samsung\s+galaxy|galaxy\s+(s\d|z\s*fold|z\s*flip|note|tab|a\d{1,2}|m\d{1,2}))\b', title, re.I):
        return False
    if re.search(r'\bfor\s+(samsung\s+)?galaxy\b', title, re.I): return False
    if not not_acc(title, re.compile(r'\b(buds|watch|go\b|book\b)\b', re.I)): return False
    return bool(STORAGE.search(title) or re.search(r'\b(smartphone|mobile\s+phone|unlocked|tablet)\b', title, re.I))

def match_macbook(title):
    if not re.search(r'\bmacbooks?\b', title, re.I): return False
    if re.search(r'\bfor\s+(\d+\s*-?inch\s+)?macbooks?\b', title, re.I): return False
    if re.search(r'\b(apple\s*care|care\s+protection|protection\s+plan)\b', title, re.I): return False
    if not not_acc(title): return False
    return bool(STORAGE.search(title) or re.search(r'\bmacbook\s+(air|pro|neo)\s+\d{2}', title, re.I) or re.search(r'\bmacbook\s+(air|pro|neo).*\bM\d', title, re.I))

def match_ipad(title):
    if not re.search(r'\bipads?\b', title, re.I): return False
    if re.search(r'\bfor\s+(iphone\s*(&|and)\s*)?ipads?\b', title, re.I): return False
    if not not_acc(title, re.compile(r'\b(template|logic\s+pro|capture|interface|hama|fold\s+clear|magic\s+keyboard|flash\s+drive|ixpand|estuff|schutzfolie|für\s+das|fuer\s+das)\b', re.I)): return False
    return bool(STORAGE.search(title) or re.search(r'\b(apple\s+)?ipad\s*(pro|air|mini|\d)\b', title, re.I) or re.search(r'^\s*(apple\s+)?ipad\b', title, re.I))

def match_airpods(title):
    if not re.search(r'\bair\s*pods?\b', title, re.I): return False
    if re.search(r'\bfor\s+(apple\s+)?air\s*pods?\b', title, re.I): return False
    if re.search(r'\b(tips?|eartips?|ear\s*tips?|ear\s*hooks?|hookz|spinfit|dekoni|eletech|baroque|bulletz|cushion|earpads?|kate\s+spade|kendra\s+scott|case-?mate|pelican|tough|silicone\s+case|leather|capa\s+de|charging\s+pad|ładowarka|ladownika|noco|xgrid|cuban\s+chain|mystery\s+deal|biodegradable|eco\s*94|creatures|twinkle|gelli|sheer|matty\s+boy)\b', title, re.I):
        return False
    if re.search(r'\bfor\s+iphone\b.*\bair\s*pods', title, re.I): return False
    if re.search(r'^(für|fuer)\s+apple\s+air\s*pods', title, re.I): return False
    # Official AirPods titles often include "Charging Case"; other cases are accessories.
    if re.search(r'\b(case|cases|cover|covers|h[uü]lle|huelle|sleeve|pouch)\b', title, re.I) and not re.search(r'\b((lightning|usb-?c|wireless|magsafe|oplaad)?\s*charging\s+case|oplaadcase)\b', title, re.I):
        return False
    return not_acc(title, re.compile(r'\b(charger|cable|adapter|stand|mount|keychain|charm|sticker|decals?)\b', re.I))

def match_playstation(title):
    # Consoles and controllers only — not games, gift cards, merch or capture cards.
    if re.search(r'\b(gift|carte|psn|key|ornament|zapatillas|topperi|earpads?|earbuds?|earphones?|headphones?|headset|pulse|charging\s+station|shifter|keyboard|game\s+pad|elgato|capture|passthrough|3d\s+printed|crystals?|for\s+playstation)\b', title, re.I):
        return False
    if not not_acc(title): return False
    controller = re.search(r'\b(dualsense|dualshock|playstation\s+\d\s+controller|ps[45]\s+(dualshock|dualsense|controller)|sony\s+playstation\s+\d\s+(dualshock|dualsense|controller)|ps5\s+controller|ps4\s+controller)\b', title, re.I)
    console = re.search(
        r'\b((sony\s+)?(playstation|ps)\s*([45]|5\s*pro|4\s*(pro|slim)?)|'
        r'ps5(\s+pro|\s+slim)?|ps4(\s+(pro|slim))?)\b.*\b(console|bundle|disc\s*drive|portal|kontroler)\b|'
        r'\b(playstation\s*5\s+pro|playstation\s*4\s+pro|ps5\s+pro|ps4\s+pro|'
        r'playstation\s+portal|ps\s*portal)\b',
        title, re.I)
    # The title is the console itself, e.g. "The 24k Gold PlayStation 5"
    named = re.search(r'^(the\s+)?(\d+\s*k\s+gold\s+)?(sony\s+)?(playstation\s*[45]|ps[45])(\s+pro|\s+slim)?(\s+\d+\s*tb)?\s*$', title, re.I)
    return bool(console or named or controller)

def match_xbox(title):
    if re.search(r'\b(gift|carte|game\s+pass|key|hoodie|earpads?|faceplates?|thrustmaster|logitech|mystery\s+box|yoke|hotas|simtask|emulator|converter|konverter|konto|elgato|capture|passthrough|poga)\b', title, re.I):
        return False
    if not not_acc(title): return False
    console = re.search(r'\b(xbox\s+series\s+[xs]|xbox\s+one(\s+s|\s+x)?|xbox\s+360)\b', title, re.I) and re.search(
        r'\b(console|bundle|1\s*tb|512\s*gb|1tb|disc|digital|ssd)\b', title, re.I)
    # short console names: "XBOX ONE S DIGITAL", "XBOX Series S - 512GB SSD Console"
    short = re.search(r'\b(xbox\s+series\s+[xs]|xbox\s+one\s+s|xbox\s+one\s+x)\b', title, re.I) and re.search(r'\b(console|bundle|1\s*tb|512\s*gb|1tb|disc|digital|ssd)\b', title, re.I) and not re.search(r'\b(for\s+xbox|compatible|wheel|pedal)\b', title, re.I)
    controller = re.search(r'\b(xbox\s+(wireless|wired|elite|media)?\s*controller|controller\s+for\s+xbox|wireless\s+controller\s+for\s+xbox)\b', title, re.I)
    return bool(console or short or controller)

def match_switch(title):
    # Must say Nintendo, so electrical "Switch 2" and Dr Dabber stay out.
    if not re.search(r'\bnintendo\b', title, re.I): return False
    if re.search(r'\b(gift|carte|digitaler\s+code|digital\s+code|igra|membership|mitgliedschaft|online|arcade|cabinet|upgrade\s+pack|switch\s*2\s+edition|microsd|micro\s*sd|sd\s+card|for\s+nintendo|za\s+nintendo|torbica|folija|zaštitna|zastitna|husa|etui|tasche|hoesje|funda|battledock|\bdock\b|mouse\s+pack|camera|laadstation|oplaad|tas\b|beschermfolie|compatible\s+with\s+amiibo)\b', title, re.I):
        return False
    if not not_acc(title): return False
    starts = re.search(r'^\s*((view\s+)?(nintendo\s+)+switch(\s*2|\s+oled|\s+lite)|konsola\s+nintendo)', title, re.I)
    hardware = re.search(
        r'\b(nintendo\s+switch\s*2|switch\s+oled|switch\s+lite|joy-?cons?|konsola|console)\b',
        title, re.I)
    # Games often end with "Nintendo Switch 2" but are not hardware.
    if hardware and not starts and not re.search(r'\b(console|konsola|hardware|bundle|set|joy-?cons?|controller|oled|lite)\b', title, re.I):
        return False
    return bool(hardware or starts)

def match_gold(title):
    if re.search(r'\b(t-?shirt|tee\b|hoodie|mug|apparel|plated|filled|tone|golden|print|poster|sticker|hat|cap|bitcoin\s+gold\s+coin|watch|mesh|vinyl|\blp\b|whiskey|whisky|wine|beer|splatter|album|figurine|chocolate|candy|zirconia|cubic|ring\b|foil|coloured|colored|earrings?|necklace|bracelet|pendant|chain|frame|bead|charm|jewelry|jewellery|battlefleet|choco|silver|platinum|copper|palladium|bourbon|lamp|lighting|chandelier|fixture|pendant\s+light|lighter|paddy|grinder|game\s+pieces?)\b', title, re.I):
        return False
    return bool(re.search(
        r'\b(paydirt|gold\s+panning|gold\s+krugerrand|krugerrand.{0,30}gold|gold\s+britannia|britannia\s+gold|'
        r'gold\s+(bar|bars|bullion|ingot|ingots|nugget|nuggets)|'
        r'(american\s+)?gold\s+eagle|gold\s+maple|(gold\s+maple\s+leaf|maple\s+leaf.{0,40}gold|gold.{0,40}maple\s+leaf)|'
        r'1\s*/\s*\d+\s*(oz|ounce)s?\s+.*gold|'
        r'\d+(\.\d+)?\s*(oz|ounce)s?\s+.*gold\s+(bar|bars|coin|coins|round|rounds|bullion|eagle)|'
        r'gold\s+(bar|bars|coin|coins|round|rounds|bullion).*(oz|ounce|24k|22k|\.999))\b',
        title, re.I))

def match_rolex(title):
    if not re.search(r'\brolex\b', title, re.I): return False
    if re.search(r'\b(47\s+brand|strapback|nascar|inspired|homage|style|aftermarket)\b', title, re.I): return False
    return bool(re.search(r'\b(submariner|datejust|daytona|gmt|oyster|explorer|yacht-?master|sea-?dweller|day-?date|lady-?datejust|sky-?dweller|milgauss|air-?king|cellini|speedking|cosmograph|president|precision|lady[- ]?date|date\s*\d{2})\b', title, re.I) or re.search(r'\bref\.?\s*\d{4,6}\b', title, re.I))

def match_lego(title):
    if not re.search(r'\blego\b', title, re.I): return False
    if re.search(r'\b(ns2|nintendo|playstation|ps[45]|xbox|switch|video\s*game|steam|figurina|figurine|šećern|secerna|sugar|edible|icing|topper|horizon\s+adventures|super\s+villains|incredibles|years\s+1-7|legacy\s+of\s+the\s+dark\s+knight|the\s+lego\s+engineer|book|game\s+of\s+the\s+year)\b', title, re.I):
        return False
    if re.search(r'\b(steam\s+key)\b', title, re.I): return False
    return True

def match_gopro(title):
    if not re.search(r'\bgopro\s+((lit\s+)?hero|max|mission)\b', title, re.I) and not re.search(r'\bgopro\s+(hero|max)\s*\d', title, re.I):
        return False
    return not_acc(title, re.compile(r'\b(mic|microphone|transmitter|receiver|lens\s+mod|screen\s+protectors?|grip\s+\+\s+tripod)\b', re.I))


BRANDS = [
    ('iphone', 'iPhone', match_iphone),
    ('samsung-galaxy', 'Samsung Galaxy', match_galaxy),
    ('macbook', 'MacBook', match_macbook),
    ('ipad', 'iPad', match_ipad),
    ('airpods', 'AirPods', match_airpods),
    ('playstation', 'PlayStation', match_playstation),
    ('xbox', 'Xbox', match_xbox),
    ('nintendo-switch', 'Nintendo Switch', match_switch),
    ('gold', 'Gold', match_gold),
    ('rolex', 'Rolex', match_rolex),
    ('lego', 'LEGO', match_lego),
    ('gopro', 'GoPro', match_gopro),
]

# title -> rows by shop, over listable catalogs
def brand_rows(match):
    shops_n, rows_by_shop = {}, {}
    for sid, path_rows in per_shop_all.items():
        kept = []
        seen = set()
        for r in path_rows.values():
            title, path = r[0] or '', r[1]
            if not path or path in seen: continue
            if match(title):
                seen.add(path)
                kept.append(r)
        if kept:
            shops_n[sid] = len(kept)
            rows_by_shop[sid] = kept
    return shops_n, rows_by_shop

BDIR = os.path.join(APP, 'public', 'ps', 'b')
PAGE = 40

def row_item(sid, r):
    s = mshops[sid]
    return {'shop': sid, 'title': r[0], 'path': r[1], 'img': (s.get('imgp') or '') + (r[2] or ''), 'price': r[3] or '', 'cur': r[4] or '', 'stock': r[5] or ''}

def all_products(rows_by_shop):
    """Every matching product, shops interleaved, priced+imaged+in-stock first."""
    order = sorted(rows_by_shop, key=lambda k: -len(rows_by_shop[k]))
    def rk(r):
        return (0 if (r[3] and r[2] and r[5] != 'out') else 1, 0 if r[5] == 'in' else 1)
    buckets = {sid: sorted(rows_by_shop[sid], key=rk) for sid in order}
    out = []
    maxn = max((len(v) for v in buckets.values()), default=0)
    for i in range(maxn):
        for sid in order:
            if i < len(buckets[sid]):
                out.append(row_item(sid, buckets[sid][i]))
    return out

os.makedirs(BDIR, exist_ok=True)
brand_slugs = []
for slug, title, match in BRANDS:
    shops_n, rows_by_shop = brand_rows(match)
    items = all_products(rows_by_shop)
    p = pack(slug, title, shops_n, rows_by_shop)
    p['sample'] = items[:PAGE]
    json.dump(items, open(os.path.join(BDIR, slug + '.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
    print('  wrote', slug, 'catalog', len(items), 'bytes', os.path.getsize(os.path.join(BDIR, slug + '.json')))
    p['kind'] = 'brand'
    p['indexable'] = p['products'] >= 20 and p['shopCount'] >= 3
    # Keep a live page only when the catalog has real matching products at useful depth.
    if p['products'] >= 15 and p['shopCount'] >= 3:
        pages[slug] = p
        brand_slugs.append(slug)
        print(slug, 'brand', 'shops', p['shopCount'], 'ln', p['lightning'], 'products', p['products'], 'index', p['indexable'])
        for s in p['sample'][:5]:
            print('   ', s['price'], s['cur'], s['title'][:90])
    else:
        print(slug, 'SKIP', 'shops', p['shopCount'], 'products', p['products'])

# Lightning hub: listable Lightning shops by unique product count + sample
ln_shops = {sid: len(per_shop_all.get(sid, {})) for sid, d in docs.items() if listable(d) and sid in mshops and ln(sid)}
ln_shops.update({sid: 0 for sid, d in docs.items() if listable(d) and sid not in mshops and ln(sid)})
top = sorted(ln_shops.items(), key=lambda kv: -kv[1])
lightning = {'shops': len(ln_shops), 'products': sum(ln_shops.values()), 'top': [{'id': sid, 'n': n} for sid, n in top[:48]],
             'sample': sample({sid: list(per_shop_all[sid].values())[:400] for sid, _ in top[:60] if sid in per_shop_all}, limit=12, per_shop=1)}
print('lightning', lightning['shops'], lightning['products'])
json.dump({'builtAt': meta.get('builtAt'), 'pages': pages, 'brands': brand_slugs, 'lightning': lightning}, open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
print('bytes', os.path.getsize(OUT))
