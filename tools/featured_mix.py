#!/usr/bin/env python3
"""Homepage 'A mix from the shops' scoring.

Deterministic, zero AI tokens. Run at index-build / refresh time by
write_product_search.py (or standalone: --from-shards). Favors broadly
appealing physical products, drops screws, courses, gift cards, etc.

The pool is bundled as app/data/featured-pool.json. The app then rotates a
16-item mix once per UTC day (max 1–2 per shop and per appeal category).
"""
from __future__ import annotations

import _paths  # noqa: E402
import json, re, sys, unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

B = Path(_paths.ROOT_S)
FEAT = B / 'app' / 'data' / 'featured-pool.json'
FX_FILE = Path((_paths.RESULTS_S + '/home-mix/fx-usd-per-unit.json'))

# USD per 1 unit of currency, from open.er-api.com on 2026-12-02 (plus BTC from mempool).
# Wide $15–$1500 band: stale rates of a few percent are fine. Never invents a product price.
USD_PER = {
    'USD': 1.0,
    'EUR': 1.08772384,
    'GBP': 1.30307761,
    'ZAR': 0.05746446,
    'CAD': 0.7011482,
    'AUD': 0.66280692,
    'NZD': 0.54225348,
    'CHF': 1.18275589,
    'SEK': 0.09711034,
    'NOK': 0.10189494,
    'DKK': 0.14592218,
    'CZK': 0.04466254,
    'PLN': 0.24482064,
    'HUF': 0.00294992,
    'BRL': 0.17964978,
    'CLP': 0.00096559,
    'COP': 0.00028477,
    'MXN': 0.05090217,
    'JPY': 0.00623595,
    'CNY': 0.14975983,
    'INR': 0.01079993,
    'PHP': 0.01565801,
    'IDR': 0.00005447,
    'MYR': 0.24197455,
    'SGD': 0.77405372,
    'HKD': 0.12757227,
    'TWD': 0.03039166,
    'THB': 0.02950144,
    'ILS': 0.30761081,
    'MAD': 0.09927679,
    'AED': 0.27229408,
    'KES': 0.0076825,
    'GEL': 0.38609055,
    'RON': 0.20398938,
    'MGA': 0.00021726,
    'MZN': 0.01569493,
    'VND': 0.0000385,
    'BTC': 59469.0,
    'SAT': 0.00059469,
    'SATS': 0.00059469,
}

MIN_USD = 15.0
MAX_USD = 1500.0
# Per-bucket floors so a $44 "ThinkPad" or a $20 "phone" accessory cannot sneak in.
BUCKET_MIN_USD = {
    'laptops': 150.0,
    'phones': 80.0,
    'headphones': 20.0,
    'watches': 40.0,
    'sneakers': 40.0,
    'bitcoin-gear': 25.0,
    'gaming': 20.0,
    'travel': 20.0,
    'smart-home': 20.0,
    'gadgets': 20.0,
    'fashion': 20.0,
    'coffee': 15.0,
    'wine-spirits': 15.0,
    'chocolate': 15.0,
    'beauty': 15.0,
}
# Desktops and GPUs use the laptop floor so a €60 "RTX 5060 Ti" PC cannot feature.
DESKTOP_GPU_MIN_USD = 150.0
DESKTOP_GPU_RX = re.compile(
    r'\b(gaming\s+pcs?|desktops?|workstations?|gaming\s+towers?|'
    r'graphics\s+cards?|graphic\s+cards?|geforce|gforc|radeon|'
    r'rtx\s*\d|gtx\s*\d|rx\s*\d{3,4}|\bgpus?\b)\b',
    re.I,
)

POOL_PER_SHOP = 6
POOL_MAX = 1200
POOL_PER_BUCKET_MIN = 40
POOL_PER_BUCKET_MAX = 100

# prodcat node -> appeal bucket. Unlisted nodes are not homepage-mix material.
NODE_BUCKET = {
    'electronics/phones': 'phones',
    'electronics/computers': 'laptops',
    'electronics/audio': 'headphones',
    'electronics/smarthome': 'smart-home',
    'electronics': 'gadgets',
    'electronics/wearables': 'gadgets',
    'electronics/cameras': 'gadgets',
    'electronics/tablets': 'gadgets',
    'food/coffee': 'coffee',
    'food/alcohol/wine': 'wine-spirits',
    'food/alcohol/spirits': 'wine-spirits',
    'food/alcohol': 'wine-spirits',
    'food/sweets': 'chocolate',
    'fashion': 'fashion',
    'fashion/clothing': 'fashion',
    'fashion/accessories': 'fashion',
    'fashion/shoes': 'sneakers',
    'fashion/jewelry': 'fashion',
    'fashion/watches': 'watches',
    'electronics/bitcoin': 'bitcoin-gear',
    'travel': 'travel',
    'electronics/gaming': 'gaming',
    'beauty': 'beauty',
    'beauty/skincare': 'beauty',
    'beauty/makeup': 'beauty',
    'beauty/fragrance': 'beauty',
    'beauty/hair': 'beauty',
    'beauty/bath': 'beauty',
}

# Higher = more generally interesting on a homepage.
BUCKET_WEIGHT = {
    'phones': 100,
    'laptops': 98,
    'headphones': 96,
    'bitcoin-gear': 94,
    'watches': 90,
    'sneakers': 88,
    'gaming': 86,
    'coffee': 84,
    'smart-home': 82,
    'gadgets': 80,
    'wine-spirits': 78,
    'beauty': 76,
    'fashion': 74,
    'chocolate': 72,
    'travel': 70,
}

PLACEHOLDER_IMG = re.compile(
    r'placeholder|no[-_]?img|no[-_]?image|woocommerce-placeholder|\blogo\b|'
    r'1x1\.|spacer|blank\.(gif|png|svg)|default[-_]?(image|product)|favicon|'
    r'spinner|loading|pixel\.gif|/icons?/|sprite|badge|\.svg(\?|$)',
    re.I,
)

# Gift cards / vouchers / top-ups / prepaid — excluded entirely (the maintainer 2026-12-02).
GIFT_RX = re.compile(
    r'\b(gift\s*cards?|giftcards?|e-?gifts?|e-?gift\s*cards?|'
    r'vouchers?|gutscheine?|cadeaukaarten?|cartes?\s+cadeaux?|tarjetas?\s+regalo|'
    r'presentkort|gavekort|buoni?\s+regalo|vale(?:s)?\s+presente|'
    r'top-?ups?|top\s*ups?|phone\s*top|mobile\s+top|'
    r'prepaid\s+(?:cards?|visa|mastercard|debit)?|prepaid\s+electronic|'
    r'mobile\s+recharge|airtime|refill\s+cards?|store\s+credit|'
    r'itunes\s+(?:card|credit|gift)|steam\s+wallet|'
    r'google\s+play\s+(?:card|gift)|psn\s+(?:card|gift)|xbox\s+(?:gift|live\s+card))\b',
    re.I,
)

COURSE_RX = re.compile(
    r'\b(online\s+)?(courses?|kurse?|kurz|kurzy|cursos?)\b|'
    r'\be-?books?\b|\bwebinars?\b|\bmemberships?\b|\bmasterclass(?:es)?\b|'
    r'\bcoaching\b|\btutorials?\b|\bdigital\s+bundles?\b|'
    r'\bdigital\s+downloads?\b|\bpdf\s+downloads?\b|\bworkbook\s+pdf\b|'
    r'\bcourse\s+book\b|\bonline\s+class(?:es)?\b|\btraining\s+program\b|'
    r'\bsubscription\b|\blicen[cs]e\s+keys?\b',
    re.I,
)

SERVICE_RX = re.compile(
    r'\b(consulting|consultation|book(?:ing)?\s+a\s+call|personal\s+training\s+session|'
    r'installation\s+service|repair\s+service|hourly\s+rate|per\s+hour)\b',
    re.I,
)

FASTENER_RX = re.compile(
    r'\b(screws?|bolts?|nuts?|washers?|fasteners?|dowels?|rivets?|'
    r'schroeven|schroef|bouten?|skruvar|skruv(?:ar)?|schrauben?|'
    r'bolzen|tornillos?|parafusos?|vis\s+a\s+bois|hex\s+cap|'
    r'wood\s*screws?|machine\s+screws?|socket\s+head|din\s?\d{3,4})\b|'
    r'\bM\d{1,2}\s*[x×]\s*\d{1,3}\b|'
    r'\b\d{1,2}(?:[.,]\d)?\s*[x×]\s*\d{1,3}\s*(?:mm)?\s*(?:screws?|bolts?|schroef|schroeven|skruvar|schrauben)\b',
    re.I,
)

PARTS_RX = re.compile(
    r'\b(replacement\s+parts?|spare\s+parts?|repair\s+parts?|oem\s+parts?|'
    r'compatib(?:le|el)\s+with\s+\w+\s+model|service\s+kit)\b',
    re.I,
)

SUPPLIES_RX = re.compile(
    r'\b(bubble\s+wrap|packing\s+peanuts|printer\s+paper|copy\s+paper|'
    r'cable\s+ties?|zip\s+ties?|cotton\s+swabs?|cable\s+management|'
    r'shipping\s+boxes|poly\s+mailers?|packing\s+tape)\b',
    re.I,
)

TRADING_BULK_RX = re.compile(
    r'\b(trading\s+cards?|pokemon|pokémon|mtg|magic\s+the\s+gathering|yu-?gi-?oh|'
    r'sport(?:s)?\s+cards?|panini|topps|upper\s+deck|booster\s+(?:box|case|pack)|'
    r'prize\s+packs?)\b',
    re.I,
)
TRADING_BULK_HINT = re.compile(
    r'\b(bulk|lot\s+of|sealed\s+case|hobby\s+box|lot\s+\d{2,}|\d{2,}\s*(?:x|cards?|packs?))\b',
    re.I,
)

# Device accessories are not "phones" / "laptops".
ACCESSORY_RX = re.compile(
    r'\b(cases?|covers?|protectors?|chargers?|laturi|chargeurs?|cables?|holders?|mounts?|racks?|capas?|fundas?|'
    r'skins?|straps?|bands?|sleeves?|stands?|pouches?|screen\s+protectors?|'
    r'tempered\s+glass|docks?|grips?)\b',
    re.I,
)

WATCH_STRAP_RX = re.compile(r'\b(watch\s+(?:strap|band|bracelet)|(?:strap|band|bracelet)\b.*\b(?:apple\s+)?watch|nato\s+strap|paratrooper\s+watch\s+strap|watch\s+winders?|pulseiras?|correias?)\b', re.I)

SKU_ONLY_RX = re.compile(r'^(#|sku[:\s-]*)?[a-z0-9._-]{0,6}\d+[a-z0-9._-]*$', re.I)
HARDWARE_SPEC_RX = re.compile(r'\bM\d{1,2}\s*[x×]\s*\d{1,3}(?:\s*mm)?\b')
WORD_RX = re.compile(r"[a-zA-Z\u00C0-\u024F]{3,}")

# Title keywords that can assign a bucket even when prodcat is generic or missing.
TITLE_BUCKETS = [
    ('phones', re.compile(r'\b(iphone(?:\s*(se|mini|plus|pro|air|\d[\d\s]*) )?|smartphones?|android\s+phones?|mobile\s+phones?|google\s+pixel\s*\d|samsung\s+galaxy\s*(?:s|z\s*fold|z\s*flip|a|m|f|note)\s*\d+|oneplus\s*\d|xiaomi\s+(?:redmi|poco|13|14|15)|nothing\s+phone|sony\s+xperia|motorola\s+(?:razr|edge|moto)|asus\s+zenfone)\b', re.I)),
    ('laptops', re.compile(r'\b(macbook|laptops?|notebook\s+computer|ultrabook|chromebook|thinkpad|thinkbook|ideapad|yoga\s+(?:slim|pro|7|9)|dell\s+xps|\bxps\s*(?:13|14|15|16|17)\b|elitebook|dell\s+latitude|\blatitude\s+\d{3,4}\b|surface\s+(?:laptop|pro|book)|zenbook|vivobook|macbook\s+(?:air|pro))\b', re.I)),
    ('headphones', re.compile(r'\b(headphones?|earbuds?|earphones?|airpods?|headsets?|iems?|in-ear|over-ear|wireless\s+buds)\b', re.I)),
    ('smart-home', re.compile(r'\b(smart\s+(?:home|plug|bulb|thermostat|lock|speaker|display)|philips\s+hue|matter\s+compatible|zigbee\s+bulb)\b', re.I)),
    ('coffee', re.compile(r'\b(coffee\s+beans|coffee\s+grinder|coffee\s+maker|coffee\s+brew|espresso|cappuccino|aeropress|chemex|pour[- ]over|espresso\s+beans|coffee\s+roaster|kaffee|koffie|caf[eé]\s+(beans|grinder|machine)|specialty\s+coffee|filter\s+coffee|(?:bag|bags|bag of)\s+coffee|\bcoffee\b)\b', re.I)),
    ('wine-spirits', re.compile(r'\b(wine|wines|champagne|prosecco|whisky|whiskey|bourbon|scotch|gin|rum|vodka|tequila|mezcal|cognac|spirits|brandy)\b', re.I)),
    ('chocolate', re.compile(r'\b(chocolate|chocolat|cacao|cocoa\s+bean|praline|truffles?|ganache)\b', re.I)),
    ('sneakers', re.compile(r'\b(sneakers?|trainers?|running\s+shoes?|basketball\s+shoes?|high[- ]tops?|yeezy|air\s+max|air\s+jordan|converse\s+chuck)\b', re.I)),
    ('watches', re.compile(r'\b(watch(?:es)?|timepiece|wristwatch|chronograph|automatic\s+movement)\b', re.I)),
    ('bitcoin-gear', re.compile(r'\b(trezor|ledger\s+nano|coldcard|bitbox|seedsigner|keystone\s+wallet|hardware\s+wallet|cryptosteel|seed\s+plate|jade\s+wallet|passport\s+wallet|foundation\s+passport|blockstream\s+jade)\b', re.I)),
    ('travel', re.compile(r'\b(suitcases?|luggages?|carry[- ]ons?|cabin[- ]?bags?|cabin[- ]trolleys?|packing\s+cubes?|weekenders?|duffels?|duffles?|toiletry\s+bags?|dopp\s+kits?|wash\s+bags?|neck\s+pillows?|reisekoffer|reiseflaschen?|reise[- ]?(?:trolley|tasche|koffer)|valises?|valigia|maletas?|spinners?|rollaboards?|luggage\s+trolleys?|trolley\s+(?:camera\s+)?backpacks?|camera\s+backpacks?|worldwide\s+adapters?|universal\s+travel\s+adapter|luggage\s+scales?|travel\s+(?:backpacks?|adapters?|pillows?|bottles?|bags?|duffels?|duffles?|organizers?|pouches?|mugs?))\b', re.I)),
    ('gaming', re.compile(r'\b(playstation|xbox\s+series|nintendo\s+switch|steam\s+deck|gaming\s+(?:pc|laptop|headset|chair|monitor|mouse|keyboard)|graphics\s+card|rtx\s+\d)\b', re.I)),
    ('beauty', re.compile(r'\b(serum|moisturizer|moisturiser|lipstick|mascara|foundation|perfume|fragrance|shampoo|conditioner|skincare|sunscreen)\b', re.I)),
    ('fashion', re.compile(r'\b(hoodie|t-?shirt|sweatshirt|sweater|jacket|jeans|dress|sneakers?|parka|wool\s+sweater|cashmere|crop\s+top|trousers|pants|skirt|blouse|coat|cardigan|hoodie|tee|lounge\s+pants|aloha\s+shirt)\b', re.I)),
    ('gadgets', re.compile(r'\b(power\s+bank|bluetooth\s+speaker|wireless\s+charger|tablet|ipad|action\s+camera|dash\s+cam|e-?reader)\b', re.I)),
]

BEER_RX = re.compile(r'\b(beer|beers|ipa|lager|pilsner|stout|ale|cidre|cider)\b', re.I)
SWEETS_NOT_CHOCOLATE = re.compile(r'\b(gummy|gummies|lollipop|candy|candies|sour\s+belt|marshmallow|jelly\s+bean)\b', re.I)
DIGITAL_SERVICE_RX = re.compile(
    r'\b(\d+\s+months?|\d+\s+days?\s+(?:otp|license|key)|gemini\s+pro|google\s+ai\s+pro|'
    r'chatgpt\s+plus|netflix|spotify\s+premium|vpn\s+(?:plan|subscription)|'
    r'digital\s+(?:code|key|license|delivery\s+only))\b',
    re.I,
)
SHOP_GIFT_CAT = re.compile(r'gift\s*cards?|vouchers?|prepaid', re.I)

# Homepage-mix only (the listing and its products stay visible everywhere else).
# Prop / novelty money, weapons, drugs and peptides are off-putting on the front page.
PROP_MONEY_RX = re.compile(
    r'\b(prop\s+money|novelty\s+money|movie\s+money|play\s+money|'
    r'fake\s+(?:money|bills|banknotes|currency)|'
    r'replica\s+(?:money|bills|banknotes|currency)|'
    r'blank\s+filler|realaged|'
    r'full\s+print\s+(?:new\s+series\s+)?(?:stacks?|bundles?)|'
    r'(?:stacks?|bundles?)\s*&\s*duffel)\b',
    re.I,
)
WEAPONS_RX = re.compile(
    r'\b(firearms?|ammunition|\bammo\b|handguns?|\bpistols?\b|revolvers?|'
    r'shotguns?|\brifles?\b|ar-?15|\bak-?47\b|\bglock\b|'
    r'(?:assault|hunting|sniper|bolt[- ]action)\s+rifles?|'
    r'gun\s+safes?|gun\s+parts?|lower\s+receivers?|'
    r'pepper\s+spray|stun\s+guns?|brass\s+knuckles?)\b',
    re.I,
)
# Bare "LSD" is a sneaker name; require a drug-like context for that token.
DRUGS_RX = re.compile(
    r'\b(kratom|cannabis|marijuana|\bthc\b|psilocybin|'
    r'research\s+chems?(?:icals)?|\bsarms?\b|anabolic\s+steroids?|'
    r'\bstereoids?\b|cocaine|heroin|fentanyl|\bmdma\b)\b',
    re.I,
)
PEPTIDES_RX = re.compile(
    r'\b(peptides?|retatrutide|semaglutide|tirzepatide|melanotan|'
    r'bpc-?157|tb-?500|ghk-?cu|mots-?c|ipamorelin|cjc-?1295|'
    r'semax|selank|bacteriostatic\s+water)\b',
    re.I,
)
# Hardware wallets and their cases / accessories (the maintainer 2026-12-04: not featured on the
# homepage mix, e.g. "HardCase ColdCard Q"). Mix only; listings stay visible elsewhere.
# Brand names are matched only in wallet-like forms so "Jade Audio" headphones,
# Keystone/Pittsburgh shirts, WD My Passport drives and makeup "Foundation" stay.
HARDWARE_WALLET_RX = re.compile(
    r'cold\s*cards?|seed\s*signers?|bitbox|crypto\s*steel|seed\s*keepers?|'
    r'coinkite|tap\s*signers?|onekey|satscard|opendime|coldpower|krux\b|'
    r'ellipal|safepal|ngrave|tangem|keepkey|billfodl|'
    r'hardware[-\s]?wallets?|ハードウェアウォレット|strojna\s+denarnica|ví\s+cứng|'
    r'seed\s+(?:plates?|storage|backups?)|steel\s+(?:seed\s+)?backup|'
    r'cryptotag|specter\s+(?:diy|shield)|'
    # Trezor = wallet brand; also Croatian/Serbian "trezor" = safe, fine to keep off the mix.
    r'\btrezor\b|'
    r'\bledger\s+(?:nano|flex|stax|recover|live)\b|\bledger\s+hw\b|'
    r'blockstream\s+jade|\bjade\s+(?:plus|core|hardware|wallet)\b|ví\s+cứng\s+blockstream|'
    r'\bkeystone\s+(?:3|pro|essential|wallet)|'
    r'foundation\s+(?:passport|prime)|\bpassport\s+(?:prime|batch|core)\b',
    re.I,
)

# Whole-shop mix exclusion only when the catalogue itself is that kind of product
# (a G-Shock from a gun shop, or a vitamin from a nootropics shop, can still feature).
PROP_MONEY_SHOP_RX = re.compile(r'\bprop\s+money\b', re.I)
CANNABIS_SHOP_RX = re.compile(r'\bcannabis\s+(?:shop|seeds)\b', re.I)
PEPTIDE_SHOP_NAME_RX = re.compile(r'\bpeptides?\b', re.I)
PEPTIDE_SHOP_SELLS_RX = re.compile(r'^(?:research\s+)?peptides?\b', re.I)


def shop_mix_reason(shop_name: str, shop_sells: str, shop_cat: str = '') -> str | None:
    name = _norm(shop_name)
    sells = _norm(shop_sells)
    cat = _norm(shop_cat)
    if PROP_MONEY_SHOP_RX.search(name) or PROP_MONEY_SHOP_RX.search(sells) or PROP_MONEY_SHOP_RX.search(cat):
        return 'prop-money'
    if CANNABIS_SHOP_RX.search(name) or CANNABIS_SHOP_RX.search(sells):
        return 'drugs'
    if PEPTIDE_SHOP_NAME_RX.search(name):
        return 'peptides'
    if PEPTIDE_SHOP_SELLS_RX.search(sells) and not re.search(r'\b(vitamins?|supplements?|coffee|food)\b', sells, re.I):
        return 'peptides'
    return None


ADULT_NODE = 'adult'
SERVICE_NODE = 'services'
COMPONENT_NODE = 'electronics/components'


def _norm(s: str) -> str:
    s = unicodedata.normalize('NFKC', s or '')
    return s.strip()


def parse_amount(raw) -> float | None:
    if raw is None:
        return None
    t = str(raw).strip()
    if not t:
        return None
    t = t.replace('\u00a0', ' ').replace(' ', '')
    if re.search(r'\d+,\d{3}(?:\.\d+)?$', t):
        t = t.replace(',', '')
    elif re.search(r'\d+\.\d{3},\d+$', t):
        t = t.replace('.', '').replace(',', '.')
    elif t.count(',') == 1 and t.count('.') == 0:
        t = t.replace(',', '.')
    t = re.sub(r'[^0-9.+-]', '', t)
    if not t or t in '+-.':
        return None
    try:
        return float(Decimal(t))
    except (InvalidOperation, ValueError):
        return None


def load_usd_per() -> dict:
    rates = dict(USD_PER)
    try:
        if FX_FILE.is_file():
            extra = json.loads(FX_FILE.read_text()).get('usdPer') or {}
            for k, v in extra.items():
                if isinstance(v, (int, float)) and v > 0:
                    rates[str(k).upper()] = float(v)
    except Exception:
        pass
    return rates


_USD_PER = None


def to_usd(amount: float | None, currency: str) -> float | None:
    global _USD_PER
    if amount is None or amount <= 0:
        return None
    if _USD_PER is None:
        _USD_PER = load_usd_per()
    cur = (currency or '').strip().upper()
    if not cur:
        return None
    fx = _USD_PER.get(cur)
    if not fx:
        return None
    return amount * fx


def clean_title(title: str) -> bool:
    t = _norm(title)
    if len(t) < 6 or len(t) > 160:
        return False
    if SKU_ONLY_RX.match(t):
        return False
    if HARDWARE_SPEC_RX.search(t) and not WORD_RX.search(re.sub(HARDWARE_SPEC_RX, ' ', t)):
        return False
    if HARDWARE_SPEC_RX.search(t) and FASTENER_RX.search(t):
        return False
    words = WORD_RX.findall(t)
    if len(words) < 1:
        return False
    # "M10x130" only, or "8x50 schroeven"
    if len(words) == 1 and re.search(r'\d', t) and FASTENER_RX.search(t):
        return False
    return True


IMG_FILL_CACHE = B / 'data' / 'image-fill-cache.json'
_BAD_IMGS = None


def known_bad_images() -> set:
    """URLs image_fill already marked as HTTP-failed or as a repeated placeholder."""
    global _BAD_IMGS
    if _BAD_IMGS is not None:
        return _BAD_IMGS
    bad: set[str] = set()
    try:
        cache = json.loads(IMG_FILL_CACHE.read_text())
    except Exception:
        _BAD_IMGS = bad
        return bad
    imgcheck = cache.get('_imgcheck') or {}
    for urls in imgcheck.values():
        if not isinstance(urls, dict):
            continue
        for u, h in urls.items():
            # values are a sha1 prefix on HTTP 200, or 'http404' / 'http403' / ...
            if isinstance(h, str) and h.startswith('http'):
                bad.add(u)
    ph = cache.get('_ph') or {}
    for urls in ph.values():
        if isinstance(urls, list):
            bad.update(u for u in urls if u)
        elif isinstance(urls, dict):
            bad.update(u for u in urls if u)
    _BAD_IMGS = bad
    return bad


def good_image(img: str) -> bool:
    u = (img or '').strip()
    if not u:
        return False
    if PLACEHOLDER_IMG.search(u):
        return False
    if u in known_bad_images():
        return False
    return True


def known_stock_ok(stock: str) -> bool:
    """Never guess: allow known in / preorder, or no signal. Never sold-out."""
    st = (stock or '').strip().lower()
    if st in ('out', 'outofstock', 'soldout', 'sold-out', 'unavailable'):
        return False
    return True  # 'in', 'preorder', '' (unknown)


def is_excluded(title: str, node: str, shop_category: str, flags: int = 0,
                shop_name: str = '', shop_sells: str = '') -> str | None:
    t = _norm(title)
    node = (node or '').strip()
    shop_cat = (shop_category or '').strip()
    shop_why = shop_mix_reason(shop_name, shop_sells, shop_cat)
    if shop_why:
        return shop_why
    if PROP_MONEY_RX.search(t):
        return 'prop-money'
    if WEAPONS_RX.search(t):
        return 'weapons'
    if DRUGS_RX.search(t):
        return 'drugs'
    if PEPTIDES_RX.search(t):
        return 'peptides'
    if HARDWARE_WALLET_RX.search(t):
        return 'hardware-wallet'
    if node == ADULT_NODE:
        return 'adult'
    if node == SERVICE_NODE:
        return 'services'
    if node == COMPONENT_NODE:
        return 'parts'
    if node in ('tools',) and FASTENER_RX.search(t):
        return 'fastener'
    if SHOP_GIFT_CAT.search(shop_cat):
        return 'gift-card'
    if GIFT_RX.search(t):
        return 'gift-card'
    if COURSE_RX.search(t):
        return 'course'
    if SERVICE_RX.search(t):
        return 'services'
    if DIGITAL_SERVICE_RX.search(t):
        return 'digital-service'
    if FASTENER_RX.search(t) and not re.search(r'\b(no\s+screw-?ups?|screws?\s+loose|bolt\s+(?:waffle|beanie|hat|shirt))\b', t, re.I):
        return 'fastener'
    if PARTS_RX.search(t):
        return 'parts'
    if SUPPLIES_RX.search(t):
        return 'supplies'
    if TRADING_BULK_RX.search(t) and (TRADING_BULK_HINT.search(t) or re.search(r'\b(series|hobby|lot|bulk|box|case|pack)\b', t, re.I)):
        return 'trading-bulk'
    if TRADING_BULK_RX.search(t) and re.search(r'\bprize\s+pack', t, re.I):
        return 'trading-bulk'
    if not clean_title(t):
        return 'title'
    return None


_CLOTHING_RX = re.compile(r'\b(hoodie|t-?shirts?|sweatshirts?|sweaters?|jackets?|jeans|dresses?|parkas?|tees?|majica|hemden?)\b', re.I)

# If we fall back to the taxonomy node, drop titles that clearly belong elsewhere.
NODE_CONTRADICT = {
    'phones': re.compile(r'\b(pockets?|bags?|cases?|covers?|drives?|chargers?|cables?|figures?|warfare|fallout|toys?|games?|tank\s+bag|trucker|board\s+game|affiliation\s+pack|starter\s+set|crisis\s+protocol|filament|prusament|buds|ceiling\s+light|knife|longsleeve|t-?shirt|clutch|bubble\s+gum|night\s+light|projector|transformers|squadron|gimbals?|stabilizers?|tripods?|selfie|prompters?|printers?|instax|microphones?|for\s+smartphones?|capas?|fundas?|receivers?|car\s+stereos?|\bipod\b)\b', re.I),
    'laptops': re.compile(r'\b(chargers?|laturi|cables?|hoses?|vacuum|sesalna|power\s+supply|\bhdds?\b|hard\s+drives?|\bssds?\b|processors?|motherboards?|\brams?\b|memory\s+module|stands?|postolje|podiums?|\bstol\b|desks?|faraday|\bbags?\b|ruksak|backpacks?|pretinac|\balat\b|keyboards?|magic\s+keyboard|for\s+ipad)\b', re.I),
    'headphones': re.compile(r'\b(stand|holder|case|pouch|cable|adapter|steerer|tapered|routed|bicycle|bike|cycle|ec44|zs44|earpads?|ear\s*pads?|replacements?|\bcapa\b|cushions?|ivory\s+pearl|kendra|zs\d{2}|hellbender|cane\s+creek|lower\s+headset|visco)\b', re.I),
    'bitcoin-gear': re.compile(r'\b(t-?shirts?|hoodies?|hats?|caps?|tees?|majica|necklace|halskette|predator|vial|adults?|shirt|sticker|poster|mug|socks?|\bsef\b|namještajni)\b', re.I),
    'sneakers': re.compile(r'\b(racks?|cabinets?|trees?|polish|horn|organizer|insoles?|laces?|socks?|magazines?|trainer\s+box|steelix|pokemon|pokémon)\b', re.I),
    'travel': re.compile(r'\b(gastronorm|tava|posude|hotel\s+pans?|luggage\s+tag|luggage\s+lock|teddy|plush|stuffed|soft\s+toys?|vinyl|lps?|albums?|orchestra|\bcd\b|pets?|dogs?|pseći|ljubimce|drinks?\s+trolley|bar\s+trolley|bar\s+cart|tea\s+trolley)\b', re.I),
    'watches': re.compile(r'\b(coins?|oz\s+silver|watch\s+roll|extra\s+links|ingot|bullion|winders?|warhammer|spearhead|flesh-eater|\baos\b|miniatures?|wargames?|deauther|wifi|auditorias?|watch\s+cases?|lanterns?|lighting|chandeliers?|sconces?|farmhouse|vinyl|albums?|records?|\blps?\b|expanded\s+edition|watch\s+box|nights?\s+watch|attachments?|song\s+of\s+ice|travel\s+rolls?|set\s+a\s+watch|cleaning\s+kits?)\b', re.I),
    'coffee': re.compile(r'\b(overcoats?|coats?|cashmere|woolwise|scheepjes|yarns?|schilderij\w*|picture\\s+frames?|tea\b|teas\b|jacket|hoodie|sweater|shirt|polar|tallow|posters?|prints?|stickers?|art\s+print|cadeira|chairs?|stool|sofa|armchair|poltrona|estofada|furniture|mesa|table|orchestra|\bcd\b|vinyl|album|soundtrack|ceiling|fans?|lamps?|lighting|chandelier|templates?|logic\s+pro|sprüche|sprueche|[2-9]\d\s*kg|restaurant\s+charcoal|matcha|coolers?|icebox|nevera|sram|\baxs\b|flattop|bicycles?|\bbikes?\b|cortaviento|windbreakers?|chaqueta|cosplay|maid\s+caf[eé]|outfits?|mochilas?|backpacks?|trekking|foyer|\blights?\b|pantal[oó]n(?:es)?|pants|trousers|chai|helmets?|cycling|consultants?|konzultant|lemax|collectibles?|figurines?|ornaments?|miniatures?|snow\s+village|department\s+56|klatch|mugs?|tumblers?|coffee\s+cups?)\b', re.I),
    'chocolate': re.compile(r'\b(overcoats?|coats?|jackets?|cashmere|woolwise|scheepjes|yarns?|schilderij\w*|picture\\s+frames?|collagen|proteins?|whey|creatine|sweater|hoodie|shirt|\bcd\b|vinyl|albums?|soundtrack|lps?|filament|prusament|woodfill|stroller|košara|kosara|ruksak|backpacks?|onepieces?|previjanje|jewell?ery|chocolate\s+brown|pu\s+leather|upholstered|stools?|furniture|chairs?|sofa|thc|sneakers?|boots?|mirrors?|libido|stamina|cordyceps|flavor|strips|collectibles?|figurines?|figures?|ornaments?|snow\s+village)\b', re.I),
    'fashion': re.compile(r'\b(gift\s+card|voucher)\b', re.I),
    'wine-spirits': re.compile(r'\b(overcoats?|coats?|jackets?|cashmere|woolwise|scheepjes|yarns?|schilderij\w*|picture\\s+frames?|lijsten?|opener|aerator|stopper|glass(?:es)?|rack|vinegar|tasting\s+tour|posters?|prints?|tumblers?|shirts?|tees?|switches?|levers?|crossbody|concealed\s+carry|handbags?|purses?|isolators?|\bstove\b|vapes?|thc|stunt|breakaway|\bprops?\b|pistons?|\btsi\b|hoodies?|sweatshirts?|faded\s+wine|parfum|perfume|eau\s+de|cologne|fragrance|wall\s+plugs?|ammunition|\bammo\b|rifle|\brounds?\b|shooting|vanity|lighting|lamps?|chandeliers?|pendants?|ceiling\s+lights?|sconces?|filament|prusament|pigments?|\brpla\b|vinyl|albums?|\blps?\b|records?)\b', re.I),
    'beauty': re.compile(r'\b(vinyl|lp\b|record|centre\s+labels?|passport|hardware\s+wallet)\b', re.I),
    'smart-home': re.compile(r'\b(industrial\s+m\.2|usb\s+dongle|ha-?low|wall\s+mounts?|tablet\s+mount)\b', re.I),
    'gadgets': re.compile(r'\b(repair|spare|part only|cases?|covers?|mounts?|holders?|vinyl|albums?|\blp\b|crossbody|\bbags?\b|supplements?|silica|extract|horsetail|capsules?|month\s+supply|carpet|detergent|karcher|cheesecakes?|cakes?|heat\s+shield|tablet\s+pads?|keyboards?|magic\s+keyboard|\d+\s+tablets?|vitamins?|softgels?|pills?|menopause|\d+\s*mg)\b', re.I),
    'gaming': re.compile(r'\b(gift\s+card|wallet\s+code|decorations?|faceplates?|3d[- ]printed|earpads?|cushions?|replacements?|crystal\s+formation)\b', re.I),
}

# Real coffee products, not "Café" / "coffee" as a colour on apparel, bags or furniture.
COFFEE_PRODUCT_RX = re.compile(
    r'\b(espresso|cappuccino|aeropress|chemex|pour[- ]over|latte|macchiato|'
    r'coffee\s+(?:beans?|grinders?|makers?|brew|roasters?|machines?|pots?|press(?:es)?|filters?|grounds?|pods?|capsules?)|'
    r'(?:ground|whole[- ]bean|specialty|filter|fresh(?:ly)?\s+roast(?:ed)?)\s+coffee|'
    r'bags?\s+(?:of\s+)?coffee|'
    r'kaffee|koffie|cafetière|'
    r'caf[eé]\s+(?:beans?|grinders?|machines?|moulu|en\s+grano|espresso|tostado|vergnano)|'
    r'1zpresso|moccamaster|baratza|hario|kalita|\bv60\b|clever\s+dripper|'
    r'whole[- ]beans?|coffee\s+beans?)\b',
    re.I,
)
CAFE_COLOR_RX = re.compile(
    r'\b(?:caf[eé]|cafe)\b|'
    r'\bcoffee[- ](?:colored|coloured|colour|color|brown|black|beige|tan)\b|'
    r'\b(?:color|colour|in)\s+caf[eé]\b|'
    r'\bcoffee\b',
    re.I,
)
APPAREL_BAGS_FURNITURE_RX = re.compile(
    r'\b(pantal[oó]n(?:es)?|pants|trousers|jeans|shorts|skirts?|dresses?|'
    r'jackets?|hoodies?|sweaters?|shirts?|coats?|parkas?|chaquetas?|'
    r'cortaviento|windbreakers?|blouses?|cardigans?|polos?|leggings?|chinos?|'
    r'mochilas?|backpacks?|bags?|totes?|coolers?|icebox|nevera|handbags?|purses?|'
    r'chairs?|stools?|sofas?|armchairs?|poltrona|furniture|mesas?|tables?|'
    r'upholstered|outdoor|sendero|trekking)\b',
    re.I,
)

CHOCOLATE_FOOD_RX = re.compile(
    r'\b(bars?|bonbons?|pralines?|truffles?|ganache|cocoa|cacao|'
    r'tablets?|blocks?|chips?|chunks?|powders?|'
    r'hot\s+chocolate|drinking\s+chocolate|cocoa\s+powder|'
    r'advent\s+calendars?|assortments?|selections?|'
    r'snowballs?|caramels?|brownies?|cookies?|biscuits?|cakes?|'
    r'milk\s+chocolate|dark\s+chocolate|white\s+chocolate|'
    r'chocolate\s+(?:bar|cake|chip|cookie|biscuit|brownie|truffle|praline|box|covered|coated|sauce|spread|drinking)|'
    r'chocolates|boxed\s+chocolate)\b',
    re.I,
)
CHOCOLATE_NONFOOD_RX = re.compile(
    r'\b(collectibles?|figurines?|figures?|ornaments?|miniatures?|'
    r'snow\s+village|statues?|sculptures?|dolls?|keepsakes?|die[- ]cast|'
    r'prefers\s+chocolate)\b',
    re.I,
)

SHOE_SIGNAL_RX = re.compile(
    r'\b(shoes?|sneakers?|footwear|runners?|kicks|high[- ]tops?|low[- ]tops?)\b',
    re.I,
)
SHOE_SIZE_RX = re.compile(
    r'\b(?:(?:us|uk|eu|eur)\s*\d{1,2}(?:\.\d)?|\d{2}\s*(?:eu|eur)|size\s+\d{1,2}(?:\.\d)?)\b',
    re.I,
)
SHOE_BRAND_RX = re.compile(
    r'\b(nike|adidas|yeezy|jordans?|air\s+max|air\s+force|new\s+balance|asics|puma|reebok|'
    r'vans|converse|salomon|hoka|on\s+running|veja|autry|axel\s+arigato|jacquemus|'
    r'saucony|mizuno|brooks|merrell|timberland|dr\.?\s*martens|birkenstock|'
    r'golden\s+goose|common\s+projects|ultraboost|gazelle|samba|spezial|pegasus|'
    r'dunk\s+(?:low|high)|blazer|vomero|gel[- ]kayano|gel[- ]nimbus|'
    r'antony\s+morato|satoshoes|nb\s+\d{3,4})\b',
    re.I,
)


def coffee_title_ok(t: str) -> bool:
    """Keep origin/brand coffee names and titles that say coffee/espresso/grinder/beans.

    Bare "Café"/"cafe" (a common colour on apparel, bags and furniture) is not enough.
    English "coffee" counts as a product word unless it is only a colour phrase.
    """
    # Collectible village pieces ("Lemax Coffee Klatch") and merch mugs are not coffee.
    if re.search(
        r'\b(lemax|collectibles?|figurines?|ornaments?|miniatures?|snow\s+village|'
        r'department\s+56|klatch|mugs?|tumblers?|coffee\s+cups?)\b', t, re.I
    ):
        return False
    # "coffee liquor" / "espresso brown helmet" are not coffee products
    if re.search(r'\b(liqueurs?|liquors?|spirits)\b', t, re.I) and not re.search(
        r'\b(grinders?|beans?|machines?|capsules?|pods?)\b', t, re.I
    ):
        return False
    if re.search(r'\bespresso[- ](?:brown|black|coloured|colored|matte)\b', t, re.I) and not re.search(
        r'\b(grinders?|beans?|coffees?|machines?)\b', t, re.I
    ):
        return False
    if COFFEE_PRODUCT_RX.search(t):
        return True
    color_coffee = re.search(
        r'\bcoffee[- ](?:colored|coloured|colour|color|brown|black|beige|tan)\b', t, re.I
    )
    if re.search(r'\bcoffees?\b', t, re.I) and not color_coffee:
        return True
    if APPAREL_BAGS_FURNITURE_RX.search(t) and not COFFEE_PRODUCT_RX.search(t) and not (
        re.search(r'\bcoffees?\b', t, re.I) and not color_coffee
    ):
        return False
    if color_coffee and APPAREL_BAGS_FURNITURE_RX.search(t):
        return False
    if re.search(r'\b(?:caf[eé]|cafe)\b', t, re.I):
        return False
    return True


def chocolate_food_ok(t: str) -> bool:
    if CHOCOLATE_NONFOOD_RX.search(t):
        return False
    if re.search(r'\b(sunscreens?|sun\s+screens?|\bspf\b|lotions?|sunblocks?)\b', t, re.I):
        return False
    return bool(CHOCOLATE_FOOD_RX.search(t))


def sneakers_ok(t: str) -> bool:
    # "trainer" alone is not a shoe (elite trainer box, ORCA TRAINER, trading-card "trainers").
    if re.search(r'\b(vaporizers?|vapes?|kr[aä]uter)\b', t, re.I):
        return False
    if SHOE_SIGNAL_RX.search(t) or SHOE_BRAND_RX.search(t) or SHOE_SIZE_RX.search(t):
        return True
    if re.search(r'\btrainers?\b', t, re.I):
        return False
    return True


def bucket_for(title: str, node: str) -> str | None:
    t = _norm(title)
    # A "Chocolate" sweater is fashion, not candy.
    if _CLOTHING_RX.search(t) and re.search(r'chocolate', t, re.I) and not re.search(r'\b(bar|cocoa|cacao|praline|truffle|ganache)\b', t, re.I):
        if not ACCESSORY_RX.search(t):
            return 'fashion'
    # Title keywords win when they clearly name the product, so a generic
    # "electronics" node can still become headphones / phones.
    for name, rx in TITLE_BUCKETS:
        if rx.search(t):
            if name == 'watches' and WATCH_STRAP_RX.search(t):
                return None
            if name in ('phones', 'laptops', 'gadgets', 'headphones') and ACCESSORY_RX.search(t):
                continue
            if name == 'chocolate' and SWEETS_NOT_CHOCOLATE.search(t) and not re.search(r'chocolate', t, re.I):
                continue
            if name == 'chocolate' and NODE_CONTRADICT['chocolate'].search(t):
                continue
            if name == 'wine-spirits' and BEER_RX.search(t) and not re.search(r'\b(wine|whisky|whiskey|gin|rum|vodka|tequila|spirits)\b', t, re.I):
                if (node or '').startswith('food/alcohol'):
                    return 'wine-spirits'
                continue
            bad = NODE_CONTRADICT.get(name)
            if bad and bad.search(t):
                continue
            if name == 'gadgets' and re.search(r'\btablets?\b', t, re.I) and re.search(
                r'\b(\d+\s+tablets?|vitamins?|supplements?|softgels?|pills?|menopause|\d+\s*mg)\b', t, re.I
            ) and not re.search(r'\b(ipad|android\s+tablet|galaxy\s+tab|tablet\s+(?:pc|computer))\b', t, re.I):
                continue
            if name == 'bitcoin-gear' and re.search(r'\bpassport\s+wallet\b', t, re.I) and not re.search(
                r'\b(foundation|hardware\s+wallet|coldcard|trezor|ledger|bitbox|jade)\b', t, re.I
            ):
                continue
            if name == 'coffee' and not coffee_title_ok(t):
                continue
            if name == 'chocolate' and not chocolate_food_ok(t):
                continue
            if name == 'sneakers' and not sneakers_ok(t):
                continue
            if name == 'headphones' and re.search(r'\bairpods?\b', t, re.I) and (
                re.search(r'[-–—]\s*airpods?', t, re.I)
                or not re.search(
                    r'\b(headphones?|earbuds?|earphones?|airpods?\s+max|generation|with\s+anc|active\s+noise|apple\s+airpods?)\b', t, re.I
                )
            ) and not re.search(r'\b(generation|with\s+anc|active\s+noise|apple\s+airpods?|airpods?\s+max)\b', t, re.I):
                # Case Mate "Sheer Twinkle Silver - AirPods Pro 3" / "Tough - AirPods 4"
                continue
            return name
    # Node can fill in when the title is a brand or origin name ("Sidamo Guji",
    # "Malbec Reserva") but is dropped if the title clearly contradicts the bucket.
    # These buckets need a title that actually names the product (a phone model,
    # "laptop"/"ThinkPad", "headphones", …). A taxonomy node alone is too loose
    # ("Galaxy's Deadliest" game pack, "Galaxy Black" filament, a $40 "ThinkPad"
    # part priced as a computer).
    TITLE_REQUIRED = {
        'phones', 'laptops', 'headphones', 'watches', 'sneakers', 'gaming',
        'travel', 'smart-home', 'gadgets', 'bitcoin-gear', 'chocolate', 'fashion',
    }
    bucket = NODE_BUCKET.get(node or '')
    if not bucket:
        return None
    if bucket in TITLE_REQUIRED:
        return None
    bad = NODE_CONTRADICT.get(bucket)
    if bad and bad.search(t):
        return None
    if bucket == 'watches' and WATCH_STRAP_RX.search(t):
        return None
    if bucket == 'coffee' and not coffee_title_ok(t):
        return None
    return bucket



def score_item(title: str, node: str, stock: str, usd: float, flags: int, bucket: str) -> int:
    s = BUCKET_WEIGHT.get(bucket, 40)
    st = (stock or '').strip().lower()
    if st in ('in', 'instock', 'preorder'):
        s += 12
    # sweet-spot prices feel more "buyable" on a homepage
    if 25 <= usd <= 400:
        s += 10
    elif 15 <= usd < 25 or 400 < usd <= 800:
        s += 4
    elif 800 < usd <= 1500:
        s += 0
    words = WORD_RX.findall(title or '')
    if 2 <= len(words) <= 12:
        s += 4
    if flags & 1:  # accessory flag from the index
        if bucket not in ('headphones', 'watches', 'fashion', 'sneakers'):
            s -= 25
    if ACCESSORY_RX.search(title or '') and bucket in ('phones', 'laptops', 'gadgets'):
        s -= 30
    if WATCH_STRAP_RX.search(title or ''):
        s -= 40
    return s


def consider(c: dict) -> dict | None:
    """Return a scored pool record, or None if the item should not be featured."""
    title = _norm(c.get('title') or '')
    path = (c.get('path') or '').strip()
    img = (c.get('img') or '').strip()
    stock = (c.get('stock') or '').strip()
    price = c.get('price') or ''
    currency = (c.get('currency') or '').strip()
    node = (c.get('node') or '').strip()
    shop_cat = c.get('shopCategory') or c.get('shop_category') or ''
    shop_name = c.get('shopName') or c.get('shop_name') or ''
    shop_sells = c.get('shopSells') or c.get('shop_sells') or ''
    flags = int(c.get('flags') or 0)
    shop_id = c.get('shopId') or c.get('shop_id') or ''
    if not shop_id or not path:
        return None
    if flags & 2:  # collection row
        return None
    if c.get('adult') or c.get('adultShop'):
        return None
    if not good_image(img):
        return None
    if not known_stock_ok(stock):
        return None
    why = is_excluded(title, node, shop_cat, flags, shop_name=shop_name, shop_sells=shop_sells)
    if why:
        return None
    amt = parse_amount(price)
    usd = to_usd(amt, currency)
    if usd is None or usd > MAX_USD:
        return None
    bucket = bucket_for(title, node)
    if not bucket:
        return None
    floor = BUCKET_MIN_USD.get(bucket, MIN_USD)
    if DESKTOP_GPU_RX.search(title):
        floor = max(floor, DESKTOP_GPU_MIN_USD)
    if usd < floor:
        return None
    sc = score_item(title, node, stock, usd, flags, bucket)
    if sc < 50:
        return None
    return {
        'title': title,
        'path': path,
        'img': img,
        'price': str(price),
        'currency': currency,
        'stock': stock,
        'shopId': shop_id,
        'cat': bucket,
        'score': sc,
    }


def build_featured_pool(candidates: list, built_at: str = '') -> list:
    """Score every candidate and keep a diverse, size-capped pool.

    A first pass reserves up to POOL_PER_BUCKET_MIN items in every appeal
    bucket so high-weight categories (phones, laptops) cannot crowd out
    fashion, beauty, chocolate or travel. A second pass fills by score.
    """
    scored = []
    for c in candidates:
        rec = consider(c)
        if rec:
            scored.append(rec)
    scored.sort(key=lambda r: (-r['score'], r['shopId'], r['title']))
    by_cat: dict[str, list] = {}
    for r in scored:
        by_cat.setdefault(r['cat'], []).append(r)
    cats = sorted(by_cat, key=lambda c: -BUCKET_WEIGHT.get(c, 0))
    per_shop: dict[str, int] = {}
    per_cat: dict[str, int] = {}
    out = []
    used: set[tuple[str, str]] = set()

    def add(r) -> bool:
        key = (r['shopId'], r['path'])
        if key in used or len(out) >= POOL_MAX:
            return False
        if per_shop.get(r['shopId'], 0) >= POOL_PER_SHOP:
            return False
        if per_cat.get(r['cat'], 0) >= POOL_PER_BUCKET_MAX:
            return False
        used.add(key)
        per_shop[r['shopId']] = per_shop.get(r['shopId'], 0) + 1
        per_cat[r['cat']] = per_cat.get(r['cat'], 0) + 1
        out.append(r)
        return True

    for c in cats:
        n = 0
        for r in by_cat[c]:
            if n >= POOL_PER_BUCKET_MIN:
                break
            if add(r):
                n += 1
    for r in scored:
        if len(out) >= POOL_MAX:
            break
        add(r)
    return out


# EU reserve (2026-12-04, the maintainer): extra quality-scored candidates from shops based in EU27 + CH/NO/IS/LI, written to
# featured-pool.json "euItems". Used only to refill homepage "Top picks" rows for EU visitors so those rows can
# show EU-based shops. Same consider() quality rules as the pool, plus the homepage-row exclusions and the
# service / add-on / accessory title checks below. The main pool ("items") is unchanged.
EU27_CODES = {
    'AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT',
    'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE',
}
# EU27 + CH, NO, IS, LI. Homepage Top picks and the EU/region reserve use this set (the maintainer 2026-12-04).
EURO_REGION_CODES = EU27_CODES | {'CH', 'NO', 'IS', 'LI'}
EU_RESERVE_PER_BUCKET = 60
EU_RESERVE_PER_SHOP_BUCKET = 8
# Same title exclusions as the homepage rows (app/lib/home-mockup.ts HOME_EXCLUDE).
HOME_ROW_EXCLUDE_RX = re.compile(
    r'\b(prop|duffels?|adult|sex|sexy|lingerie|erotic|porn|guns?|ammo|ammunition|rifles?|pistols?|firearms?|'
    r'holsters?|weapons?|knife|knives|cannabis|cbd|thc|kratom|vapes?|vaping|vapori[sz]ers?|e-?liquid|nic salt|mary\s+jane|aschenbecher|ashtrays?|best\s+buds|freihändig\w*\s+smoker|peptides?|'
    r'retatrutide|tirzepatide|semaglutide|coldcard|trezor|ledger|bitbox|jade|hardware wallets?|seed ?plates?|'
    r'miners?|mining|'
    r'ciklonski\s+separator|cyclone\s+separator|water\s+pumps?|wasserpumpe|'
    r'ogledalo\s+retroviz\w*|retrovizor\w*|rearview\s+mirror|rauchrohr\w*|ofenrohr\w*|chimney[\s-]?pipes?|'
    r'figuarts|nano\s+banana)\b', re.I)
# Not the product itself: warranties / protection plans, repair services and kits, digital accounts / credits,
# and device accessories (Joy-Con pairs, cameras and bags for a console, power supplies, graphics cards ...).
EU_RESERVE_NOT_PRODUCT_RX = re.compile(
    r'\b(apple\s*care|protection\s+plan|warranty|garantie|gwarancja|insurance|verzekering|'
    r'repair|reparatur|naprawa|wymiana|kondensator\w*|capacitor|tausch|replacement|'
    r'konto|account|credits?|subscription|'
    r'joy[\s-]?cons?|power\s+supply|netzteil|zasilacz|graphics?\s+card|grafikkarte|psu)\b|'
    r'\b(nintendo\s+switch(?:\s*2)?|playstation\s*\d|ps[45]|xbox(?:\s+series\s+[xs])?)\s*[-–—]\s*(camera|bag|case|cover|dock)\b',
    re.I,
)


# Parts, add-ons and misfiled titles seen in EU-based candidates (laptop memory, WWAN modules, docking stations,
# screen extenders, onsite warranties, paint nozzles, model-kit parts, games filed under fashion, decor, cable ...).
EU_RESERVE_PARTS_RX = re.compile(
    r'\b(memory|ram|ddr[345]|sodimm|modules?|wwan|m\.2|pcie|pci-e|docking|dock|stacja\s+dokuj\w*|'
    r'screen\s+extender|portable\s+\S+\s+screen|onsite|on-site|nozzle|aircap|buds\d*|'
    r'power\s+bay|adapter|adaptor|power\s+pack|power\s*bank|akku|battery|batteries|travel\s+case|fineline)\b',
    re.I,
)
EU_RESERVE_BUCKET_NOT_RX = {
    'fashion': re.compile(
        r'\b(lego|funko|figuarts|sh\s*figuarts|spray\s+skirt|nintendo|switch|ps[45]|playstation|xbox|ns2?|'
        r'pflanzgef\w*|blumentopf|deko|cable|cat\s?[5-8]|folie|doll|figur\w*|costume)\b'
        r'|\bgreat\s+pretenders\b|\bsnuzpod\w*|\btripp\s+trapp\b|\bhranilica\b|\bkreveti\w*|\bkolijevka\b|'
        r'^(hoodie|t-?shirt|sweatshirt|shirt|jacket|pants|sneakers?)\s*$|'
        r'^t-?shirt\s+(frauen|m[aä]nner|damen|herren|female|male|women|men|unisex)\s*$', re.I),
    'sneakers': re.compile(r'\b(socks?|socken|skarpety)\b', re.I),
    'watches': re.compile(r'\b(imoo|kids?|kinder|dzieci\w*|watch\s+phone|strap|band\s+only)\b', re.I),
    'phones': re.compile(r'\b(buds|earphones?|ear\s*pods?)\b', re.I),
    'headphones': re.compile(
        r'\bheadset\s+0[.,]\d+\s*mm\b|\bairbrush\b|\bufc\s+headset\b|\b(vr2?|psvr2?|quest\s*\d)\b.*\bheadset\b|'
        r'\bin-?ear\s+monitor\w*|\bprij[ií]ma\w*|\bearphone\s+microphone\b', re.I),
    'laptops': re.compile(r'\b(headset|speaker|keyboard|mouse|monitor)\b', re.I),
    'gaming': re.compile(r'\b(chair|mouse|keyboard|lego|camera)\b', re.I),
}


EU_RESERVE_USED_RX = re.compile(r'\b(used|refurbished|rabljen\w*)\b', re.I)


HOME_COLLAGE_PATH_RX = re.compile(r'motorola-moto-g06-power-4-256gb-laurel-oak', re.I)


def eu_reserve_ok(r: dict) -> bool:
    t = r.get('title') or ''
    if HOME_ROW_EXCLUDE_RX.search(t) or EU_RESERVE_NOT_PRODUCT_RX.search(t) or EU_RESERVE_PARTS_RX.search(t):
        return False
    if HOME_COLLAGE_PATH_RX.search(r.get('path') or '') or HOME_COLLAGE_PATH_RX.search(r.get('img') or ''):
        return False
    bad = EU_RESERVE_BUCKET_NOT_RX.get(r.get('cat') or '')
    if bad and bad.search(t):
        return False
    if EU_RESERVE_USED_RX.search(t):
        return False
    if (r.get('stock') or '') == 'preorder':
        return False
    return True


def _eu_shop_ids() -> set:
    try:
        meta = json.loads((B / 'app' / 'public' / 'ps' / 'meta.json').read_text())
    except Exception:
        return set()
    out = set()
    for sh in meta.get('shops') or []:
        c = (sh.get('countryCode') or '').upper()
        if c == 'EU' or c in EURO_REGION_CODES:
            out.add(sh.get('id'))
    return out


def build_eu_reserve(candidates: list, pool: list) -> list:
    """Scored candidates from EU-based shops (recorded shop country), excluding items already in the main pool.
    Round-robin over shops inside each bucket (score order) so one shop cannot fill a bucket."""
    eu = _eu_shop_ids()
    in_pool = {(r.get('shopId'), r.get('path')) for r in pool}
    by_bucket: dict[str, dict[str, list]] = {}
    for c in candidates:
        sid = c.get('shopId') or c.get('shop_id') or ''
        if sid not in eu:
            continue
        r = consider(c)
        if not r or (r['shopId'], r['path']) in in_pool:
            continue
        if not eu_reserve_ok(r):
            continue
        by_bucket.setdefault(r['cat'], {}).setdefault(r['shopId'], []).append(r)
    out = []
    for bucket in sorted(by_bucket):
        shops = by_bucket[bucket]
        for lst in shops.values():
            lst.sort(key=lambda r: (-r['score'], r['title']))
        order = sorted(shops, key=lambda s: (-shops[s][0]['score'], s))
        taken = {s: 0 for s in order}
        n = 0
        i = 0
        while n < EU_RESERVE_PER_BUCKET and any(taken[s] < min(EU_RESERVE_PER_SHOP_BUCKET, len(shops[s])) for s in order):
            s = order[i % len(order)]
            i += 1
            if taken[s] < min(EU_RESERVE_PER_SHOP_BUCKET, len(shops[s])):
                out.append(shops[s][taken[s]])
                taken[s] += 1
                n += 1
    return out


def candidates_from_shards(ps_dir: Path | None = None) -> list:
    import prodcat
    taxo = sorted(prodcat.NODES)
    adult_i = taxo.index('adult')
    ps = ps_dir or (B / 'app' / 'public' / 'ps')
    meta = json.loads((ps / 'meta.json').read_text())
    shops = meta['shops']
    by_idx = list(shops)
    out = []
    shard_dir = ps / 'p'
    files = sorted(shard_dir.glob('*.json'), key=lambda p: int(p.stem) if p.stem.isdigit() else 0)
    for fp in files:
        rows = json.loads(fp.read_text())
        for rec in rows:
            title, path, img_s, price, currency, stock, si, node, flags = (list(rec) + ['', '', '', '', '', '', 0, -1, 0])[:9]
            si = int(si or 0)
            flags = int(flags or 0)
            node = int(node) if node is not None else -1
            if si < 0 or si >= len(by_idx):
                continue
            shop = by_idx[si]
            node_name = taxo[node % 100] if isinstance(node, int) and node >= 0 else ''
            item_adult = isinstance(node, int) and node >= 0 and node % 100 == adult_i
            imgp = shop.get('imgp') or ''
            img = (imgp + img_s) if img_s else ''
            out.append({
                'title': title,
                'path': path,
                'img': img,
                'price': price,
                'currency': currency,
                'stock': stock,
                'shopId': shop['id'],
                'node': node_name,
                'flags': flags,
                'shopCategory': shop.get('category') or '',
                'shopName': shop.get('name') or '',
                'shopSells': shop.get('sells') or '',
                'adult': item_adult or bool(shop.get('adult')),
                'adultShop': bool(shop.get('adult')),
            })
    return out


def write_pool(items: list, built_at: str, dest: Path | None = None, eu_items: list | None = None) -> Path:
    dest = dest or FEAT
    dest.parent.mkdir(parents=True, exist_ok=True)
    doc = {'builtAt': built_at, 'items': items}
    if eu_items is not None:
        doc['euItems'] = eu_items
    elif dest.exists():
        # keep an existing EU reserve when the caller does not rebuild it
        try:
            prev = json.loads(dest.read_text()).get('euItems')
            if prev:
                doc['euItems'] = prev
        except Exception:
            pass
    dest.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')))
    return dest


def pool_stats(items: list) -> dict:
    from collections import Counter
    return {
        'n': len(items),
        'shops': len({i['shopId'] for i in items}),
        'cats': dict(Counter(i.get('cat') for i in items).most_common()),
        'stock': dict(Counter(i.get('stock') or '' for i in items)),
        'minScore': min((i.get('score') or 0) for i in items) if items else 0,
        'maxScore': max((i.get('score') or 0) for i in items) if items else 0,
    }


def main(argv: list[str] | None = None) -> int:
    import time
    argv = list(sys.argv[1:] if argv is None else argv)
    built_at = time.strftime('%Y-%m-%dT%H:%M:%S%z')
    if '--from-shards' in argv:
        cands = candidates_from_shards()
        items = build_featured_pool(cands, built_at)
        write_pool(items, built_at, eu_items=build_eu_reserve(cands, items))
        print(json.dumps({'builtAt': built_at, **pool_stats(items)}, ensure_ascii=False))
        return 0
    print('usage: featured_mix.py --from-shards', file=sys.stderr)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
