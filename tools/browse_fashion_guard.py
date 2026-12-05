"""Post-classification guard (2026-12-04, the maintainer: "Some tea thing on the clothing part").

Only moves items OUT of fashion nodes (plus tea items stuck in 'other'):
  tea drinks (Guya "Hibiskus Tee", Meileaf)         -> food/drinks/tea
  car-parts shops (Boss Auto Spares, Sun Transmissions, Sportmax) -> auto/car-parts
  flower delivery (abcFlora)                         -> gifts/flowers (balloons -> gifts/party, cakes -> sweets)
  lighting shops (LampsUSA)                          -> home/decor/lighting
  Jeep sunshades (Spiderweb Shade)                   -> auto/car-accessories
  musical instruments (Scan UK instruments)          -> media/instruments
  tabletop wargames (Wayland Games)                  -> toys/toys-games/board-games
  music production downloads (MyLoops)               -> media/music
  party supplies (Dalia Party)                       -> gifts/party
  3D printers (Prusa3D)                              -> tech/computers/printers
  grow-shop fittings ("4mm Airline Tee")             -> home/garden
  Tangle Teezer hair brushes                         -> beauty/beauty/haircare
Shop niches come from the shop's own sells line / tags in app/data/search-index.json (shop category),
combined with title context. Real clothing (T-shirts, hoodies, majica, beanies ...) always stays. Zero AI.
"""
import json, os, re

_B = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
_SHOP = None
_NAME = {}

def _shop_name(shop_id):
    _shop_text()
    return _NAME.get(shop_id, '')

def _shop_text():
    global _SHOP
    if _SHOP is None:
        m = {}
        try:
            for d in json.load(open(os.path.join(_B, 'app', 'data', 'search-index.json')))['docs']:
                tags = d.get('tags') or []
                if not isinstance(tags, list):
                    tags = [str(tags)]
                m[d.get('id')] = ((d.get('sells') or '') + ' | ' + ' , '.join(str(t) for t in tags) + ' | ' + (d.get('category') or '')).lower()
                _NAME[d.get('id')] = (d.get('name') or '').strip().lower()
        except Exception:
            m = {}
        _SHOP = m
    return _SHOP

# ---- real clothing: never moved by this guard
_WEAR = re.compile(
    r'\b(t[\s-]?shirts?|tshirt|tee[\s-]?shirts?|hoodies?|hoody|sweatshirts?|sweatpants|sweaters?|pullovers?|crewnecks?|'
    r'majica|majice|majicu|mikina|mikiny|tričko|tricko|koszulk\w*|póló|polo\s*shirts?|poloshirt|tank\s*tops?|'
    r'beanies?|snapbacks?|trucker\s+hats?|baseball\s+caps?|dad\s+hats?|bucket\s+hats?|'
    r'jackets?|(?<!thin\s)coats?|trousers|pants|jeans|shorts|dress|skirt|leggings|pyjamas?|pajamas?|'
    r'rashguard|jersey\s+(shirt|top))\b', re.I)
_SOCKS_WEAR = re.compile(r'\bsocks?\b', re.I)
_SOCKS_PART = re.compile(r'\b(silicone|nozzle|heatercore|filter|dust|revo|nextruder|pre-?filter)\b', re.I)
_BACKPACK_WEAR = re.compile(r'\bbackpacks?\b', re.I)

_PAINT = re.compile(r'\b\d+\s?ml\b|\bpaints?\b|two\s+thin\s+coats|citadel|vallejo|army\s+painter', re.I)
_CAR_SKIRT = re.compile(r'\b(side\s+skirts?|taillamp\s+skirt|skirt\s+(extension|slide)|boot\s+(spoiler|lid|struts?))\b', re.I)

def _is_wear(t, niche_shop=False):
    if _PAINT.search(t):
        return False
    if niche_shop and _CAR_SKIRT.search(t):
        return False
    w = _WEAR.search(t)
    if w and niche_shop == 'games' and w.group(1).lower() in ('jacket', 'jackets', 'coat', 'coats', 'dress', 'pyjamas', 'pajamas', 'pyjama', 'pajama'):
        w = None  # miniature figures / model paints ("Winter Coat US Army", "Campaign Dress")
    if w and niche_shop and w.group(1).lower().startswith('skirt') and not re.search(r'\b(dress|women|ladies|mini|midi)\b', t, re.I):
        w = None  # car side skirts / taillamp skirts
    if w:
        return True
    if _SOCKS_WEAR.search(t) and not _SOCKS_PART.search(t) and niche_shop != 'games':
        return True
    if _BACKPACK_WEAR.search(t) and niche_shop != 'games':
        return True
    return False

# ---- tea
_TEA_WORD = re.compile(r'(?<![\w-])(tee|tees|tea|thé|thee|chai)(?![\w-])', re.I)
_TEA_NOT = re.compile(r'\b(golf|airline|pipe|inspection|fitting|joint|connector|piece|tangle|towel|towels|pot|pots|kettle|strainer|'
                      r'stratiiv?ng|infuser|mug|cup|cups|bowl|caddy|gaiwan|set|spoon|tray|light|lights|candle|soap|shirt|t-shirt)\b', re.I)
_TEA_SHOP = re.compile(r'\bteas?\b|guayusa|matcha', re.I)
_TEA_SHOP_NOT = re.compile(r'trading\s+cards?|cigarette', re.I)

# ---- shop niches (shop sells/tags text)
_NICHE = [
    ('auto', re.compile(r'(?=.*\b(cars?|auto|vehicle|transmission|tuning|unimog)\b).*(car parts|auto spares|auto parts|spare parts|performance parts|tuning parts|transmission (and|&) power)', re.I)),
    ('autoacc', re.compile(r'sunshades?\b.{0,40}\b(jeep|wrangler|bronco|gladiator)|\b(jeep|wrangler|bronco)\b.{0,40}sunshades?', re.I)),
    ('flowers', re.compile(r'flower (and|&) gift delivery|flowers?, bouquets|cut flowers|flower delivery', re.I)),
    ('lighting', re.compile(r'^(lamps|lighting)\b|lamps and lighting|lighting fixtures', re.I)),
    ('games', re.compile(r'wargam|tabletop|miniatures, board games', re.I)),
    ('musicprod', re.compile(r'sample packs|daw templates|midi packs', re.I)),
    ('party', re.compile(r'^(party\b|balloons?\b)|balloon shop|party decorations, balloons', re.I)),
    ('3d', re.compile(r'3d[- ]printers?\b', re.I)),
    ('grow', re.compile(r'hydroponics', re.I)),
]
_NICHE_CACHE = {}

def _niches(shop_id):
    v = _NICHE_CACHE.get(shop_id)
    if v is None:
        txt = _shop_text().get(shop_id, '')
        sells = txt.split(' | ')[0]
        v = set()
        for name, rx in _NICHE:
            if rx.search(sells):
                v.add(name)
        if 'tea' not in v and _TEA_SHOP.search(txt) and not _TEA_SHOP_NOT.search(txt) and 'food & beverages' in txt:
            v.add('tea')
        _NICHE_CACHE[shop_id] = v
    return v

# ---- title context
_INSTR = re.compile(r'\b(guitars?|basses|bass\s+guitar|drums?|drum\s*(kit|machine)|cymbals?|hi-?hats?|synthesi[sz]ers?|synth|keyboards?\s+(midi|workstation)|'
                    r'pianos?|ukulele|violins?|saxophones?|trumpets?|trombones?|microphones?|mixers?|audio\s+interface|pedalboards?|'
                    r'effects?\s+pedals?|guitar\s+pedals?|turntables?|dj\s+(controller|mixer)|groovebox|drum\s+machine|'
                    r'fender|gibson|epiphone|ibanez|gretsch|jackson|squier|yamaha\s+(pacifica|revstar|fg|fs)|martin\s+guitar|taylor\s+guitar|'
                    r'roland|korg|moog|arturia|novation|native\s+instruments|akai|alesis|nord|sequential|behringer|mackie|tascam|focusrite|'
                    r'zildjian|meinl|sabian|mapex|tama|pearl\s+(export|masters)|shure|sennheiser|rode|neumann|audio-technica)\b', re.I)
_INSTR_NOT = re.compile(r'\b(keyboard|mouse|mice|keycaps?|webcam|monitor|laptop|usb\s+(hub|stick|flash|drive)|ssd|hdd|nvme|router|'
                        r'hoodie|t-?shirt|shirt|cap\b.*\b(usb|port)|backpack|rucksack)\b', re.I)
_KEYBOARD_MUSIC = re.compile(r'\b(midi|synthesi[sz]er|synth|piano|stage\s+piano|workstation|digital\s+piano|keys)\b', re.I)
_FLOWER_BALLOON = re.compile(r'\bballoons?\b', re.I)
_FLOWER_CAKE = re.compile(r'\bcakes?\b', re.I)
_FLOWER_TEDDY = re.compile(r'\bteddy\b', re.I)
_SUNSHADE = re.compile(r'\b(sun\s*shades?|shade\s+top|solar\s+shield|mesh\s+shade)\b', re.I)
_GROW_TEE = re.compile(r'\bairline\s+tee\b|\btee\s+(piece|connector|fitting|joint)\b', re.I)
_TANGLE = re.compile(r'\btangle\s+tee(zer)?\b', re.I)
_YIXING = re.compile(r'\byixing\b|\b(tea\s*pot|teapot)\b', re.I)
# musical-instrument context (only used for Scan UK, whose sells line says PC components)
_MINSTR = re.compile(r'\b(guitars?|les\s+paul|stratocaster|telecaster|bass\s+guitar|\d-string|basswood|mahogany\s+body|maple\s+top|spruce\s+top|fingerboard|pickguard|tremolo|'
                     r'drums?(?!\s+(vacuum|unit))|cymbals?|hi[\s-]?hats?|synthesi[sz]ers?|synth|pianos?|ukulele|violins?|saxophones?|'
                     r'pedalboards?|effects?\s+pedals?|guitar\s+strings|pickups?|drumsticks?|cajon|bongos?|congas?|tambourines?|harmonicas?|gong|decksaver|'
                     r'gig\s*bags?|instrument|crash(?!\s*(test|helmet))|ride\s+cymbal|midi\s+keyboard|stage\s+piano|amp\s+cover|'
                     r'd\'addario|ernie\s+ball|zildjian|meinl|sabian|fender\s+guitars|epiphone|ibanez|gretsch|squier|mapex|tama|ludwig|dw\s+\d|dwcp\d*|protection\s+racket|spira|jet\s+-\s|faith\s+-|jackson\s+-|gibson\s+-|fender\s+-|roland\s+-)', re.I)
_MINSTR_NOT = re.compile(r'\b(hoodie|t-?shirt|sweatshirt|jersey|polo|snapback|baseball\s+cap|inner\s+fender|fender\s+liner|manfrotto|tripod)\b', re.I)
_SCAN_BRAND = re.compile(r'^\s*(?:\((?:open box|b-stock|used|ex-demo|clearance|refurbished|refurb)[^)]*\)\s*)*(legator|studiologic|dw|gibraltar|roland|mackie|tascam|nux|boss|equinox|jet|fairclough|natal|dr\s+listons)\s+-\s', re.I)
_INSTR_SHOPS = {'scan uk'}


# 2026-12-04  leftovers
_FRAG = re.compile(r'\b(eau\s+de\s+(parfum|toilette|cologne)|edt|edp|parfum|perfume|cologne)\b|სუნამო', re.I)
_FRAG_NOT = re.compile(r'\b(sunglasses|t-?shirt|hoodie)\b', re.I)
_LIGHTER_GAS = re.compile(r'\bplin\s+za\s+upalja|\bbutane\b|\blighter\s+(gas|refill)\b', re.I)
_INSPECT_TEE = re.compile(r'\binspection\s+tees?\b', re.I)
_KICK_TEE = re.compile(r'\bkicking\s+tees?\b', re.I)
_FUNKO = re.compile(r'^\s*funko\s+pop!', re.I)
_FUNKO_WEAR = re.compile(r'\b(tee|t-?shirt|tri[čc]ko|hoodie|mikina|sweatshirt|tee\s+box)\b', re.I)

def fashion_guard(key, how, title, shop_id):
    if not key:
        return key, how
    t = title or ''
    in_fashion = key == 'fashion' or key.startswith('fashion/')
    niches = None
    # tea stuck in 'other' (Guya "Orangen Tee (Bitter-Orange)")
    if key == 'other' and _TEA_WORD.search(t) and not _is_wear(t) and not _TEA_NOT.search(t):
        if 'tea' in _niches(shop_id):
            return 'food/drinks/tea', 'r'
        return key, how
    if not in_fashion:
        return key, how
    # title-only: Tangle Teezer
    if _TANGLE.search(t) and not re.search(r't-?shirt|hoodie', t, re.I):
        return 'beauty/beauty/haircare', 'r'
    # 2026-12-04 : leftover title-only groups (Polo perfumes, lighter gas, inspection/kicking tees, Funko figures)
    if _FRAG.search(t) and not _FRAG_NOT.search(t):
        return 'beauty/beauty/fragrance', 'r'
    if _LIGHTER_GAS.search(t):
        return 'home', 'r'
    if _INSPECT_TEE.search(t):
        return 'tech/electrical/electrical', 'r'
    if _KICK_TEE.search(t):
        return 'sports/team-sports', 'r'
    if _FUNKO.search(t) and not _FUNKO_WEAR.search(t):
        return 'toys/toys-games/figures', 'r'
    niches = _niches(shop_id)
    # Scan UK: musical instruments / instrument accessories stuck in fashion
    if _shop_name(shop_id) in _INSTR_SHOPS:
        sb = _SCAN_BRAND.search(t)
        brand_ok = bool(sb) and sb.group(1).lower() != 'equinox'
        if not _is_wear(t) and not _MINSTR_NOT.search(t) and (_MINSTR.search(t) or brand_ok):
            return 'media/instruments', 'r'
        return key, how
    if not niches:
        return key, how
    if 'tea' in niches:
        if (_TEA_WORD.search(t) or _YIXING.search(t)) and not _is_wear(t) and not _TEA_NOT.search(t):
            return 'food/drinks/tea', 'r'
        return key, how
    ns = 'games' if 'games' in niches else ('auto' if niches & {'auto', 'autoacc'} else False)
    if _is_wear(t, niche_shop=ns):
        return key, how
    if 'grow' in niches and _GROW_TEE.search(t):
        return 'home/garden', 'r'
    if 'auto' in niches:
        return 'auto/car-parts', 'r'
    if 'autoacc' in niches:
        # sunshades and Jeep storage bags; merch (hoodie, t-shirt, hats) is kept by _is_wear
        if re.search(r'\b(hats?|caps?)\b', t, re.I) and not _SUNSHADE.search(t):
            return key, how
        return 'auto/car-accessories', 'r'
    if 'flowers' in niches:
        if _FLOWER_BALLOON.search(t):
            return 'gifts/party', 'r'
        if _FLOWER_CAKE.search(t):
            return 'food/groceries/sweets', 'r'
        if _FLOWER_TEDDY.search(t):
            return 'toys/toys-games/dolls-plush', 'r'
        return 'gifts/flowers', 'r'
    if 'lighting' in niches:
        return 'home/decor/lighting', 'r'
    if 'games' in niches:
        return 'toys/toys-games/board-games', 'r'
    if 'musicprod' in niches:
        return 'media/music', 'r'
    if 'party' in niches:
        return 'gifts/party', 'r'
    if '3d' in niches:
        return 'tech/computers/printers', 'r'
    return key, how
