#!/usr/bin/env python3
"""Category tree for the admin-only /admin/browse test (NetOnNet-style departments).
Deterministic, zero AI tokens: title keyword rules (many languages) first, then the product's
prodcat node (tools/prodcat.py, via the index), then a per-shop default for single-purpose shops.
A product may sit on a category (level 2) without a subcategory; it still shows on the category page."""
import re

# (id, label, [(id, label, [(id, label), ...]), ...])
TREE = [
 ('tech', 'Tech', [
   ('phones', 'Phones & wearables', [('smartphones', 'Smartphones'), ('smartwatches', 'Smartwatches & wearables'), ('phone-accessories', 'Phone accessories')]),
   ('computers', 'Computers', [('laptops', 'Laptops'), ('desktops', 'Desktop PCs'), ('monitors', 'Monitors'), ('components', 'PC components'),
                               ('peripherals', 'Keyboards & mice'), ('storage', 'Storage & memory'), ('networking', 'Networking'),
                               ('printers', 'Printers & ink'), ('computer-accessories', 'Cables & computer accessories')]),
   ('tablets', 'Tablets & e-readers', [('tablets', 'Tablets'), ('ereaders', 'E-readers'), ('tablet-accessories', 'Tablet accessories')]),
   ('tv', 'TV & video', [('tvs', 'TVs'), ('projectors', 'Projectors'), ('media-players', 'Streaming & media players'), ('tv-accessories', 'TV accessories')]),
   ('audio', 'Audio', [('headphones', 'Headphones & earbuds'), ('speakers', 'Speakers'), ('hifi', 'Hi-fi & amplifiers'), ('pro-audio', 'Pro audio & DJ')]),
   ('gaming', 'Gaming', [('consoles', 'Consoles'), ('video-games', 'Video games'), ('controllers', 'Controllers & console accessories'), ('gaming-gear', 'Gaming headsets, chairs & gear'), ('digital', 'Game codes & top-ups')]),
   ('cameras', 'Cameras & drones', [('cameras', 'Cameras'), ('lenses', 'Lenses'), ('action-cameras', 'Action cameras'), ('drones', 'Drones'), ('camera-accessories', 'Camera accessories')]),
   ('smart-home', 'Smart home', [('security', 'Security cameras & alarms'), ('smart-devices', 'Smart plugs, lights & hubs')]),
   ('bitcoin', 'Bitcoin hardware', [('hardware-wallets', 'Hardware wallets'), ('mining', 'Mining'), ('nodes', 'Nodes')]),
   ('electrical', 'Electrical & components', [('electronic-components', 'Electronic components'), ('electrical', 'Electrical installation'), ('batteries', 'Batteries & power')]),
 ]),
 ('fashion', 'Fashion', [
   ('clothing', 'Clothing', [('tops', 'T-shirts & tops'), ('hoodies', 'Hoodies & sweatshirts'), ('jackets', 'Jackets & coats'),
                             ('trousers', 'Trousers, jeans & shorts'), ('dresses', 'Dresses & skirts'), ('underwear', 'Underwear, socks & sleepwear'),
                             ('swimwear', 'Swimwear'), ('shirts', 'Shirts & knitwear')]),
   ('shoes', 'Shoes', [('sneakers', 'Sneakers'), ('boots', 'Boots'), ('sandals', 'Sandals & slippers')]),
   ('bags', 'Bags & wallets', [('handbags', 'Handbags'), ('backpacks', 'Backpacks'), ('wallets', 'Wallets')]),
   ('accessories', 'Accessories', [('hats', 'Hats & caps'), ('sunglasses', 'Sunglasses'), ('belts', 'Belts'), ('scarves', 'Scarves & gloves')]),
 ]),
 ('jewelry', 'Jewelry, gold & watches', [
   ('jewelry', 'Jewelry', [('rings', 'Rings'), ('necklaces', 'Necklaces & pendants'), ('earrings', 'Earrings'), ('bracelets', 'Bracelets'), ('gemstones', 'Diamonds & gemstones')]),
   ('watches', 'Watches', [('wristwatches', 'Wristwatches'), ('watch-accessories', 'Watch straps & accessories')]),
   ('bullion', 'Gold & silver', [('gold', 'Gold'), ('silver', 'Silver')]),
 ]),
 ('home', 'Home & garden', [
   ('furniture', 'Furniture', [('sofas', 'Sofas & armchairs'), ('chairs', 'Chairs'), ('tables', 'Tables & desks'), ('beds', 'Beds & mattresses'), ('storage-furniture', 'Storage & shelving'), ('outdoor-furniture', 'Garden furniture')]),
   ('kitchen', 'Kitchen & dining', [('cookware', 'Pots, pans & knives'), ('tableware', 'Tableware & glasses'), ('kitchen-appliances', 'Kitchen appliances'), ('coffee-machines', 'Coffee machines')]),
   ('appliances', 'Appliances', [('vacuums', 'Vacuum cleaners'), ('large-appliances', 'Washers, fridges & ovens'), ('climate', 'Heating, fans & air')]),
   ('decor', 'Decor & lighting', [('lighting', 'Lighting'), ('decor', 'Decor'), ('textiles', 'Bedding & textiles')]),
   ('garden', 'Garden', [('plants', 'Plants & seeds'), ('garden-tools', 'Garden tools & watering'), ('grills', 'Grills & outdoor cooking')]),
   ('tools', 'Tools & DIY', [('power-tools', 'Power tools'), ('hand-tools', 'Hand tools'), ('hardware', 'Hardware & building')]),
   ('energy', 'Energy & solar', [('solar', 'Solar panels'), ('power-stations', 'Power stations & inverters')]),
   ('cleaning', 'Cleaning & household', []),
 ]),
 ('beauty', 'Beauty & health', [
   ('beauty', 'Beauty', [('skincare', 'Skincare'), ('makeup', 'Makeup'), ('haircare', 'Hair care'), ('fragrance', 'Fragrance'), ('bath-body', 'Bath & body')]),
   ('health', 'Health', [('supplements', 'Vitamins & supplements'), ('sports-nutrition', 'Sports nutrition'), ('medicine', 'Medicine'), ('medical', 'Medical & first aid')]),
 ]),
 ('food', 'Food & drink', [
   ('drinks', 'Drinks', [('coffee', 'Coffee'), ('tea', 'Tea'), ('wine', 'Wine'), ('beer', 'Beer'), ('spirits', 'Spirits'), ('soft-drinks', 'Soft drinks & juice')]),
   ('groceries', 'Food', [('pantry', 'Pantry'), ('snacks', 'Snacks'), ('sweets', 'Sweets & chocolate'), ('meat', 'Meat & fish'), ('produce', 'Fruit & veg'), ('honey', 'Honey')]),
 ]),
 ('sports', 'Sports & outdoors', [
   ('fitness', 'Fitness', []), ('cycling', 'Cycling', []), ('outdoor', 'Outdoor & camping', []),
   ('hunting', 'Hunting, shooting & fishing', []), ('team-sports', 'Team & ball sports', []), ('water-sports', 'Water & winter sports', []),
 ]),
 ('toys', 'Toys, kids & baby', [
   ('lego', 'LEGO', []),
   ('toys-games', 'Toys & games', [('board-games', 'Board & tabletop games'), ('trading-cards', 'Trading cards'), ('figures', 'Figures & collectibles'),
                                  ('dolls-plush', 'Dolls & plush'), ('rc-models', 'RC & model kits'), ('puzzles', 'Puzzles')]),
   ('baby', 'Baby & kids', [('strollers', 'Strollers & car seats'), ('baby-care', 'Baby care')]),
 ]),
 ('auto', 'Auto & moto', [
   ('car-parts', 'Car parts', []), ('car-accessories', 'Car accessories & care', []), ('tyres', 'Tyres & wheels', []), ('moto', 'Motorcycle', []),
 ]),
 ('media', 'Books, art & music', [
   ('books', 'Books', []), ('art', 'Art & prints', []), ('music', 'Music & vinyl', []), ('movies', 'Movies', []),
   ('instruments', 'Musical instruments', []), ('crafts', 'Crafts & sewing', []),
 ]),
 ('pets', 'Pets', [('dogs', 'Dogs', []), ('cats', 'Cats', [])]),
 ('office', 'Office & stationery', []),
 ('gifts', 'Gifts & party', [('flowers', 'Flowers', []), ('party', 'Party supplies', [])]),
 ('travel', 'Travel & services', [
   ('travel-gear', 'Luggage & travel', []), ('trips', 'Trips & experiences', []), ('digital', 'Software & digital', []),
 ]),
 ('other', 'Needs a better home', []),
]

def all_nodes():
    """[(key, label, level, parent)] with keys 'dept', 'dept/cat', 'dept/cat/sub'."""
    out = []
    for d, dl, cats in TREE:
        out.append((d, dl, 1, ''))
        for c, cl, subs in cats:
            out.append((f'{d}/{c}', cl, 2, d))
            for s, sl in subs:
                out.append((f'{d}/{c}/{s}', sl, 3, f'{d}/{c}'))
    return out

NODE_KEYS = {k for k, *_ in all_nodes()}

import browse_rules
import browse_fashion_guard as _fashion_guard
import browse_metal_guard as _metal_guard
import browse_kitchen_guard as _kitchen_guard

EXCLUDED_NODES = ('adult', 'vape', 'health/cbd')
NODE_MAP = {
 'electronics': 'tech', 'electronics/accessories': 'tech', 'electronics/computers': 'tech/computers', 'electronics/audio': 'tech/audio',
 'electronics/gaming': 'tech/gaming', 'electronics/phones': 'tech/phones', 'electronics/smarthome': 'tech/smart-home',
 'electronics/cameras': 'tech/cameras', 'electronics/bitcoin': 'tech/bitcoin', 'electronics/components': 'tech/electrical/electronic-components',
 'electronics/tablets': 'tech/tablets', 'electronics/wearables': 'tech/phones/smartwatches',
 'fashion': 'fashion', 'fashion/clothing': 'fashion/clothing', 'fashion/shoes': 'fashion/shoes', 'fashion/accessories': 'fashion/accessories',
 'fashion/jewelry': 'jewelry/jewelry', 'fashion/watches': 'jewelry/watches',
 'home': 'home', 'home/furniture': 'home/furniture', 'home/kitchen': 'home/kitchen', 'home/garden': 'home/garden', 'home/decor': 'home/decor/decor',
 'home/energy': 'home/energy', 'home/cleaning': 'home/cleaning', 'tools': 'home/tools',
 'beauty': 'beauty/beauty', 'beauty/skincare': 'beauty/beauty/skincare', 'beauty/makeup': 'beauty/beauty/makeup', 'beauty/hair': 'beauty/beauty/haircare',
 'beauty/fragrance': 'beauty/beauty/fragrance', 'beauty/bath': 'beauty/beauty/bath-body',
 'health': 'beauty/health', 'health/supplements': 'beauty/health/supplements', 'health/medicine': 'beauty/health/medicine', 'health/medical': 'beauty/health/medical',
 'food': 'food', 'food/coffee': 'food/drinks/coffee', 'food/alcohol': 'food/drinks', 'food/alcohol/wine': 'food/drinks/wine', 'food/alcohol/beer': 'food/drinks/beer',
 'food/alcohol/spirits': 'food/drinks/spirits', 'food/drinks': 'food/drinks/soft-drinks', 'food/honey': 'food/groceries/honey', 'food/meat': 'food/groceries/meat',
 'food/pantry': 'food/groceries/pantry', 'food/produce': 'food/groceries/produce', 'food/snacks': 'food/groceries/snacks', 'food/sweets': 'food/groceries/sweets',
 'sports': 'sports', 'sports/cycling': 'sports/cycling', 'sports/fitness': 'sports/fitness', 'sports/outdoor': 'sports/outdoor', 'sports/team': 'sports/team-sports',
 'toys': 'toys/toys-games', 'baby': 'toys/baby', 'art': 'media/art', 'books': 'media/books', 'auto': 'auto', 'pets': 'pets', 'office': 'office',
 'gifts': 'gifts', 'gifts/party': 'gifts/party', 'travel': 'travel', 'services': 'travel/digital',
}
# business category of the shop -> prodcat top levels that a shop-inferred (src 2) node may have
PCAT_OK = {'Tech': {'electronics', 'office', 'tools', 'home', 'auto', 'services'}, 'Apparel': {'fashion', 'sports', 'baby'},
           'Jewelry': {'fashion'}, 'Food & Beverages': {'food', 'health'}, 'Health': {'health', 'beauty', 'sports'},
           'Home': {'home', 'tools', 'baby', 'pets', 'gifts', 'office', 'beauty'}, 'Art & Collectibles': {'art', 'toys', 'books', 'gifts', 'home'},
           'Media': {'books', 'art'}, 'Travel': {'travel'}}
# single-purpose shops (their own catalogs): default for products no title rule placed. (key, src2_only)
SHOP_DEFAULT = {
 'cmwtdlqsj00alk107kdrvkeq4': ('tech/gaming/digital', 2),
 'cmj64aqu50051p7080kce27l9': ('toys/toys-games/trading-cards', 2),
 'x25674fad4360d949ff53bc8f': ('toys/toys-games/trading-cards', 2), 'cmj63llpu0045p7080t1rjy1s': ('toys/toys-games/board-games', 0),
 'xbd788e27ff51fb245238d0c5': ('auto', 2), 'x28a3e477c8f37abad673b416': ('media/music', 2), 'xf584f2b71bec19a8fc94c7b2': ('home/furniture', 0),
 'x7b671f6e6c7eb3eb45d7fe9d': ('beauty/health', 0), 'xcf85ecb33353972d96ecdbc9': ('home/tools', 0), 'cmwtceaql0001l107pmi7pvva': ('media/books', 0),
 'cmwtdlqrw00afk107monf9jwl': ('gifts/flowers', 0), 'x1b19224ab55fccd97f66f0b3': ('auto/car-parts', 0), 'cmwtdlqjq008dk107n9i5ys7m': ('home/decor/lighting', 0),
 'xb2cd105e641d4516326dd01d': ('home/appliances', 1), 'x2583e3f492e0d3174481948a': ('jewelry/jewelry/gemstones', 0), 'cmwtdlqsr00ank107ozpsvsqy': ('media/music', 0),
 'x25e1fabdd6275edac9412f25': ('sports/hunting', 0), 'cmwtdlqg5007fk107qu1rcob6': ('sports/hunting', 0), 'xae303ff91d0a07615b452de7': ('toys/baby', 0),
 'cmwtdlq7i005dk107zwdez1kp': ('home/garden/plants', 0), 'xb0a1b92181b63735764941f1': ('gifts/party', 0), 'cmj4kmklr000lp708p3vknybq': ('jewelry/watches/wristwatches', 0),
 'cmwtdlpy50039k107aiyqqx4j': ('jewelry/jewelry', 0), 'cmwtdlqpv009xk107omnw71cd': ('auto/car-parts', 0), 'x0ad30ef123bc56b578ff2c6b': ('beauty/health', 0),
 'xa9cd53421a4c0c1745a9ed35': ('media/crafts', 0), 'cmgccgbpi000xuu08g6p8lkrd': ('tech/audio', 0), 'cmwtdlqfb0077k107e7vfb3kj': ('toys/toys-games/figures', 0),
 'cmj4lwef1002fp7082nby8umc': ('jewelry/watches/wristwatches', 0), 'cme4rgp01004nqr01hujykpqw': ('tech/audio/pro-audio', 0), 'xfc7d55e361a436a384930b23': ('home/energy', 0),
 'x253ce843697805a1f74d130b': ('media/books', 0), 'x34c318f7bb3c8a2f12f5da10': ('home/appliances/vacuums', 0), 'x001533d09491e2cbcc223abb': ('toys/toys-games/figures', 0),
 'cmj43wu0m000jpl08amuc4di1': ('media/instruments', 1),
}

# digital items first: game accounts / top-ups / vouchers, then other subscriptions and codes
_GAME_CTX = r'(game\s*pass|psn|playstation\s+(network|plus|store)|ps\s*plus|xbox\s+(live|gift|game\s*pass|card)|steam\s+(wallet|gift)|nintendo\s+eshop|eshop|v-?bucks|robux|riot\s+points|valorant|genshin|honkai|mobile\s+legends|free\s+fire|pubg|dragon\s+ball|fortnite|roblox|clash\s+of|brawl\s+stars|pok[eé]mon\s+go|fifa\s+points|fc\s+points|minecraft|league\s+of\s+legends|apex\s+coins|call\s+of\s+duty\s+points|razer\s+gold|blizzard|battle\.net|ea\s+play|ubisoft\s*\+|apex\s+legends|riot\s+(access|games)|sea\s+of\s+thieves|halo\s+infinite|xbox|playstation|nintendo(?!\s+switch\s+(game|oled|lite|console))|steam\b(?!\s*(deck|cleaner|iron|mop|oven))|gaming\b(?=(?:\s+\S+){0,4}\s+(?:gift\s*cards?|giftcard|e-?gift|voucher)\b))'
_DIGI = r'(account|konto|cuenta|top-?up|recharge|card|voucher|kup[oó]n|code|points|diamonds|gems|coins|credits|membership|months?|měsíc\w*|subscription|crystals|uc|primogems|orbs|tokens|wallet|gift)'
_PRE = [
    ('tech/gaming/digital', re.compile(r'\b' + _GAME_CTX + r'\b.{0,60}\b' + _DIGI + r'\b|\b' + _DIGI + r'\b.{0,40}\b' + _GAME_CTX + r'\b', re.I)),
    ('travel/digital', re.compile(r'\|\s*\d+\s*(months?|years?|days?)\b|\b(\d+\s*(months?|monate|mois|meses)\s+(subscription|abo|plan|access)|subscription|abonnement|flexepin|recharge\s+card|top-?up\s+card|e-?sim\s+data|vpn)\b', re.I)),
    ('gifts/party', re.compile(r'\b(adventskalender|advent\s*calendar|calendrier\s+de\s+l.avent|calendario\s+de\s+adviento|kalendarz\s+adwentowy|svjećic[ae]\s+za\s+tortu|rođendanske?\s+svjećic[ae]|cake\s+candles?|birthday\s+candles?)\b', re.I)),
    ('other', re.compile(r'\b(donation|donate|spende|tip\s+jar|repair\s+services?|consultation|mentor[ií]a|course|kurs)\b', re.I)),
]
_NOT_DIGI_GAMING = re.compile(r'\b(controller|headset|console|keyboard|mouse|chair|figure|plush|t-?shirt|hoodie|mug|tcg|trading\s+card|card\s+game|booster|sleeves?|deck|board\s*game|playmat|dice|binder|tin|blister|graded|psa|holo|foil|(?<!gift\s)(?<!gift-)cards)\b|\b(graphics|sound|video|capture|network|memory|sd|micro\s*sd|sim|expansion|riser|pci-?e?)\s+cards?\b|\bgddr\d|\b(geforce|radeon|rtx\s*\d{3,4})\b|\b(gaming\s+mat|play\s*mat|game\s*mat|mat\s+for)\b|\bstencils?\b|\bgaming\s+tokens?\b|\bgame\s+key\s+card\b|\bmicro\s*sd\b|\bsd\s*express\b|\bmicro\s*xc\b|\b3d\s+printed\b|\bmemory\s+cards?\b', re.I)
# shop-default / node-fallback results are vetoed when the title clearly belongs elsewhere
VETO = {
    'fashion': re.compile(r'\b(golf\s+tees?|tees?\s+\(|coasters?|nvidia|jetson|module|gpu|ssd|ddr\d|lpddr\w*|cortex|processor|barrel|ported|glock|g17|holster|ammo|monkey|plush|toy|novel|paperback|hardcover|mugs?|hrn[čc]ek|tasse|šálka|kubek|decals?|stickers?|aufkleber|fridge|refrigerator|kühlschrank|steam\s+iron|iron|press|side\s+steps|tie\s+rod|candy|salt|pill|machine|seal\s+bag|vacuum\s+bag|knee\s+sleeve|tin|mints|book|poster|canvas\s+print|metal\s+print|art\s+print|photo\s+print|poster\s+print|gicl[eé]e|cards?|figure|figurine|collectors?\s+box|bike|bicycle|helmet|tent|grill|kettle|lamp|charger|cable|phone|laptop|tv|speaker|supplement|capsules|oil|tea|coffee|whisk|matcha|besen|wallpaper|wallpapers|wall\s*paper|wrapping\s+paper|gift\s*wrap|mural|top\s+coat|tee\s+piece|scratch\s+remover|swirl\s+marks|dimlux|rca|splitter|(dog|cat|pet|puppy|kitten)s?\s+(jacket|coat|sweater|hoodie|shirt|harness|collar|lead|leash|bed))\b', re.I),
    'tech': re.compile(r'\b(knife|messer|nakiri|blade|adventskalender|klemmbausteine|phone\s+drive|foundcare|aruba|care\s+pack|warranty|davinci|color\s+panel|paddle|pickleball|glass\s+cutter|footstool|cushion|book|novel|knee\s+sleeve|compression|candle|mug|t-?shirt|hoodie|sticker|poster|mentor\w*|course|ebook|vape|replacement\s+glass|kachel\w*|ofen|stove|fireplace|grow|seeds|tea|coffee|soap)\b', re.I),
}

# node-fallback is only used when the title also looks like that category (shop taxonomy is noisy)
FALLBACK_NEED = {
    'tech/tablets': re.compile(r'(?<![/\\])\b(galaxy\s+tab|tablet\b|tablette|surfplatta|kindle|kobo|e-?reader|pocketbook|tolino|ipad(\s+(pro|air|mini|\d))?)\b', re.I),
    'travel': re.compile(r'\\b(suitcase|luggage|koffer|trolley|hotel|flight|flug|tour|trip|safari|cruise|boarding|passport|visa)\\b', re.I),
    'media/books': re.compile(r'\b(paperback|hardcover|hardback|novel|isbn|e-?book|audiobook|taschenbuch|memoir|biograph|cookbook|manga|volume\s+\d)\b', re.I),
    'tech/phones': re.compile(r'\b(iphone|smartphone|handy|móvil|movil|gsm|galaxy\s+(s|a|z|m)\d|pixel\s*\d|xiaomi|redmi|oneplus|nothing\s+phone)\b', re.I),
    'fashion/clothing': re.compile(r'\b(shirt|t-?shirt|tee\b|hoodie|sweatshirt|jacket|coat|trousers|pants|jeans|shorts|dress|skirt|blouse|polo|jumper|sweater|cardigan|leggings?|underwear|socks?|swim|bikini|bra\b|boxers?|vest|parka|anorak|raincoat|trench)\b', re.I),
}

def classify(title, node, src, pcat, shop_id):
    return classify2(title, node, src, pcat, shop_id)[0]

def _classify2_raw(title, node, src, pcat, shop_id):
    """-> (tree key | 'other' | None, how): how r=title rule, s=shop default, n=node fallback, o=other."""
    if node and (node in EXCLUDED_NODES or node.startswith('adult')):
        return None, 'x'
    t = title or ''
    sd = SHOP_DEFAULT.get(shop_id)
    if sd and sd[1] == 2:
        # flag-2 shop default: title rules may override only with a strong conflicting product-type signal (2026-12-04)
        return _gated_sd_override(t, node, src, pcat, shop_id, sd)
    for key, rx in _PRE:
        if rx.search(t) and not (key == 'tech/gaming/digital' and _NOT_DIGI_GAMING.search(t)):
            return key, ('r' if key != 'other' else 'o')
    k, how = _classify(t, node, src, pcat, shop_id)
    if how == 'n' and k:
        need = FALLBACK_NEED.get(k) or FALLBACK_NEED.get('/'.join(k.split('/')[:2]))
        if need is not None and not need.search(t):
            return 'other', 'o'
    if k and k != 'other' and (how in ('s', 'n') or k.startswith('fashion')):
        v = VETO.get(k.split('/')[0])
        if v is not None and v.search(t):
            # r14: Hungarian "férfi/női/gyerek póló" t-shirts whose print is named "Poster" stay in fashion
            _poster_only = (k.split('/')[0] == 'fashion' and _POLO_TSHIRT.search(t)
                            and not v.search(re.sub(r'\bposters?\b', ' ', t, flags=re.I)))
            if not _poster_only:
                return 'other', 'o'
    if k and how in ('s', 'n') and k in _GATED_BASES:
        k2 = _strong_title_move(t, node, src, pcat, k)
        if k2:
            return k2, 'r'
    return k, how


# Strong product-type signals per destination leaf, used to let a title rule override a shop default or node fallback (2026-12-04)
def _dept(k):
    return (k or '').split('/')[0]

# (destination leaf, strong product-type regex). The destination must differ in department from the default.
_STRONG = [
    ('tech/phones', re.compile(r'\b(smartphone|iphone|moto\s+g\d+|galaxy\s+[sazm]\d+|pixel\s*\d|redmi|xiaomi\s+\d)\b', re.I)),
    ('food/drinks/coffee', re.compile(r'\b(nespresso|dolce\s+gusto|a\s+modo\s+mio)\b.{0,40}\bcapsul|\bcapsul\w*\b.{0,40}\b(nespresso|dolce\s+gusto|a\s+modo\s+mio)|\b(coffee\s+(capsules?|pods?|beans)|caff[eè]\s+(in\s+)?capsul\w*)\b', re.I)),
    ('home/kitchen/coffee-machines', re.compile(r'\b(coffee\s+grinder|hand\s+grinder|macinacaff[eè]|coffee\s+mill|kaffeem[üu]hle)\b', re.I)),
    ('beauty/health/medical', re.compile(r'\b(wound\s+dressing|dressing\s+cwl|gelling\s+fiber|surgical\s+tape|steri\s+drape)\b', re.I)),
    ('home/decor/textiles', re.compile(r'\b(pillow|jastuk|kissen)\b|\b(seat|car|sofa|chair)\s+cushion\b', re.I)),
    ('home/decor/decor', re.compile(r'\b(wall\s+mirror|decorative\s+mirror|ogledalo|spiegel|vase|vaso)\b', re.I)),
    ('home/furniture/tables', re.compile(r'\b(coffee\s+table|dining\s+table|side\s+table|esstisch|beistelltisch)\b', re.I)),
    ('fashion/clothing/shirts', re.compile(r'\b(t-?shirts?|hoodie|sweatshirt)\b', re.I)),
    ('fashion/bags', re.compile(r'\b(handbag|backpack|tote\s+bag|shoulder\s+bag)\b', re.I)),
    ('sports/cycling', re.compile(r'\b(bicycle|bike|bicikl|fahrrad|mtb|gravel)\s+(tires?|tyres?|reifen)|\b(tires?|tyres?)\b.*\b(bicycle|bike|tubeless|clincher|tubular|700\s*x|29)|\b700\s*x\s*\d+\b|\b(bicycle|bike)\s+(brake|chain|saddle)', re.I)),
    ('jewelry/watches/wristwatches', re.compile(r'\b(necklace|bracelet|pocket\s+watch)\b|\bpendant\b.{0,30}\b(necklace|gold|silver|diamond|chain)\b|\b(omega|seiko|citizen|rolex|tissot|longines)\b.*\b(watch|seamaster|speedmaster|constellation|de\s+ville|planet\s+ocean)\b', re.I)),
    ('media/music', re.compile(r'\b(vinyl|turntable|record\s+player|\(\(?lp\)?\)|\(\(?cd\)?\))\b', re.I)),
    ('media/books', re.compile(r'\b(paperback|hardcover|novel)\b', re.I)),
    ('toys/toys-games/rc-models', re.compile(r'\b(drift\s+racing\s+car|rc\s+(car|truck|crawler)|\d:(\d{1,2})\s+rtr|rtr\b.{0,20}\b4wd)\b', re.I)),
    ('home/appliances/climate', re.compile(r'\b(space\s+heater)\b', re.I)),
    ('gifts/flowers', re.compile(r'\b(cvijetni|flower\s+(arrangement|bouquet))\b', re.I)),
    # r14: USB-C / USB cables as an electronics accessory (gated; excludes car chargers, 12/24V, lighter splitters, docks/hubs)
    ('tech/computers/computer-accessories', re.compile(r'^(?!.*\b(auto|car|12\s*v|24\s*v|12/24\s*v|punjač\w*|charger|upaljač\w*|zapaljač\w*|usisavač\w*|pumpa|kompresor|starter|transmiter|transmitter|dock|hub|dac|iem|power\s*bank|powerbank)\b)(?=.*\busb(-?c|-?a)?\b)(?=.*\b(cable|kabel|kabl)\b).*$', re.I)),
]

# Gated override applies only to these base leaves (the Phase B targets); other shop defaults stay as they are (2026-12-04)
# r14: póló t-shirt exception to the fashion veto
_POLO_TSHIRT = re.compile(r'\b(férfi|női|gyerek)\s+póló\b', re.I)
_POLO_NOT_SHIRT = re.compile(r'\b(canvas\s+print|art\s+print|metal\s+print|framed|wall\s+art)\b', re.I)

_GATED_BASES = {'auto', 'beauty/health'}

def _strong_dest(t):
    return [dest for dest, rx in _STRONG if rx.search(t)]

def _sd_override_ok(t, base):
    d = _dept(base)
    return any(_dept(x) != d for x in _strong_dest(t))

def _title_rule_only(t, node, src, pcat):
    trusted = src != 2
    for key, rx, opt in browse_rules.R:
        if not rx.search(t):
            continue
        neg = opt.get('neg')
        if neg is not None and neg.search(t):
            continue
        if trusted and node:
            if opt.get('deny') and any(node == d or node.startswith(d + '/') for d in opt['deny']):
                continue
            if opt.get('nodes') and not any(node == d or node.startswith(d + '/') for d in opt['nodes']):
                continue
        elif opt.get('nodes'):
            continue
        return key, 'r'
    return None, 'o'

def _strong_title_move(t, node, src, pcat, base):
    """If base (shop default / node fallback) conflicts with a strong product-type signal, use the title rule
    when it lands in that signal's department; else use the strong destination itself."""
    dests = [x for x in _strong_dest(t) if _dept(x) != _dept(base)]
    if not dests:
        return None
    k2, h2 = _title_rule_only(t, node, src, pcat)
    if k2 and h2 == 'r' and _dept(k2) != _dept(base) and any(_dept(k2) == _dept(x) for x in dests):
        return k2
    return dests[0]

def _gated_sd_override(t, node, src, pcat, shop_id, sd):
    if sd[0] in _GATED_BASES and _sd_override_ok(t, sd[0]):
        k2 = _strong_title_move(t, node, src, pcat, sd[0])
        if k2:
            return k2, 'r'
    return sd[0], 's'

def _classify(title, node, src, pcat, shop_id, ignore_sd=False):
    t = title or ''
    trusted = src != 2
    sd = SHOP_DEFAULT.get(shop_id)
    if sd and sd[1] == 2 and not ignore_sd:
        return sd[0], 's'
    for key, rx, opt in browse_rules.R:
        if not rx.search(t):
            continue
        neg = opt.get('neg')
        if neg is not None and neg.search(t):
            continue
        if trusted and node:
            if opt.get('deny') and any(node == d or node.startswith(d + '/') for d in opt['deny']):
                continue
            if opt.get('nodes') and not any(node == d or node.startswith(d + '/') for d in opt['nodes']):
                continue
        elif opt.get('nodes'):
            continue
        return key, 'r'
    if sd and (sd[1] != 1 or src == 2):
        return sd[0], 's'
    if node:
        # product/shop taxonomy alone is noisy: it must agree with the shop's business category,
        # and only places a product at department level (category level for title-derived nodes)
        ok = PCAT_OK.get(pcat)
        if (ok and node.split('/')[0] in ok) or (not ok and src == 0):
            k = NODE_MAP.get(node)
            if k:
                return '/'.join(k.split('/')[:2 if src == 0 else 1]), 'n'
    return 'other', 'o'


# ---- 2026-12-04 health precision (the maintainer): a bare ingredient/keyword (zinc, magnesium, maca, capsule,
# supplement/suplemento, gummies, sachets, medication, moment) must not place an item in Health by itself.
_HEALTH_KEYS = ('beauty/health', 'beauty/health/supplements', 'beauty/health/medicine', 'beauty/health/sports-nutrition')
_H_FORM = re.compile(r'\b(capsules?|caps|kapseln|kapsułki|capsule|cápsulas|tablets?|tabletten|tablete|tabletta|compresse|pastiglie|pastillen|'
                     r'softgels?|gummies|gomas|powder|pulver|pra[hš]ak|sachets?|bustine|drops|tropfen|gocce|tincture|tinktur|syrup|sciroppo|'
                     r'spray|lozenges?|chewables?|drink|shot|shots)\b', re.I)
_H_DOSE = re.compile(r'\b\d[\d.,]*\s*(mg|mcg|µg|ug|iu|i\.u\.|ie|billion\s+cfu|cfu)\b', re.I)
_H_TYPE = re.compile(r'\b(vitamins?|vitamine|vitaminer|vitamina|witamina|vitamín|multivitamin\w*|supplements?|dietary|nahrungsergänzung\w*|'
                     r'kosttillskott|voedingssupplement|complément\s+alimentaire|integratore|dodatak\s+prehrani|suplement\s+diety|doplněk\s+stravy|'
                     r'medicine|medicines|medication|medicament\w*|farmaco|arzneimittel|geneesmiddel|médicament|otc|pharmacy|'
                     r'omega-?3|fish\s+oil|krill\s+oil|probiotic\w*|probiotika|collagen\s+(peptides|powder|capsules)|ashwagandha|melatonin|'
                     r'eye\s+drops?|ear\s+drops?|collirio|colirio|augentropfen|nasal\s+spray|spray\s+nasale|nasenspray|cough\s+syrup|hustensaft|'
                     r'protein|whey|creatine|kreatin|bcaa|pre-?workout)\b', re.I)
# Non-health product types (title): wins over a bare ingredient.
_H_NOT = [
    ('toys/toys-games/figures', r'\b(figuarts|action\s+figures?|figurine|funko|pop!?\s+vinyl|statue|nendoroid)\b'),
    ('toys/toys-games/board-games', r'\b(board\s+game|expansion|supplement\s+#?\d|enemy\s+traits|danger\s+pack|card\s+supplement|team\s+abilities|shadows\s+of\s+brimstone|fortune\s+and\s+glory|touch\s+of\s+evil|last\s+night\s+on\s+earth)\b'),
    ('gifts/flowers', r'\b(flower\s+arrangement|bouquet|cve[cć]ara|cvije[cć]\w*|cvjetn\w*|blumenstrau[sß]|flower\s+box)\b'),
    ('home/decor/lighting', r'\b(flush\s+mount|lantern|pendant|chandelier|wall\s+mount\s+light|light\s+fixture|ceiling\s+light|sconce|lamp|lampe|leuchte)\b'),
    ('tech/electrical/electrical', r'\b(wall\s+(switch|plug)|dimmer|socket|steckdose|schalter)\b'),
    ('tech/electrical/batteries', r'\b(batter(y|ies)|batterie[ns]?|baterij\w*|akku)\b'),
    ('fashion/clothing', r'\b(shorts?|t-?shirts?|hoodie|sports?\s+bra|bra|leggings|jacket|jacke|pants|trousers|dress|socks?|cap|beanie)\b'),
    ('sports/hunting', r'\b(revolver|pistol|rifle|shotgun|\d+\s+shot|cerakote|\.22\s*lr|22\s*lr|ammo|ammunition|holster)\b'),
    ('media/books', r'\b(livro|book|buch|vol\.\s*\d|volume\s+\d|teol[oó]gica|hardcover|paperback|suma)\b'),
    ('tech/cameras/camera-accessories', r'\b(ball\s+head|tripod|stativ|monopod|manfrotto|camera\s+(bag|strap))\b'),
    ('home/kitchen', r'\b(water\s+filter|filter\s+bi-?flux|bi-?flux|filter\s+cartridge|water\s+filter\s+jug|coffee\s+(capsules?|pods?)|espresso\s+capsules?|nespresso|dolce\s+gusto|koffiezetapparaat|kaffeemaschine|coffee\s+machine)\b'),
    ('food/drinks/coffee', r'\b\d+\s*pk\s+capsules|\bcapsules?\b.{0,30}\b(roast|espresso|rooibos|coffee|caff[eè])\b|\b(roast|espresso|rooibos|coffee)\b.{0,30}\bcapsules?\b'),
    ('food/groceries/sweets', r'\b(candy|gummi\s+(bears?|candy)|sour\s+\w+\s+gummies|lifesavers|albanese|bonbon|smartsweets|jelly)\b'),
    ('tech/computers/components', r'\b(3d\s*print\w*|printer|nozzle|hotend|thermal\s+grease|thermal\s+paste|keyboard|gaming\s+toetsenbord|conduit|saddle)\b'),
    ('other', r'\b(photo\s+paper|fotopapier|zink\s+paper|instant\s+film)\b'),
    ('other', r'\b(capsule\s+filler|remplisseur\s+de\s+capsules|vapori[sz]er|mighty|crafty|venty|impact\s+wrench|udarni\s+odvija\w*|torque)\b'),
    ('home/tools/power-tools', r'\bodvija\w*\b.{0,40}\bnm\b|\bpneumatsk\w*\b'),
    ('sports/cycling', r'\bchamois\b'),
    ('beauty/beauty/skincare', r'\b(cream|creme|krema|cleansing|cleanser|eye\s+mask|moisturi[sz]\w*|serum|face)\b(?!.*\b(capsules?|tablets?|softgels?)\b)'),
]
_H_NOT = [(k, re.compile(rx, re.I)) for k, rx in _H_NOT]
# Shops whose main business is health: their items may sit in Health on the shop signal alone.
_H_SHOP_WORDS = re.compile(r'(pharm|supplements?|nutrition|vitamins?|health|meds?\b|wellness|nootropic|peptides?|chems|apot)', re.I)


def _health_guard(key, how, title, shop_id, pcat=''):
    if key not in _HEALTH_KEYS:
        return key, how
    t = title or ''
    for dest, rx in _H_NOT:
        if rx.search(t):
            return dest, 'r'
    signal = bool(_H_TYPE.search(t)) or bool(_H_DOSE.search(t)) or (bool(_H_FORM.search(t)) and bool(re.search(
        r'\b(vitamin\w*|mineral\w*|magnesi\w*|zinc|zink|omegas?|probiotic\w*|collagen|herbal|extract|oil|complex|formula|health|wellness|'
        r'immune|sleep|energy|digest\w*|gut|liver|joint|b\d{1,2}|c|d3?|k2|iron|calcium|q10|coenzyme|melatonin|ashwagandha|turmeric|curcumin|ginseng|maca|spirulina)\b', t, re.I)))
    if signal:
        return key, how
    if _H_LIGHT.search(t):
        return 'home/decor/lighting', 'r'
    sd = SHOP_DEFAULT.get(shop_id)
    if sd and str(sd[0]).startswith('beauty/health'):
        return key, how
    if how in ('s', 'n') and key == 'beauty/health':
        return key, how
    # recall: supplement form or known supplement ingredient (not a light) -> keep; ingredient-only titles from non-health shops are kept
    # only when a supplement form/dose is present (handled above) -- otherwise leave Health only for health-category shops.
    if _H_INGR.search(t) and ((pcat or '') == 'Health' or _H_FORM.search(t)):
        return key, how
    return 'other', 'o'



# ---- 2026-12-04 deep pass (the maintainer): shop priors + word-sense / product-type guards for furniture false friends.
# Single-niche shops: their products never go to an unrelated department on a bare keyword.
_NICHE_TOYS = {'cmj63llpu0045p7080t1rjy1s'}          # Wayland Games (wargaming / board games)
_NICHE_MERCH = {'x8ce015f32c9d13c555dd33e0'}         # Jimbeels (print-on-demand shirts, mugs, stickers)
_MERCH_TYPE = re.compile(r'\b(t-?shirts?|shirts?|tee|hoodie|sweatshirt|pullover|mugs?|\w*tassen?|kaffeebecher|\w*becher|poster|stickers?|aufkleber|jutebeutel|tote\s+bag|spruch|sprüche|sprueche)\b', re.I)
_FURN_TOYS = re.compile(r'\b(ottoman\s+(janissar\w*|sipahi|cavalry|regiment|army|empire|dice|sunset)|janissar\w*|sipahi|regiment|wargam\w*|pike\s*&\s*shotte|star\s+trek|captain.s\s+chair\s+-|expansion|terrain|miniature|rock\s+mould|ready\s+rocks|mattress\s+co|mattress\s+rocket)\b', re.I)
_FURN_MERCH = re.compile(r'\b(couch[-\s]+potatoe?s?|gammelshirt|serienchiller|shirt|t-?shirt|hoodie|spruch|sprüche)\b', re.I)
_HEALTH_SERVICE = re.compile(r'\b(medication\s+review|consultation|consultatie|beratung|appointment\s+booking|service\s+card|gift\s+card|voucher|gutschein)\b', re.I)
# Legit supplement ingredient / product words (recall): keep in Health when the shop is a health shop or a supplement form is present.
_H_INGR = re.compile(r'\b(glutathione|inositol|tongkat|longjack|pygeum|kelp|boron|dhea|dim|astaxanthin|taurine|arginine|carnitine|glutamine|'
                     r'electrolytes?|chlorella|spirulina|moringa|turmeric|curcuma|kurkuma|ginseng|fenugreek|bockshornklee|coq10|co-?q-?10|coenzyme|ubiquinol|'
                     r'biotin|agmatine|beta\s+glucan|policosanol|nattokinase|tribulus|turkesterone|magnesi\w*|zink|zinc|calcium|elderberry|aronia|acai|black\s+seed|'
                     r'kapseln|kapsułki|capsule?s?|capsules|softgels?|tablets?|tabletten|gummies)\b', re.I)
_H_LIGHT = re.compile(r'\b\d+[-\s]lights?\b|\b(post\s+light|pier\s+post|single\s+tier|stem\s+hung|foyer|outdoor\s+(pier|hanging)|aged\s+zinc|weathered\s+zinc|linear\s+in)\b', re.I)


# deep pass: non-supplement senses of capsule/gummies/zinc/magnesium words that the recall step would otherwise restore
_H_NONSUPP = re.compile(r'(capsule\s+machine|nespresso|minipresso|coffee\s+capsules?|espresso|decaf|single\s+origin|house\s+blend|guatemala|columbia|'
                        r'pince\s+[àa]\s+sertir|sertir|crimp|empty\s+(vegan\s+)?capsules|capsule\s+filler|seedor|bolt\s+carrier|bcg\b|klimstrip|'
                        r'zinc\s+coated|galvaniz|chromate|surface\s+dial|bluetooth|laundry|\bdetergent\b|chalk|essence\s+water|hair\s+(care|revival)|'
                        r'recovery\s+gel|magnesium\s+hydroxide|zinc\s+oxide\s*\(|growing\s+animals|\b\d+([.,]\d+)?\s*(lb|lbs|oz)\b.*\b(haribo|skittles|sour\s+patch|jolly\s+rancher|warheads|solely|cholula|gummy)\b|'
                        r'candy\s+direct|kimchi|17ml|18ml|\bml\b.*paint)', re.I)
_CANDY_SHOPS = {'x255e6a1f50fcdada78e7d24c'}   # Candy Direct (confectionery)

def _deep_guard(key, how, title, shop_id, pcat):
    if not key:
        return key, how
    t = title or ''
    # furniture false friends
    if key == 'home' or key.startswith('home/furniture'):
        if _H_LIGHT.search(t) is None and (_MERCH_TYPE.search(t) or _FURN_MERCH.search(t)) and not re.search(r'\b(cover|bezug|cushion|kissen)\b', t, re.I):
            if re.search(r'(mugs?|\w*tassen?\b|becher)', t, re.I) and not re.search(r'\b(shirts?|t-?shirt|hoodie|tee)\b', t, re.I):
                return 'home/kitchen/tableware', 'r'
            if re.search(r'\b(stickers?|aufkleber|poster)\b', t, re.I) and not re.search(r'\b(shirts?|t-?shirt|hoodie|tee)\b', t, re.I):
                return 'gifts', 'r'
            return 'fashion/clothing/tops', 'r'
        if shop_id in _NICHE_MERCH:
            return 'fashion', 'r'
        if shop_id in _NICHE_TOYS:
            return 'toys/toys-games/board-games', 'r'
        if _FURN_TOYS.search(t) and re.search(r'\b(ottoman|chair|desk|shelf|shelves|mattress|bed|gazebo|cabinet)\b', t, re.I):
            return 'toys/toys-games/board-games', 'r'
    # health: services
    if key in _HEALTH_KEYS and (_HEALTH_SERVICE.search(t) or _H_NONSUPP.search(t)
                                or (shop_id in _CANDY_SHOPS and not re.search(r'\bprotein\b', t, re.I))):
        return 'other', 'o'
    return key, how

# deep pass: refine the two Home catch-alls (node fallback 'home', Vstyle shop default 'home/furniture') by product-type words (incl. Croatian).
_HOME_REFINE = [
    ('home/decor/lighting', re.compile(r'\b(visilic\w*|stropn\w*\s+svjetiljk\w*|zidna\s+svjetiljk\w*|stolna\s+svjetiljk\w*|podn\w*\s+svjetiljk\w*|compact\s+fluorescent|light\s+bulb|fluorescent\s+\d+w)\b', re.I)),
    ('home/decor/decor', re.compile(r'\b(ogledal\w*|vaz[ae]|ukrasn\w*\s+skulptur\w*|skulptur\w*|zidna\s+slika|zidni\s+sat|zidni\s+ukrasni\s+panel|svijećnjak\w*|wallpaper)\b', re.I)),
    ('home/furniture/sofas', re.compile(r'\b((kutna|modularna|desna|lijeva)\s+(kutna\s+)?garnitura|garnitura\s+za\s+sjedenje|tabure\w*|ležaj\s+na\s+razvlačenje)\b', re.I)),
    ('home/furniture/tables', re.compile(r'\b(blagovaonski\s+stol|stol\s+za\s+blagovanje|konzolni\s+stol|uredski\s+stol|pomoćni\s+stol\w*|vrtni\s+stol|mesa\s+(de\s+)?(jantar|centro|bistrô|bistro)|mesa\s+bistrô)\b', re.I)),
    ('home/furniture/chairs', re.compile(r'\b(cadeiras?\s+(de\s+)?(madeira|jantar)|conjunto\s+de\s+\d+\s+cadeiras)\b', re.I)),
    ('home/furniture/storage-furniture', re.compile(r'\b(vitrin\w*|zidn\w*\s+vitrin\w*|komoda|ladica|ladice|painel\s+para\s+tv|rack\s+com\s+painel|drawer\s+unit)\b', re.I)),
    ('home/furniture/sofas', re.compile(r'\b(u\s+garnitura|modularna\s+\w+dijelna\s+garnitura|kutni\s+modul|garnitura)\b', re.I)),
    ('home/furniture/tables', re.compile(r'\b(stol|stolić|stolića|stolići|bistro\s+stol|mesa\s+(de\s+)?(jantar|centro|bistrô|bistro|redonda|retangular|org[aâ]nica|com\s+vidro|quadrada|lateral|aven[ao])|mesa\s+[A-Z][a-z]+\s+\d+\s+cadeiras)\b(?!\s+lamp)', re.I)),
    ('home/furniture/beds', re.compile(r'\b(okvir\s+kreveta|krevet|mesa\s+de\s+cabeceira|cama\s+estofada)\b', re.I)),
    ('home/furniture/storage-furniture', re.compile(r'\b(kabinet|stalak\s+za\s+boce)\b', re.I)),
    ('home/decor/decor', re.compile(r'\b(ukras\w*|zidna\s+dekoracija|dekorativno\s+svjetlo)\b', re.I)),
    ('home/garden/plants', re.compile(r'\b(tegla\s+za\s+cvijeće|stalak\s+za\s+biljke)\b', re.I)),
    ('home', re.compile(r'\b(slavina|slavine|umivaonik\w*|tuš\w*|tuš|kupaonsk\w*|toaletnog|wc|coffee\s+filters?)\b', re.I)),
]


def _home_refine(key, t):
    if key not in ('home', 'home/furniture'):
        return key
    for dest, rx in _HOME_REFINE:
        if rx.search(t):
            return dest
    return key

# deep pass 2 (2026-12-04): Health misfiles -> pet products to pets, THC edibles out of supplements, baby milk to baby,
# Ajax alarm hub to smart-home security, kettles to kitchen appliances.
_HM_PET = re.compile(r"\b(cani|gatti|cane|gatto|dogs?|cats?|pets?|drontal|droncit|frontpro|biomavet|fortiflora|dasuquin|epato)\b(?!\s+delluxe)", re.I)
_HM_PET_NOT = re.compile(r"cat.s\s+claw|porcellana|soap|dog\s+rose|cane\s+cholla|cat\s+delluxe|dog\s+tag", re.I)
_HM_THC = re.compile(r"\bthc\b", re.I)
_HM_BABY_MILK = re.compile(r"\b(bbmilk|infant\s+formula|baby\s+formula)\b", re.I)
_HM_AJAX_HUB = re.compile(r"\bajax\s+(hub|rex|keypad|motionprotect|doorprotect|streetsiren)\b", re.I)
_HM_KETTLE = re.compile(r"\b(czajnik|kettles?|wasserkocher)\b", re.I)


def _health_misfile_guard(key, how, title):
    if not key or not key.startswith('beauty'):
        return key, how
    t = title or ''
    if _HM_PET.search(t) and not _HM_PET_NOT.search(t) and key.startswith('beauty/health'):
        return 'pets', 'r'
    if _HM_THC.search(t) and key.startswith('beauty/health'):
        return 'other', 'o'
    if _HM_BABY_MILK.search(t):
        return 'toys/baby/baby-care', 'r'
    if _HM_AJAX_HUB.search(t):
        return 'tech/smart-home/security', 'r'
    if _HM_KETTLE.search(t):
        return 'home/kitchen/kitchen-appliances', 'r'
    return key, how

def classify2(title, node, src, pcat, shop_id):
    key, how = _classify2_raw(title, node, src, pcat, shop_id)
    if key is None:
        return key, how
    key, how = _health_guard(key, how, title, shop_id, pcat)
    key, how = _deep_guard(key, how, title, shop_id, pcat)
    key, how = _health_misfile_guard(key, how, title)
    if key in ('home', 'home/furniture'):
        k2 = _home_refine(key, title or '')
        if k2 != key:
            key, how = k2, 'r'
    # 2026-12-04 the maintainer: tea / auto parts / hobby shops misfiled into fashion (moves OUT of fashion only)
    key, how = _fashion_guard.fashion_guard(key, how, title, shop_id)
    # 2026-12-04 the maintainer: silver Krugerrand under Gold; metal words win over coin names (tools/browse_metal_guard.py)
    key, how = _metal_guard.metal_guard(key, how, title)
    # 2026-12-05 the maintainer: slushy machines under Tools, e-liquids under Beauty (tools/browse_kitchen_guard.py)
    return _kitchen_guard.kitchen_guard(key, how, title)
