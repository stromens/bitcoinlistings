"""Post-classification guard for Gold & silver (2026-12-04, the maintainer: "Gold option has pic of a silver coin").

The bullion title rules match coin names (bare "krugerrand", "gold round", "gold nugget"), so a
"1 oz Silver Krugerrand" landed in Gold and "Gold Round Huggie Earrings" in bullion. Metal words win:
  fineness-qualified metal (999 fine silver, Feinsilber, .9999 [Au]) decides first (a silver coin with
  rose-gold plating stays Silver), then plain metal words with plating words ignored;
  silver -> jewelry/bullion/silver, gold -> jewelry/bullion/gold,
  platinum / palladium / several metals (sets) -> jewelry/bullion (parent), no metal word -> unchanged.
Non-bullion items in bullion nodes go to their own node: earrings / rings / necklaces & pendants /
bracelets, watches, whisky ("Gold Bar Whiskey"), craft pigments. Bullion stuck in 'other' or tech
nodes (weight + metal + coin/bar) is pulled into the metal node. Reclassify only, never hides. Zero AI.
"""
import re

_I = re.I
SILVER = re.compile(r"\b(silver|silber\w*|argent|plata|prata|srebr\w*|stříbr\w*|strieb\w*|ezüst\w*|zilver\w*|sølv|silv|feinsilber)\b", _I)
SILVER_SYM = re.compile(r"\[Ag\]|\bAg\s*\.?9{3,4}\b|\b\.?9{3,4}\s*Ag\b")
GOLD = re.compile(r"\b(gold|golden|goud|guld|złot\w*|zlat\w*|arany\w*|feingold|goldbarren|goldmünzen?)\b", _I)
GOLD_SYM = re.compile(r"\[Au\]|\bAu\s*\.?9{3,4}\b|\b\.?9{3,4}\s*Au\b")
PGM = re.compile(r"\b(platinum|platin|platine|platino|palladium|pallad\w*)\b", _I)
FINE_SILVER = re.compile(r"(\b(fine|fein|pure|reines?|\.?999\d?|24k)\s*-?\s*(silver|silber)\b|\bfeinsilber\b|\b(silver|silber)\s*\(?\.?9{3,4}\b|\[Ag\]|\bAg\s*\.?9{3}\b)", _I)
FINE_GOLD = re.compile(r"(\b(fine|fein|pure|reines?|\.?999\d?|24k|22k)\s*-?\s*gold\b|\bfeingold\b|\bgold\s*\(?\.?9{3,4}\b|\[Au\]|\bAu\s*\.?9{3}\b)", _I)
# decoration, not the metal of the item
PLATING = re.compile(r"\b(ros[eé]\s*-?gold|roségold|white\s+platinum|schwarzplatin|black\s+platinum|weißplatin|"
                     r"gold\s*-?\s*(plated|plating|gilded|layered|filled|tone|toned|colou?r(ed)?|accents?|highlights?|effect|foil|edition)|"
                     r"(plated|gilded|vergoldet|gilt)\b|platin(um)?\s*-?\s*(plated|veredelt)|\bplatin\b(?=\s*(\)|–|-|\+|$))|"
                     r"[+&]\s*(gold|platin\w*|ruthenium|colou?r)|(gold|platin\w*)\s*\+)", _I)
COIN = re.compile(r"\b(coins?|münzen?|bars?|barren|rounds?|bullion|ingots?|kovanica|poluga|moneta|sztabka|krugerrand|maple\s+leaf|eagle|philharmoni\w*|britannia|libertad|kangaroo|kookaburra|panda|buffalo|sovereign|vreneli|lunar|monster\s+box|tube\s+of|roll\s+of)\b", _I)
WEIGHT = re.compile(r"\b(\d+\s*/\s*\d+|\d+(\.\d+)?)\s*-?\s*(oz|ounces?|unzen?|g|gram|grams|gramm|kg|kilo|kilos|kilogram|kilograms|troy)\b|\bkilo\b|\bounce\b", _I)

EARRING = re.compile(r"\b(earrings?|hoops?|hoop\s+trio|ohrring\w*|ohrstecker|huggies?|studs?\b|boucles?\s+d.oreilles|pendientes|orecchini|naušnic\w*|kolczyk\w*)\b", _I)
RING = re.compile(r"\b(rings?|ringe?|bague|anillo|anello|prsten\w*|pierścion\w*)\b(?!\s*-?(binder|bound|box|light))", _I)
NECK = re.compile(r"\b(necklaces?|chokers?|pendants?|anhänger|halskette\w*|kette|chains?|collier|colgante|ciondolo|ogrlic\w*|naszyjnik\w*|charms?|bezel|frame)\b", _I)
BRACELET = re.compile(r"\b(bracelets?|wrist\s+cuffs?|cuffs?|armband\w*|armreif\w*|bangles?|anklets?|bransoletk\w*|narukvic\w*)\b", _I)
WATCH = re.compile(r"\b(watch|watches|wristwatch|uhr|armbanduhr|montre|reloj|orologio|chronograph|dial|jaeger-?lecoultre|rolex|omega|patek|audemars|cartier|tissot|seiko|longines|breitling)\b", _I)
SPIRIT = re.compile(r"\b(whiske?y|bourbon|vodka|rum|gin|tequila|liqueur|likör|cocktail|beer|bier|wine|wein)\b", _I)
CRAFT = re.compile(r"\b(pigment|mica\s+powder|powder|paint|farbe|glitter|leaf\s+sheets?|blattgold|blattsilber|ink|thread|yarn|wire|filament|spray|pen|marker)\b", _I)
JSET = re.compile(r"\b(jewell?ery\s+sets?|schmuckset)\b", _I)
BELT = re.compile(r"\b(belts?|gürtel)\b", _I)
DECOR = re.compile(r"\b(mirror|spiegel|figurine|village|ornament|candle)\b", _I)
SMOKE = re.compile(r"\b(lighter|feuerzeug|grinder)\b", _I)
NOTBULLION_MISC = re.compile(r"\b(t-?shirts?|hoodie|poster|print|sticker|mug|chocolate|schokolade|game|book|replica|novelty|toy)\b", _I)
# a real bullion title names a weight, a fineness, or a known mint / refinery
MINT = re.compile(r"\b(pamp|valcambi|argor|heraeus|hafner|umicore|metalor|geiger|perth\s+mint|royal\s+mint|sunshine|germania\s+mint|nadir|asahi|sempsa|silvertowne|royal\s+canadian|rmc|rcm|perth|krugerrand|philharmoni\w*|britannia|libertad|maple\s+leaf|american\s+(eagle|buffalo)|kangaroo|kookaburra|sovereign|vreneli|lunar|poluga|sztabka|kovanica|feingold|feinsilber|barren)\b", _I)
PIPE = re.compile(r"\b(pipes?|pfeife|tobacco|tabak|paddy'?s\s+day|st\.?\s+paddy)\b", _I)

BULLION = 'jewelry/bullion'


def metal_of(t):
    """'silver' | 'gold' | 'parent' | '' (no metal word)."""
    fs, fg = bool(FINE_SILVER.search(t)), bool(FINE_GOLD.search(t))
    if fs and not fg:
        return 'silver'
    if fg and not fs:
        return 'gold'
    if fs and fg:
        return 'parent'
    u = PLATING.sub(' ', t)
    s = bool(SILVER.search(u) or SILVER_SYM.search(u))
    g = bool(GOLD.search(u) or GOLD_SYM.search(u))
    p = bool(PGM.search(u))
    n = s + g + p
    if n == 0:
        return ''
    if n > 1:
        return 'parent'
    return 'silver' if s else 'gold' if g else 'parent'


def _non_bullion(t):
    if SMOKE.search(t):
        return 'other'
    if DECOR.search(t):
        return 'home/decor/decor'
    if BELT.search(t):
        return 'fashion/accessories/belts'
    if JSET.search(t):
        return 'jewelry/jewelry'
    if WATCH.search(t):
        return 'jewelry/watches/wristwatches'
    if SPIRIT.search(t):
        return 'food/drinks/spirits'
    if EARRING.search(t):
        return 'jewelry/jewelry/earrings'
    if BRACELET.search(t):
        return 'jewelry/jewelry/bracelets'
    if NECK.search(t):
        return 'jewelry/jewelry/necklaces'
    if RING.search(t):
        return 'jewelry/jewelry/rings'
    if CRAFT.search(t) and not COIN.search(t):
        return 'media/crafts'
    if PIPE.search(t):
        return 'other'
    return None


def is_real_bullion(t):
    return bool(WEIGHT.search(t) or FINE_SILVER.search(t) or FINE_GOLD.search(t) or MINT.search(t) or re.search(r'\b(19|20)\d{2}\b', t))


def metal_guard(key, how, title):
    if not key:
        return key, how
    t = title or ''
    if key == BULLION or key.startswith(BULLION + '/'):
        nb = _non_bullion(t)
        if nb:
            return nb, 'r'
        m = metal_of(t)
        if m == 'silver':
            dest = BULLION + '/silver'
        elif m == 'gold':
            dest = BULLION + '/gold'
        elif m == 'parent':
            dest = BULLION
        else:
            dest = key
        if dest.startswith(BULLION) and not is_real_bullion(t):
            return 'other', 'o'
        return dest, how
    # bullion stuck in 'other' / tech nodes: weight + metal + coin/bar word, nothing jewelry/craft-like
    if key == 'other' or key.startswith('tech'):
        if WEIGHT.search(t) and COIN.search(t) and not _non_bullion(t) and not NOTBULLION_MISC.search(t) \
                and not re.search(r'\.(jpe?g|png|webp)\b|pagespeed', t, _I):
            m = metal_of(t)
            if m in ('silver', 'gold'):
                return BULLION + '/' + m, 'r'
            if m == 'parent':
                return BULLION, 'r'
    return key, how
