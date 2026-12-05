"""Post-classification guard (2026-12-05, the maintainer: slushy machines under Tools, e-liquids under Beauty).

Kitchen / food-service machines (slushy, granita, ice cream, soft-serve, juicers,
popcorn, cotton candy, waffle, ice makers, pizza ovens, meat grinders, dough mixers
and similar, including Croatian/Serbian aparat/stroj/sladoled/šećerna vata) that
landed in Tools, Beauty, bare Home, tableware, or Tech move to
home/kitchen/kitchen-appliances (coffee machines to coffee-machines).

Vape e-liquids, shortfills, nic salts, disposables and vape pens that leaked into
Beauty or Food (the shop taxonomy said supplements/drinks, so they missed the vape
exclusion) move to 'other'. There is no vape browse node; other shortfills are
already kept out of Beauty/Food. Reclassify only, never hides. Zero AI.
"""
import re

KA = 'home/kitchen/kitchen-appliances'
COFFEE = 'home/kitchen/coffee-machines'
_I = re.I

# ---- vape e-liquids / shortfills / disposables / vape pens
_VAPE = re.compile(
    r'\b(e-?liquids?|eliquids?|e-?juices?|short\s*fills?|shortfills?|'
    r'nic\s*salts?|nicotine\s+salts?|'
    r'disposable\s+vapes?|vape\s+(juice|kit|pens?|pods?|device|bar|co)\b|'
    r'pod\s+fills?|prefilled\s+e?liquids?|vuse\s+epod|'
    r'elfbars?|elf\s*liq|'
    r'dry\s+herb\s+vaporizers?|'
    r'thc\s+vape|yolo\s+vape\s+pen|'
    r'craft\s+shots?\b.{0,50}\bconcentrate|'
    r'charlie\s+noble|'
    r'seriously\s+slushy\s+short\s*fill)\b',
    _I)
# CPU coolers named CoreLiquid, and similar, are not e-liquid
_VAPE_NOT = re.compile(
    r'\b(coreliquid|core\s*liquid|aio\s+(cooler|cpu|hydro)|cpu\s+cooler|'
    r'waterkoeler|chłodzenie|radiator|heatsink|baseplate|copper\s+base)\b',
    _I)

_VAPE_FROM = (
    'beauty', 'food',
)

# ---- kitchen / food-service machines
# A machine cue (device, maker, oven, …) plus a food-machine type.
_MACHINE = re.compile(
    r'\b(makers?|machines?|eismaschine|eismaschinen|'
    r'aparat\w*|stroj\w*|mašin\w*|masina\w*|uređaj\w*|uredjaj\w*|'
    r'pekač\w*|peć\b|peći\b|pećnic\w*|oven|ovens|'
    r'sladoledark\w*|ledomat\w*|sokovnik\w*|popcornautomat\w*|'
    r'mijesilic\w*|mesoreznic\w*|punilic\w*|'
    r'kuhinjski\s+robot|küchenmaschine|food\s+processors?|'
    r'stand\s+mixers?|contact\s+grills?|sandwichmakers?|'
    r'press(?:es)?\b|rollers?|'
    r'cirkulator\w*|sous[-\s]?vide|'
    r'blender\w*|air\s*fryers?|toasters?|'
    r'extractors?|juicers?|'
    r'slush-?mašin\w*|slush-?masina\w*|slushi\b|'
    r'creami\b|freezewand|freeze\s*ease|cool\s+scoops|cool\s+combo)\b',
    _I)

_FOOD = re.compile(
    r'\b(slushy?|slushi|granit[aue]|sladoled\w*|ice[-\s]?cream|'
    r'soft[-\s]?(serve|ice|sladoled)|gelato|sorbet|'
    r'frozen\s+(yogurt|yoghurt|jogurt|drink|dessert)|desserts?|'
    r'juicer|entsafter|sokovnik|naranč\w*|citrus|oranges?|'
    r'sugar\s*cane|šećern\w*\s+trsk\w*|'
    r'popcorn|kokice|'
    r'cotton\s+candy|candy\s+floss|šećern\w*\s+vat\w*|šećern\w*\s+vun\w*|'
    r'waffles?|vafl[ae]\w*|palačink\w*|palacink\w*|pancakes?|crepes?|'
    r'dorayaki|dutch\s+(muffin|pancake)|'
    r'ice[-\s]?makers?|kockice\s+leda|aparat\s+za\s+led|stroj\s+za\s+(pahuljasti\s+|snježni\s+|kockice\s+)?led|'
    r'za\s+(pahuljasti\s+|snježni\s+|kockice\s+)?led\b|'
    r'snježn\w*|shaved\s+ice|snow\s+cones?|bingsu|struganje\s+leda|'
    r'brija[čc]\s+leda|snježne?\s+kugl\w*|ledene?\s+kugl\w*|'
    r'burgers?|pljeskavic\w*|'
    r'sandwich(?:es)?|sendvi[čc]\w*|panini|'
    r'hot[-\s]?dogs?|'
    r'donuts?|krafne|krofne|churros?|'
    r'air\s*fryers?|'
    r'pizzas?|'
    r'mljevenje\s+mesa|mlin\s+za\s+meso|meat\s+(grinder|mincer|slicer)|'
    r'meso\b|kobasic\w*|'
    r'tijesta|tjestenin\w*|dough|pasta|'
    r'kavu\b|espresso|coffee|'
    r'sous[-\s]?vide|'
    r'nutri(bullet|mix|press)|kitchenaid|'
    r'margaritas?|smoothie|milkshake|'
    r'crema\s+deluxe|granita\s+deluxe)\b',
    _I)

# One-word or brand forms that are already a food machine
_KNOWN = re.compile(
    r'\b(sladoledark\w*|ledomat\w*|popcornautomat\w*|sokovnik\w*|'
    r'slush-?(mašin\w*|masina\w*|machine|maker|aparat|stroj)|'
    r'ninja\s+creami|ninja\s+fs\d|ninja\s+slushi|'
    r'feelive\s+fsm\d|milex\s+granita|'
    r'snomaster\s+smic|cuisinart\s+ice|'
    r'nutribullet|kitchenaid|'
    r'kuhinjski\s+robot|küchenmaschine)\b',
    _I)

# Dedicated accessories for those machines (domes, Creami jars, Nutribullet cups)
_ACCESSORY = re.compile(
    r'\b('
    r'kupola\b.{0,60}\b(za\s+(aparat|stroj)\s+za\s+(šećern|slush|sladoled|kokice)|šećern\w*\s+vat)|'
    r'ice\s+cream\s+jars?\s+for\s+ninja|'
    r'spare\s+cups?\b.{0,40}\b(ice\s+cream|freezewand|cuisinart)|'
    r'nutribullet\b.{0,50}\b(replacement|travel)\s+(cup|blade|lid|handle)|'
    r'nutribullet\b.{0,40}\bcompleter\s+kit|'
    r'flip\s+cup\s+lid'
    r')\b',
    _I)

# Not a food machine: snacks, perfume, cameras, vapes, real tools, utensils, furniture
_NOT = re.compile(
    r'\b('
    r'eau\s+de|edp\b|parfum|perfume|lipstick|sanitizer|'
    r'fotoaparat|cameras?\b|digitalni\s+foto|'
    r'gummy|gummies|jelly\s+beans?|jelly\s+belly|chewy\s+candy|'
    r'protein\s+(bar|popcorn|bars)|'
    r'short\s*fills?|e-?liquids?|vape|vaporizers?|nic\s*salts?|'
    r'coreliquid|aio\s+(cooler|cpu|hydro)|cpu\s+cooler|'
    r'daska\b|pokrov\s+za\s+štednjak|'
    r'pint\s+holders?|squishy|bow\s+tie|wall\s+d[eé]cor|'
    r'zavarivanj\w*|welding|gravir\w*|bedž|bedževa|bedzeva|'
    r'oven\s+covers?|pizza\s+oven\s+cover|navlaka\s+za|'
    r'mystery\s+deal|iphones?|airpods?|'
    r'water\s+filters?|aqua\s*clean|'
    r'karaoke|fog\s+machine|smoke\s+and\s+fog|powerbank|starthil|'
    r'ice[-\s]?cream[-\s]?scoop|scoop\s+h/?house|'
    r'waffle\s+cones?|pretzel|'
    r'cotton\s+candy\s+(bag|bags|tub|belts?|peg|sour|pops?|treats?|jelly)|'
    r'headbands?|waffle\s+fabric|ruffle\s+footie|'
    r'grill\s+(pan|tools?|stol|table)|'
    r'papir\s+za\s+pečenje|'
    r'bubble\s+maker\s+bath|'
    r'seeds?\b|feminized|live\s+resin|'
    r'trading\s+cards?|holofoil|booster'
    r')\b',
    _I)

_COFFEE = re.compile(
    r'\b(filter\s+kavu|aparat\s+za\s+(filter\s+)?kavu|aparat\s+za\s+espresso|'
    r'stroj\s+za\s+kavu|espresso\s+aparat|'
    r'coffee\s+(machine|maker|press)|espresso.{0,20}(machine|maker|aparat)|'
    r'kavomat|kavos?\s+aparat|capsule\s+coffee\s+machine)\b',
    _I)
_COFFEE_NOT = re.compile(
    r'\b(slush|granit|sladoled|ice[-\s]?cream|soft[-\s]?serve|ledene?\s+napit)\b',
    _I)

# Nodes we will move a kitchen machine OUT of (wrong place). Leave correct kitchen /
# appliance / grill nodes alone.
def _kitchen_from(key):
    if not key:
        return False
    if key == KA or key == COFFEE or key.startswith(KA) or key.startswith(COFFEE):
        return False
    if key.startswith('home/appliances'):
        return False
    if key.startswith('home/garden/grills'):
        return False
    if key == 'home/tools' or key.startswith('home/tools/'):
        return True
    if key == 'beauty' or key.startswith('beauty/'):
        return True
    if key == 'home' or key == 'home/kitchen' or key.startswith('home/kitchen/'):
        return True
    if key == 'tech' or key.startswith('tech/'):
        return True
    if key == 'other':
        return True
    if key == 'food' or key.startswith('food/'):
        # juicers miscategorised as soft drinks, not snack popcorn
        return True
    return False


def _is_vape(t):
    return bool(_VAPE.search(t) and not _VAPE_NOT.search(t))


def _is_kitchen_machine(t):
    if _NOT.search(t):
        return False
    if _ACCESSORY.search(t) or _KNOWN.search(t):
        return True
    return bool(_MACHINE.search(t) and _FOOD.search(t))


def _vape_from(key):
    if not key:
        return False
    return any(key == p or key.startswith(p + '/') for p in _VAPE_FROM)


def kitchen_guard(key, how, title):
    if not key:
        return key, how
    t = title or ''
    if _is_vape(t) and _vape_from(key):
        return 'other', 'o'
    if _is_kitchen_machine(t) and _kitchen_from(key):
        if _COFFEE.search(t) and not _COFFEE_NOT.search(t):
            return COFFEE, 'r'
        return KA, 'r'
    return key, how
