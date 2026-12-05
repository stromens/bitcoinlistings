#!/usr/bin/env python3
"""Product-level category for the search category filter (zero AI, deterministic, recomputed on every index build).

The filter used to read the *shop's* business category, so a Tech shop's gold bracelets, game items and fridges all
showed under Tech. Now every product gets its own category, decided in this order:
  1. data/product_category_overrides.json  {"shops": {shopId: "Category"}, "guess": {shopId: "Category"}}
     (a shop that is wrongly filed as a whole / the category for its items nothing matched)
  2. title rules, any language: bullion / coins -> Art & Collectibles, home appliances -> Home
  3. the product's taxonomy node (prodcat: title words, the shop's own product type / tags, multi-language) mapped to a
     filter category; source-2 nodes (nothing matched, guessed from the shop's dominant node) follow the shop's own
     category when that is specific, and the guessed node only for general stores (E-commerce / Other)
  4. nothing known -> the shop's category
The business category on the shop itself is untouched (shop pages, /shops). Nothing is hidden or removed.
"""
from __future__ import annotations
import _paths  # noqa: E402
import json, re, unicodedata
from pathlib import Path

B = Path(_paths.ROOT_S)
OVERRIDES = B / 'data' / 'product_category_overrides.json'

# shop-level spellings -> the one label (also applied to the shop docs by build_index)
ALIASES = {
    'electronics': 'Tech', 'tech': 'Tech', 'food & beverages': 'Food & Beverages', 'fashion & accessories': 'Apparel',
    'fashion & apparel': 'Apparel', 'jewelry & gold': 'Jewelry',
}
GENERIC = {'E-commerce', 'Other'}
SERVICE_OK = {'Tech', 'App', 'Services', 'Legal & Services', 'Education'}


def canon(cat: str) -> str:
    c = (cat or '').strip()
    if not c:
        return 'Other'
    return ALIASES.get(c.lower(), c)


def _norm(s: str) -> str:
    s = unicodedata.normalize('NFKD', (s or '').lower())
    return ''.join(ch for ch in s if not unicodedata.combining(ch))


BULLION_WORDS = re.compile(
    r"\b(?:bullion|goldbarren|silberbarren|lingots?|lingote|lingotes|krugerrands?|maple[- ]leaf|philharmoniker|silver[- ]eagles?|"
    r"gold[- ]eagles?|britannia|numismat\w*|(?:gold|silber)muenze\w*|monedas? de (?:oro|plata)|pieces? d.(?:or|argent)|monete? d.(?:oro|argento)|"
    r"moeda de (?:ouro|prata)|zlat[ae] mince|stribrn[ae] mince|zlata cihla)\b")
BULLION_WEIGHT = re.compile(r"\b\d+(?:[.,/]\d+)?\s?(?:g|gr|gram|grams|kg|kilo|kilogram|oz|ounce|ounces|unze|unzen|once|troy)\b")
BULLION_ITEM = re.compile(r"\b(?:gold|silver|silber|platinum|palladium)[- ]?(?:bars?|coins?|munze|munzen|medals?|ingots?|cast bar|combibar)\b|\b(?:bars?|coins?|ingots?)\b.{0,12}\b(?:gold|silver|platinum)\b")
INSTRUMENT = re.compile(r"\b(?:guitars?|gitarre\w*|telecaster|stratocaster|pianos?|clavinova|cymbals?|ukuleles?|violins?|saxophones?|trumpets?|drum ?kits?|banjo|mandolin)\b")
# Unambiguous clothing words. Short words (cap/hat/tee) are handled separately so
# "Western Digital", "hi-hat", "end cap", "400 Caps" and "golf tees" stay put.
SHIRT = re.compile(
    r"\b(?:t-?shirts?|shirts?|majica|majice|majici|majico|majic\w*|hoodies?|hoodie|hooded|"
    r"sweatshirts?|sweaters?|pullover\w*|jumpers?|kapuzenpullover|kapuzenjacke|"
    r"camiseta\w*|camisas?|maglietta\w*|magliette|chemises?|tricko|tricka|koszulk\w*|koszula|"
    r"trikot\w*|polo[- ]?shirts?|beanies?|berets?|tuques?|"
    r"kapa|kape|kapo|kapice|kapica|kapucar\w*|kapuca|mutze|muetze|mutzen|"
    r"gorra\w*|casquette\w*|cappello|cappelli|berretto|czapka\w*|muts|"
    r"jackets?|jacken?|giacca|vests?|vestes?|westen?|tank[- ]?tops?|singlets?|"
    r"blouses?|dresses?|skirts?|kimonos?|"
    r"schwimmshorts|swim[- ]?shorts|boardshorts|badehosen?|badeshorts|shorts)\b")
SHIRT_CAP = re.compile(r"\bcaps?\b")
SHIRT_HAT = re.compile(r"\bhats?\b")
SHIRT_TEE = re.compile(r"\btees?\b")
TECH_CAP = re.compile(
    r"\b(?:end|dust|lens|port|protective|cover|valve|connector|battery|oil|gas|screw|nut|cable|"
    r"conduit|rubber|plastic|silicone|keyed|male|female|panel|socket|plug|hose|pipe|threaded|"
    r"flange|breather|filler|radiator|fuel|stem|mic|microphone|coil|bicolou?r|inspection|"
    r"tyre|tire)\s+-?caps?\b"
    r"|\bcaps?\s+(?:for|nut|screw|off|with seal)"
    r"|\b(?:cover|protective) caps?\b"
    r"|\b\d+\s+caps?\b"
    r"|\b\w+-caps?\b"
    r"|\b(?:bcaa|capsules?)\b"
    r"|\bmic caps?\b")
TECH_HAT = re.compile(r"\b(?:hi-?hats?|hard hats?)\b")
TECH_TEE = re.compile(
    r"\b(?:golf|inspection|pipe|bnc|hdmi|usb|coax|coaxial)\s+tees?\b"
    r"|\btees?\s+(?:adapter|piece|joint|connector|fitting|off)\b")
SCULPTURE = re.compile(
    r"\b(?:sculptures?|skulptur\w*|escultura\w*|scultura\w*|sculture|socha\w*|"
    r"figurines?|figurka\w*|figurettes?|statuettes?|statues?|statua\w*|standbeeld\w*|"
    r"busts?|buste\w*|action[- ]figures?)\b")
STICKER = re.compile(r"\b(?:stickers?|aufkleber|nalepk\w*|pegatinas?|autocollants?|adesivi?|patch|patches)\b")
POSTER = re.compile(r"\b(?:posters?|plakate?n?|plakat\w*|affiches?|carteles?)\b")
CANDLE = re.compile(r"\b(?:candles?|kerzen?|kerze|velas?|candele|bougies?|svece|svijece)\b")
COOKIE = re.compile(r"\b(?:cookie cutters?|platzchenausstecher|plaetzchenausstecher|ausstecher|emporte-pieces?)\b")
MOWER = re.compile(r"\b(?:lawn[- ]?mowers?|rasenmaher\w*|kosilica|kosilice|tondeuse\w*|cortacesped|tagliaerba)\b")
PEN = re.compile(r"\b(?:ballpoint|rollerball|fountain pens?|gel[- ]pens?|kugelschreiber|fuellfeder|fullfeder|nalivno|jotter|fineliner)\b")
AVIARY = re.compile(r"\b(?:aviary|aviaries|voliere|woliera|vogelkfig\w*|bird[- ]cages?)\b")
SUBSCRIPTION = re.compile(r"\bkonto \w+ premium\b|\b(?:netflix|spotify|hbo max|disney\+|iptv|prime video|youtube premium|canva pro|chatgpt)\b|\bgonet tv\b")
TOUR = re.compile(r"\b(?:fuhrung|fuhrungen|guided tour|tour|workshop|seminar|kurs)\b")
MUG = re.compile(r"\b(?:taza\w*|mugs?|tasses?|tazze?|becher)\b")
LAMP = re.compile(r"\b(?:schreibtischlampe\w*|desk lamps?|table lamps?|floor lamps?|chandeliers?|sconces?|lampe de bureau|lampara\w*)\b")
APPLIANCE = re.compile(
    r"\b(?:fridges?|refrigerators?|freezers?|ovens?|cookers?|cooker hoods?|hobs?|dishwashers?|washing machines?|washer dryers?|"
    r"tumble dryers?|vacuum cleaners?|robot vacuum\w*|kettles?|toasters?|blenders?|microwaves?|air ?fryers?|stoves?|range hoods?|"
    r"air conditioners?|dehumidifiers?|humidifiers?|"
    r"lodowk\w*|chlodziark\w*|zamrazark\w*|piekarnik\w*|pralk\w*|zmywark\w*|odkurzacz\w*|czajnik\w*|mikrofal\w*|frytkown\w*|"
    r"hladnjak\w*|zamrzivac\w*|pecnic\w*|stednjak\w*|perilic\w*|susilic\w*|usisavac\w*|kuhalo\w*|mikrovalna\w*|klima ?uredaj\w*|"
    r"kuhlschrank\w*|kuehlschrank\w*|gefrier\w*|waschmaschine\w*|geschirrspuler\w*|geschirrspueler\w*|backofen\w*|herdplatte\w*|kochfeld\w*|"
    r"staubsauger\w*|wasserkocher\w*|mikrowelle\w*|dunstabzug\w*|klimaanlage\w*|trockner\w*|"
    r"nevera\w*|refrigerador\w*|frigorific\w*|congelador\w*|lavadora\w*|lavavajillas|horno\w*|aspiradora\w*|hervidor\w*|microondas|"
    r"frigorifer\w*|congelator\w*|lavatrice\w*|lavastoviglie|aspirapolvere|forno a\w*|bollitore\w*|"
    r"refrigerateur\w*|congelateur\w*|lave-linge|lave linge|lave-vaisselle|aspirateur\w*|bouilloire\w*|grille-pain|"
    r"kachelofen\w*|pelletofen\w*|kaminofen\w*|koelkast\w*|vriezer\w*|wasmachine\w*|vaatwasser\w*|stofzuiger\w*|waterkoker\w*|magnetron\w*|"
    r"ledusskapi\w*|saldetuv\w*|skalbykl\w*)\b")
AMMO = re.compile(r"\b(?:\d{1,2}\s?(?:rd|rds|round|rounds)|5\.56|7\.62|9mm|\.223|\.308|12 gauge|ammo|ammunition|handguard|ar-15|ak-47|glock)\b")
SUNGLASSES = re.compile(r"\b(?:sunglasses|sonnenbrille\w*|gafas de sol|lunettes de soleil|occhiali da sole|sunglass)\b")
GASKET = re.compile(r"\b(?:dichtband|dichtung\w*|gasket\w*|weatherstrip\w*|flachdichtung\w*)\b")
TECH_HINT = re.compile(r"\b(?:tv|televisi\w*|monitor\w*|laptop\w*|notebook\w*|phone\w*|router\w*|printer\w*|projector\w*|soundbar|"
                       r"smart ?watch|tablet\w*|camera\w*|speaker\w*|gpu|cpu|ssd|usb|miner\w*|wallet\w*)\b")

# Strong tech cues in a title (any language). Electronics nodes found by title alone are noisy at shops that are not
# about tech ("Mickey Mouse", "Formidable Speaker", "Cushion" diamonds), so there they only count with one of these.
STRONG_TECH = re.compile(
    r"\b(?:iphone|ipad|ipod|macbook|airpods?|magsafe|imac|apple watch|samsung galaxy|pixel \d+|android|smartphones?|mobile phones?|"
    r"laptops?|chromebook|tablet pc|ssd|hdd|nvme|gpus?|cpus?|ddr[345]|motherboards?|graphics cards?|geforce|radeon|rtx ?\d+|ryzen|"
    r"usb(?:-c)?|hdmi|displayport|ethernet|wi-?fi|bluetooth|routers?|modems?|raspberry pi|arduino|bitaxe|antminer|asic|"
    r"hardware wallets?|trezor|coldcard|bitbox|seedsigner|headphones?|earbuds?|earphones?|kopfhorer|auriculares|casque audio|cuffie|"
    r"soundbars?|webcams?|dslr|mirrorless|gopro|drones?|dash ?cams?|chargers?|power ?banks?|smart ?watch(?:es)?|fitbit|garmin|"
    r"keyboards?|gaming mouse|playstation|ps[45]|xbox|nintendo|vr headset|printers?|toner|projectors?|microcontrollers?|"
    r"screen protectors?|phone cases?|tempered glass|televisions?|tv)\b")

NODE_CAT = {
    'adult': 'Adult', 'art': 'Art & Collectibles', 'books': 'Media', 'travel': 'Travel',
    'beauty': 'Health', 'health': 'Health', 'vape': 'Health', 'sports/fitness': 'Health',
    'food': 'Food & Beverages', 'fashion/jewelry': 'Jewelry', 'fashion': 'Apparel',
    'electronics': 'Tech', 'home': 'Home', 'baby': 'Home', 'tools': 'Home', 'gifts/party': 'Home',
    'toys': 'Other', 'pets': 'Other', 'gifts': 'Other', 'office': 'Other', 'auto': 'Other', 'sports': 'Other',
}
# kinds that stay with a Tech shop (printer paper, car electronics, soldering gear) instead of falling to Other / Home
TECH_SHOP_KEEP = {'tools', 'office', 'auto'}


def shop_is_techy(shop_cat: str, node_names: list, srcs: list) -> bool:
    """A shop whose own catalogue is about tech: filed Tech, or >=5% of its items are real tech (not 'accessories')."""
    if canon(shop_cat) == 'Tech':
        return True
    n = len(node_names)
    if n < 20:
        return False
    strict = sum(1 for nm, sr in zip(node_names, srcs) if sr <= 1 and nm.startswith('electronics') and nm != 'electronics/accessories')
    return strict >= 0.05 * n


def node_category(node: str, shop_cat: str) -> str:
    """node: taxonomy name like 'fashion/jewelry'; '' = unknown."""
    if not node:
        return ''
    if node == 'services':
        return shop_cat if shop_cat in SERVICE_OK else 'Services'
    if node in TECH_SHOP_KEEP and shop_cat == 'Tech':
        return 'Tech'
    if node == 'home/energy' and shop_cat == 'Tech':
        return 'Tech'
    n = node
    while n:
        if n in NODE_CAT:
            return NODE_CAT[n]
        n = n.rpartition('/')[0]
    return ''


_ov = None


def _load() -> dict:
    global _ov
    if _ov is None:
        try:
            _ov = json.loads(OVERRIDES.read_text())
        except Exception:
            _ov = {}
    return _ov


def overrides() -> dict:
    return _load().get('shops') or {}


def product_category(title: str, node: str, src: int, shop_cat: str, shop_id: str = '', techy: bool = True) -> str:
    """node: taxonomy node name ('' none), src: 0 title, 1 shop type/tags, 2 guessed from the shop, -1 none."""
    shop_cat = canon(shop_cat)
    ov = overrides().get(shop_id)
    if ov:
        return canon(ov)
    if shop_cat == 'Adult':
        return 'Adult'
    t = _norm(title)
    if node == 'adult':
        return 'Adult'
    if BULLION_WORDS.search(t) or (BULLION_WEIGHT.search(t) and BULLION_ITEM.search(t)):
        return 'Art & Collectibles'
    if SUBSCRIPTION.search(t) and not node.startswith('electronics/bitcoin'):
        return 'Services'
    if TOUR.search(t) and not TECH_HINT.search(t) and node in ('', 'electronics/bitcoin', 'electronics/accessories'):
        return 'Services'
    STICKER_PAPER = ('sticker papier','stickerpapier','sticker paper','fotopapier','photo paper','zink sticker','instakid sticker')
    if STICKER.search(t) and not any(x in t for x in STICKER_PAPER):
        return 'Other'
    if POSTER.search(t) and not any(x in t for x in ('towel','beach','printer','printen')):
        return 'Art & Collectibles'
    if CANDLE.search(t) or COOKIE.search(t) or MOWER.search(t):
        return 'Home'
    if PEN.search(t) or AVIARY.search(t):
        return 'Other'
    if SHIRT.search(t) and 'gatefold' not in t:
        return 'Apparel'
    if (SHIRT_CAP.search(t) and not TECH_CAP.search(t)) or (SHIRT_HAT.search(t) and not TECH_HAT.search(t)) or (SHIRT_TEE.search(t) and not TECH_TEE.search(t)):
        return 'Apparel'
    if SCULPTURE.search(t):
        return 'Art & Collectibles'
    if INSTRUMENT.search(t) and not node.startswith('electronics/bitcoin'):
        return 'Other'
    if (MUG.search(t) or LAMP.search(t)) and not TECH_HINT.search(t):
        return 'Home'
    if SUNGLASSES.search(t) and 'smart' not in t:
        return 'Apparel'
    if GASKET.search(t) and not TECH_HINT.search(t):
        return 'Home'
    if AMMO.search(t) and not node.startswith('electronics'):
        return 'Other'
    if APPLIANCE.search(t) and not TECH_HINT.search(t) and not node.startswith('electronics/phones'):
        return 'Home'
    if src < 0 or src >= 2:
        g = (_load().get('guess') or {}).get(shop_id)
        if g:
            return canon(g)
    if node and src >= 2 and shop_cat not in GENERIC:
        return shop_cat            # guessed from the shop's dominant node: keep the shop's own category
    c = node_category(node, shop_cat) if node else ''
    if c == 'Art & Collectibles' and shop_cat != 'Art & Collectibles' and (src >= 2 or shop_cat not in GENERIC):
        return shop_cat            # 'print' / 'portrait' / 'canvas' at an apparel, tech or media shop is not art; a guess is not art
    if c == 'Tech' and shop_cat != 'Tech':
        # a tech node at a shop that is not filed Tech: needs a tech shop (by its own catalogue) plus a real tech item
        if not STRONG_TECH.search(t) and (not techy or node == 'electronics/accessories'):
            return shop_cat if shop_cat != 'Tech' else 'Other'
    if c == 'Tech' and shop_cat == 'Art & Collectibles' and not STRONG_TECH.search(t):
        return shop_cat
    return c or shop_cat
