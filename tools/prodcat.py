#!/usr/bin/env python3
"""Product categories: a small hierarchical taxonomy + rules.
classify(title, shop_type, shop_tags) -> node id like 'food/meat' (or '').
Signals, strongest first: the shop's own product_type, the title, the shop's own categories/tags; then (in build_index)
the shop's dominant category as a fallback for items nothing matched.
BROAD maps search words (incl. plurals / other languages) to taxonomy nodes, with a weight per node."""
import re, unicodedata

NODES = {
 'food': 'Food & Drink', 'food/meat': 'Meat & Seafood', 'food/coffee': 'Coffee & Tea', 'food/sweets': 'Chocolate & Sweets',
 'food/honey': 'Honey & Spreads', 'food/snacks': 'Snacks', 'food/pantry': 'Pantry & Groceries', 'food/produce': 'Fruit & Veg',
 'food/drinks': 'Soft Drinks', 'food/alcohol': 'Alcohol', 'food/alcohol/wine': 'Wine', 'food/alcohol/beer': 'Beer & Cider',
 'food/alcohol/spirits': 'Spirits',
 'electronics': 'Electronics', 'electronics/phones': 'Phones', 'electronics/computers': 'Computers & Laptops',
 'electronics/tablets': 'Tablets', 'electronics/audio': 'Audio', 'electronics/wearables': 'Smartwatches & Wearables',
 'electronics/gaming': 'Gaming', 'electronics/cameras': 'Cameras & Drones', 'electronics/bitcoin': 'Bitcoin Hardware',
 'electronics/accessories': 'Tech Accessories', 'electronics/smarthome': 'Smart Home & Networking', 'electronics/components': 'Components',
 'fashion': 'Clothing & Fashion', 'fashion/clothing': 'Clothing', 'fashion/shoes': 'Shoes', 'fashion/accessories': 'Bags & Accessories',
 'fashion/jewelry': 'Jewelry', 'fashion/watches': 'Watches',
 'beauty': 'Beauty & Personal Care', 'beauty/skincare': 'Skincare', 'beauty/makeup': 'Makeup', 'beauty/fragrance': 'Fragrance',
 'beauty/hair': 'Hair & Shaving', 'beauty/bath': 'Soap & Bath',
 'health': 'Health & Supplements', 'health/supplements': 'Supplements', 'health/cbd': 'CBD & Hemp', 'health/medical': 'Health Care',
 'vape': 'Vape & Smoking',
 'home': 'Home & Garden', 'home/kitchen': 'Kitchen & Dining', 'home/furniture': 'Furniture & Bedding', 'home/decor': 'Decor & Candles',
 'home/garden': 'Garden', 'home/cleaning': 'Cleaning', 'home/energy': 'Solar & Power',
 'toys': 'Toys & Games', 'books': 'Books & Media', 'art': 'Art & Prints', 'gifts': 'Gifts & Merch', 'gifts/party': 'Party & Balloons',
 'sports': 'Sports & Outdoor', 'sports/fitness': 'Fitness', 'sports/outdoor': 'Camping & Outdoor', 'sports/cycling': 'Cycling',
 'sports/team': 'Team Sports & Fan Gear',
 'pets': 'Pets', 'baby': 'Baby & Kids', 'tools': 'Tools & Workshop', 'auto': 'Auto & Moto', 'travel': 'Travel & Stays',
 'services': 'Services & Digital', 'adult': 'Adult', 'office': 'Office & Stationery',
}

# Strong adult-product words only (word-boundary after norm). Bare sex/sexy/erotic/lingerie/
# fetish/lubricant/lube/kink/adult are omitted: they hit Sex Pistols merch, "sexy dress",
# "uni-sex", "Tourbillon Erotic", chain lubricant, and young-adult books.
# Lingerie and sexy wear from a dedicated erotic shop are filed via is_adult_shop(), not these words.
ADULT_WORDS = (
    'sex-toy sex-toys sextoy sextoys sex-doll sex-dolls sexdoll sexdolls '
    'love-doll love-dolls lovedoll lovedolls tpe-doll tpe-dolls onahole onaholes '
    'fleshlight fleshlights stroker strokers dildo dildos godemichet '
    'vibrator vibrators vibratore vibratori vibrateur vibromasseur vibrador vibradores wibrator '
    'butt-plug butt-plugs anal-plug anal-plugs anal-bead anal-beads anal-toy anal-toys '
    'anal-snake analplug plug-anale tappo-anale dilatatore-anale plug-anal '
    'cock-ring cock-rings cockring cockrings c-ring penis-ring penis-rings '
    'anello-per-pene penisring anneau-penien anillo-peniano '
    'masturbate masturbation masturbator masturbators masturbatore masturbatori masturbateur '
    'bdsm strap-on strap-ons strapon '
    'condom condoms preservativo preservativi preservatif preservatifs '
    'kondom kondome condon condones camisinha camisinhas condoom condooms prezerwatywa '
    'nipple-clamp nipple-clamps chastity-cage cock-cage penis-cage penis-pump penis-pumps '
    'penis-sleeve penis-sleeves penis-enhancer penis-sheath cock-lock gabbia-per-pene '
    'clitoral clitoris prostate-massager prostate-toy '
    'personal-lubricant intimate-lubricant sex-lubricant anal-lubricant anal-lube sex-lube '
    'gleitgel sexspielzeug liebespuppe keuschheitskafig jouet-sexuel jouets-sexuels '
    'poupee-sexuelle juguete-sexual juguetes-sexuales muneca-sexual brinquedo-sexual '
    'boneca-sexual seksspeeltje sekstoy seksdoll sexleksak sexdocka analplugg '
    'lubrificante-anale stimolante adult-dvd adult-dvds porn-dvd porn-dvds '
    'vaginal-toy anale anal-pump anal-dilator anal-trainer anal-wand anal-sex'
)

# (node, words). Order = priority when a title matches several ("coffee mug" -> kitchen, "dog food" -> pets, "honey soap" -> soap).
RULES = [
 ('art', 'pet-canvas canvas-art stretched-canvas printable-art printable portrait portraits portait poster posters art-print art-prints fine-art-print canvas-print giclee lithograph painting paintings oil-painting acrylic-painting watercolor watercolour artwork artworks pop-art wall-art framed-print original-painting'),
 ('gifts/party', 'balloon balloons ballon ballons figurenballon folienballon luftballon luftballons foil-balloon party-supplies confetti'),
 ('toys', 'funko funko-pop pop-vinyl'),
 ('books', 'tarot tarot-deck oracle-cards oracle-deck'),
 ('adult', ADULT_WORDS),
 ('pets', 'dog dogs puppy puppies cats kitten cat-food cat-toy cat-litter cat-tree litter pet pet-food pet-bed pet-toy pets leash dog-collar dog-harness catnip kibble aquarium hamster birdseed equestrian treats-for-dogs enrichment-toy rubber-enrichment kong-extreme catit nina-ottosson slow-feeder pet-feeder hundefutter katzenfutter'),
 ('baby', 'baby babies infant newborn toddler diaper diapers nappy nappies stroller pacifier onesie teether bebe'),
 ('health/cbd', 'cbd hemp thc cannabis cannabidiol delta-8 kratom kava'),
 ('vape', 'vape vapes vaping e-liquid eliquid disposable pod pods nicotine cigar cigars cigarette tobacco hookah shisha juul elfbar geek-bar'),
 ('health/supplements', 'peptide peptides sarms sarm mg-tablets supplement supplements vitamin vitamins capsule capsules softgels protein whey creatine collagen magnesium omega-3 omega probiotic probiotics colostrum nootropic adaptogen electrolyte electrolytes multivitamin ashwagandha zinc tablets-supplement organ-complex desiccated'),
 ('health/medical', 'first-aid thermometer bandage test-kit medical pharmacy'),
 ('beauty/bath', 'shower-gel gel tusiranje soap soaps jabon jabones savon seife sapone tval saippua bath body-wash shower-gel bath-bomb bodywash'),
 ('beauty/fragrance', 'perfume perfumes fragrance cologne eau-de-parfum parfum attar'),
 ('beauty/makeup', 'makeup lipstick mascara eyeliner foundation-makeup concealer blush nail-polish cosmetics'),
 ('beauty/hair', 'shampoo conditioner hair beard razor razors shaving shave aftershave pomade'),
 ('beauty/skincare', 'creme tallow-creme whipped-tallow carrier-oil essential-oil essential-oils argan aromatherapy face-oil body-oil skincare skin-care cream creams serum moisturizer moisturiser balm lotion face-mask sunscreen tallow-balm lip-balm cleanser toner deodorant body-butter'),
 ('books', 'tarot oracle-cards book books ebook e-book paperback hardcover novel audiobook magazine comic comics vinyl lp-record dvd buch livre libro'),
 ('art', 'art artwork print prints poster posters canvas-print painting paintings illustration sculpture lithograph giclee'),
 ('toys', 'toy toys lego puzzle puzzles board-game boardgame card-game plush doll dolls action-figure figurine rc-car model-kit playing-cards chess jigsaw spielzeug jouet juguete'),
 ('fashion/jewelry', 'jewelry jewellery ring rings necklace necklaces bracelet bracelets earring earrings pendant pendants brooch anklet cufflinks schmuck bijoux joyas'),
 ('fashion/watches', 'watch watches wristwatch chronograph uhr montre reloj'),
 ('electronics/bitcoin', 'hardware-wallet trezor ledger coldcard bitbox bitbox02 jade seedsigner keystone passport-wallet bitaxe miner miners asic antminer whatsminer hashrate mining-rig nerdminer seed-plate seedplate cryptosteel steel-backup'),
 ('electronics/phones', 'iphone smartphone smartphones phone phones galaxy pixel android mobile-phone handy celular'),
 ('electronics/tablets', 'ipad tablet tablets e-reader kindle'),
 ('electronics/computers', 'laptop laptops macbook notebook-pc chromebook thinkpad desktop-pc pc gaming-pc computer computers imac mac-mini monitor monitors ssd hdd gpu graphics-card motherboard cpu processor ram nas keyboard mouse controller-card raid-controller raid-card hba'),
 ('electronics/audio', 'headphones headphone earbuds earphones airpods speaker speakers amplifier dac hifi microphone soundbar turntable iem iems'),
 ('electronics/wearables', 'smartwatch smartwatches apple-watch garmin fitbit fitness-tracker smart-ring'),
 ('electronics/gaming', 'console playstation ps4 ps5 xbox nintendo switch-console steam-deck game-controller gaming-controller wireless-controller controller-for-ps5 dualsense dualshock joy-con gamepad video-game videogame'),
 ('electronics/cameras', 'camera cameras lens lenses drone drones gopro dashcam webcam camcorder'),
 ('electronics/smarthome', 'network-controller router wifi mesh smart-plug smart-lock smart-home access-point modem esim-router'),
 ('electronics/components', 'arduino raspberry-pi sensor microcontroller pcb soldering'),
 ('tools', 'tool tools drill saw wrench screwdriver hammer multitool pliers sander toolbox workbench 3d-printer filament laser-engraver'),
 ('auto', 'car cars automotive motorcycle moto tire tires tyre tyres car-parts brake brakes exhaust atv auto-parts'),
 ('home/kitchen', 'coffee-server crate skewers wood-chips smoking-chips smoking-wood pellets grill grills bbq-grill charcoal smoker filter filters coffee-filters pitcher coffee-press french-press brewer espresso-machine coffee-machine pasteurizer cold-room pasteurization kitchen cookware pan pans pot pots skillet knife knives cutting-board mug mugs cup cups tumbler tumblers kettle grinder coffee-maker espresso-machine utensils plate plates bowl bowls apron blender wine-glass glassware bottle water-bottle flask thermos'),
 ('fashion/shoes', 'shoes shoe sneakers sneaker trainers boots boot sandals slippers loafers heels footwear schuhe chaussures zapatos'),
 ('fashion/clothing', 'herensokken sokken calcetines chaussettes socken shirt shirts t-shirt t-shirts tee tees tshirt hoodie hoodies sweatshirt jacket jackets coat coats pants trousers jeans shorts dress dresses skirt sweater jumper cardigan leggings blouse polo vest socks sock underwear boxers bra swimwear pajamas apparel clothing jersey crewneck'),
 ('fashion/accessories', 'bag bags backpack backpacks wallet wallets belt belts scarf gloves sunglasses tie handbag purse tote hat hats cap caps beanie beanies snapback snapbacks 9forty 9fifty 59fifty 39thirty trucker-hat bucket-hat fitted-cap'),
 ('food/alcohol/wine', 'wine wines vino wein vin champagne prosecco cava rose-wine red-wine white-wine merlot cabernet pinot chardonnay riesling malbec rioja'),
 ('food/alcohol/beer', 'beer beers ale lager ipa stout porter cider mead bier cerveza'),
 ('food/alcohol/spirits', 'whisky whiskey bourbon scotch rum gin vodka tequila mezcal brandy cognac liqueur sake spirits absinthe moonshine'),
 ('food/coffee', 'coffee coffees espresso arabica cold-brew decaf tea teas matcha chai yerba kaffee cafe kaffe kahvi koffie cacao-tea'),
 ('food/sweets', 'chocolate chocolates cacao cocoa candy candies sweets truffles fudge toffee caramel marshmallow licorice schokolade chocolat praline pralines bonbon dragees gummies'),
 ('food/honey', 'jelly jellies honey manuka jam jams preserves marmalade peanut-butter nut-butter almond-butter syrup maple-syrup honig miel'),
 ('food/meat', 'beef steak steaks ribeye rib-eye sirloin brisket wagyu bison pork bacon lamb chicken poultry sausage sausages jerky biltong salami ham venison turkey seafood fish salmon tuna shrimp prawns crab lobster oysters picanha tenderloin filet-mignon tomahawk ground-beef burger burgers ribs meat meats fleisch viande carne kott liha elk duck organ-meat'),
 ('food/snacks', 'snack snacks chips crisps nuts almonds cashews pistachios popcorn crackers cookies biscuits pretzels trail-mix dried-fruit granola-bar protein-bar energy-bar'),
 ('food/drinks', 'juice juices soda sodas kombucha sparkling-water lemonade energy-drink drink-mix soft-drink smoothie mineral-water'),
 ('food/produce', 'vegetables veggies fruit fruits produce mushrooms microgreens apples potatoes'),
 ('food/pantry', 'olive-oil oil vinegar spice spices seasoning seasonings salt sauce sauces hot-sauce pasta rice flour grains cereal granola oats butter ghee tallow lard cheese dairy milk eggs bread sourdough baking sugar superfood flakes soup broth bone-broth groceries grocery'),
 ('home/furniture', 'chair chairs table tables desk desks sofa couch bed beds mattress shelf shelves cabinet furniture lamp lamps rug rugs pillow pillows blanket blankets duvet bedding sheets towel towels curtains'),
 ('home/decor', 'decor candle candles vase frame frames wall-decor ornament ornaments diffuser incense'),
 ('home/garden', 'shrub shrubs arbusto plant tree trees bush garden gardening seeds plants planter soil fertilizer hose lawn greenhouse'),
 ('home/cleaning', 'dishwasher dishwasher-tablets dishwasher-tabs cleaning detergent laundry cleaner dish-soap'),
 ('home/energy', 'solar solar-panel generator inverter power-station charge-controller mppt'),
 ('sports/cycling', 'bike bikes bicycle bicycles cycling e-bike ebike'),
 ('sports/outdoor', 'camping tent tents hiking fishing hunting outdoor outdoors sleeping-bag flashlight torch knife-outdoor paracord survival'),
 ('sports/fitness', 'smith-machine power-rack squat-rack rowing-machine rower elliptical cable-machine leg-press shoulder-press bench-press fitness gym yoga dumbbell dumbbells kettlebell barbell weights resistance-band treadmill workout'),
 ('sports/team', 'football soccer rugby basketball baseball hockey tennis golf scarf-club'),
 ('travel', 'hotel hotels hostel villa resort accommodation flight flights luggage suitcase'),
 ('services', 'account accounts top-up vps hosting vpn domain domains software license licence subscription course courses consulting consultation membership webhosting dedicated-server'),
 ('office', 'pen pens pencil pencils stationery planner journal notebook-paper envelope sticker stickers notepad'),
 ('gifts', 'magnet magnets fridge-magnets greeting-card greeting-cards gift gifts gift-box gift-set hamper hampers merch merchandise keychain keyring'),
]

def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()

_RX = []
N_PRIORITY = [n for n, _ in RULES].index('fashion/jewelry')
for node, words in RULES:
    alts = sorted({norm(w.replace('-', ' ')) for w in words.split()}, key=len, reverse=True)
    _RX.append((node, re.compile(r'\b(?:' + '|'.join(re.escape(a) for a in alts if a) + r')\b')))

_MG = re.compile(r'\b\d+(?:[.,]\d+)?\s?(?:mg|mcg|iu)\b')
# phrases where an animal/food word is not the product ("Kettle Fish", "crab apple jelly", "dog tag", PET plastic)
_NEUTRAL = re.compile(r'\b(?:fish pro|fish shop|duck bill|plate loaded|a frame|charcoal (?:black|grey|gray)|(?:yellow|red|black) honey(?= process| processed| lot|$)|honey process(?:ed)?|crab shack|crabby|screen crab|crab apple|dog tags?|hot dogs?|year of the \w+|parrot green|pale white horse|horse ?power|bullpadel pet)\b')
_PET_PLASTIC = re.compile(r'(?<![A-Za-z])PET(?![A-Za-z])')
def match_i(text):
    """-> (rule priority, node); (999, '') when nothing matches."""
    text = _PET_PLASTIC.sub(' ', text or '')
    t = ' ' + _NEUTRAL.sub(' ', norm(text)) + ' '
    if not t.strip(): return 999, ''
    if _MG.search(t): return -1, 'health/supplements'      # "BAM15 70mg Tablets" is not a tablet computer
    best = None   # (-end position, -length, k)
    prio = None
    for k, (node, rx) in enumerate(_RX):
        ms = list(rx.finditer(t))
        if not ms: continue
        if k < N_PRIORITY:                           # pets, baby, health, beauty, books, art, toys win outright...
            if prio is None: prio = (k, node)
            continue
        m = ms[-1]; key = (-m.end(), -(m.end() - m.start()), k)
        if best is None or key < best[0]: best = (key, k, node)
    if prio and prio[1] == 'adult' and _ADULT_SKIP.search(t):
        prio = None
    if prio:
        # ...except a pet/baby word on a mug, sweatshirt, necklace, sticker or print ("Custom Pet Sketch Mug")
        if prio[1] in ('pets', 'baby') and best and (best[2].split('/')[0] in ('art', 'gifts', 'office') or
                best[2] in ('fashion/clothing', 'fashion/jewelry') or _MUG.search(t)):
            return best[1], ('home/kitchen' if _MUG.search(t) and best[2] == 'home/kitchen' else best[2])
        return prio
    # otherwise the right-most keyword is usually the product itself: "Coffee Mug" -> mug, "Milk Chocolate" -> chocolate
    if best and best[2] == 'adult' and _ADULT_SKIP.search(t):
        return 999, ''
    return (best[1], best[2]) if best else (999, '')
_MUG = re.compile(r'\bmugs?\b')
def match(text): return match_i(text)[1]

def strip_name(title, shop):
    """Drop the shop's own name words from a title ("Toth Lamb" the artists, "Onyx Cat Pottery", "Nastila Balloons" stays
    because the title says balloon itself): only words that are not the whole title."""
    ws = [w for w in norm(shop).split() if len(w) > 2]
    if not ws: return title
    t = norm(title)
    for w in ws: t = re.sub(r'\b' + re.escape(w) + r'\b', ' ', t)
    return t

def classify_src(title, ptype='', tags='', adult_shop=False):
    """-> (node, source) with source 0 = the title, 1 = the shop's own product type / categories / tags; ('', -1) if none.
    Title and product type both count; when they disagree the higher-priority rule wins ("Beef Organs" typed
    "Supplements" -> supplements; "Rhubarb & Apple Gin" -> spirits).
    adult_shop=True files every item at a dedicated erotic shop under Adult (source 1)."""
    if adult_shop:
        return 'adult', 1
    a = match_i(title); b = match_i(ptype)
    # A t-shirt or print that happens to mention an adult word stays merch, not Adult
    # ("Vestal Masturbation Long Sleeve T-Shirt"). Real toys at ordinary shops still match.
    if a[1] == 'adult':
        f = format_node(title)
        if f in ('fashion/clothing', 'gifts', 'art'):
            a = (a[0], f)
    # the title wins unless the product type is a stronger kind ("Beef Organs" typed Supplements); between two ordinary
    # kinds the title is more specific ("Smith Machine" typed "Plate-Loaded Machine")
    if a[1] and (not b[1] or a[0] <= b[0] or (a[0] >= N_PRIORITY and b[0] >= N_PRIORITY)): return a[1], 0
    if b[1]: return b[1], 1
    c = match(tags)
    return (c, 1) if c else ('', -1)
def classify(title, ptype='', tags='', adult_shop=False): return classify_src(title, ptype, tags, adult_shop)[0]

# search word -> [(node, weight)]. A node covers its children. Plural/other-language forms listed explicitly.
_B = [
 ('food foods groceries grocery eat eating essen lebensmittel nourriture comida alimentos ruoka mat cibo voedsel delicatessen deli gourmet',
  [('food', 1.0), ('food/alcohol', 0.55), ('food/drinks', 0.75)]),
 ('meat meats fleisch viande carne butcher', [('food/meat', 1.0)]),
 ('steak steaks beef', [('food/meat', 0.9)]),
 ('seafood fish', [('food/meat', 0.8)]),
 ('drinks drink beverages beverage getranke boissons bebidas dryck juoma', [('food/drinks', 1.0), ('food/alcohol', 0.9), ('food/coffee', 0.8)]),
 ('alcohol booze liquor spirits alkohol alcool', [('food/alcohol', 1.0)]),
 ('wine wines vino wein vin', [('food/alcohol/wine', 1.0)]),
 ('beer beers bier cerveza', [('food/alcohol/beer', 1.0)]),
 ('coffee kaffee cafe kaffe koffie kahvi tea', [('food/coffee', 1.0)]),
 ('snacks snack', [('food/snacks', 1.0), ('food/sweets', 0.8)]),
 ('chocolate chocolates schokolade chocolat sweets candy', [('food/sweets', 1.0)]),
 ('honey honig miel', [('food/honey', 1.0)]),
 ('electronics electronic tech technology gadgets gadget devices elektronik electronique electronica elektroniikka',
  [('electronics', 1.0), ('electronics/accessories', 0.6), ('electronics/components', 0.7)]),
 ('computers computer pc pcs laptops laptop notebooks', [('electronics/computers', 1.0)]),
 ('phones phone smartphones smartphone mobiles handys', [('electronics/phones', 1.0)]),
 ('tablets tablet', [('electronics/tablets', 1.0)]),
 ('audio headphones', [('electronics/audio', 1.0)]),
 ('gaming', [('electronics/gaming', 1.0)]),
 ('clothes clothing apparel fashion garments kleidung vetements ropa roupas klader vaatteet wear',
  [('fashion/clothing', 1.0), ('fashion/shoes', 0.85), ('fashion/accessories', 0.75)]),
 ('shoes shoe sneakers footwear boots schuhe chaussures zapatos', [('fashion/shoes', 1.0)]),
 ('jewelry jewellery jewels schmuck bijoux joyas', [('fashion/jewelry', 1.0)]),
 ('watch watches uhren montres relojes', [('fashion/watches', 1.0), ('electronics/wearables', 0.85)]),
 ('beauty cosmetics makeup', [('beauty', 1.0)]),
 ('skincare', [('beauty/skincare', 1.0)]),
 ('health wellness', [('health', 1.0), ('beauty', 0.5)]),
 ('supplements supplement vitamins', [('health/supplements', 1.0)]),
 ('home house household homeware homewares', [('home', 1.0)]),
 ('kitchen', [('home/kitchen', 1.0)]),
 ('furniture', [('home/furniture', 1.0)]),
 ('garden', [('home/garden', 1.0)]),
 ('toys toy spielzeug jouets juguetes', [('toys', 1.0)]),
 ('games', [('toys', 1.0), ('electronics/gaming', 0.85)]),
 ('books book buecher livres libros', [('books', 1.0)]),
 ('sports sport', [('sports', 1.0)]),
 ('fitness gym', [('sports/fitness', 1.0)]),
 ('outdoor outdoors camping hiking', [('sports/outdoor', 1.0)]),
 ('pets pet', [('pets', 1.0)]),
 ('baby babies kids children', [('baby', 1.0), ('toys', 0.7)]),
 ('art artwork prints paintings kunst', [('art', 1.0)]),
 ('gifts gift presents geschenke cadeaux regalos', [('gifts', 1.0)]),
 ('tools tool werkzeug outils herramientas', [('tools', 1.0)]),
 ('auto car cars automotive motorcycle', [('auto', 1.0)]),
 ('travel hotels hotel stays flights accommodation', [('travel', 1.0)]),
 ('services service hosting vps vpn software', [('services', 1.0)]),
 ('office stationery', [('office', 1.0)]),
 ('vape vapes vaping', [('vape', 1.0)]),
 ('cbd', [('health/cbd', 1.0)]),
 ('adult erotic erotica sextoy sextoys dildo dildos vibrator vibrators bdsm',
  [('adult', 1.0)]),
]
# purely generic words: they name a part of the shop, not a product, so category matches mix with title matches
GENERIC = set('''food foods groceries grocery eat eating essen lebensmittel nourriture comida alimentos ruoka mat cibo voedsel delicatessen deli gourmet
drinks drink beverages beverage getranke boissons bebidas dryck juoma alcohol booze liquor alkohol alcool
electronics electronic tech technology gadgets gadget devices elektronik electronique electronica elektroniikka
clothes clothing apparel fashion garments kleidung vetements ropa roupas klader vaatteet wear
beauty cosmetics health wellness home house household homeware homewares toys toy spielzeug jouets juguetes games
sports sport outdoor outdoors pets pet baby babies kids children art artwork gifts gift presents geschenke cadeaux regalos
tools tool werkzeug outils herramientas auto automotive travel stays services service office stationery'''.split())
BROAD = {}
for words, nodes in _B:
    for w in words.split(): BROAD.setdefault(w, nodes)

# Broad browsing ("food", "electronics"): which sub-categories lead and in what order (rotation in the search engine),
# and how many of the first round's slots the lead group gets. Groups = the first two levels of the taxonomy.
_LEAD = [
 ('food foods groceries grocery eat eating essen lebensmittel nourriture comida alimentos ruoka mat cibo voedsel delicatessen deli gourmet',
  [('food/meat', 3), ('food/coffee', 1), ('food/sweets', 1), ('food/honey', 1), ('food/snacks', 1), ('food/pantry', 1),
   ('food/produce', 1), ('food/drinks', 1), ('food/alcohol', 1)]),
 ('drinks drink beverages beverage getranke boissons bebidas dryck juoma',
  [('food/drinks', 1), ('food/alcohol', 1), ('food/coffee', 1)]),
 ('electronics electronic tech technology gadgets gadget devices elektronik electronique electronica elektroniikka',
  [('electronics/phones', 1), ('electronics/computers', 1), ('electronics/audio', 1), ('electronics/tablets', 1),
   ('electronics/wearables', 1), ('electronics/cameras', 1), ('electronics/gaming', 1), ('electronics/bitcoin', 1),
   ('electronics/smarthome', 1), ('electronics/components', 1)]),
 ('clothes clothing apparel fashion garments kleidung vetements ropa roupas klader vaatteet wear',
  [('fashion/clothing', 2), ('fashion/shoes', 1), ('fashion/accessories', 1)]),
]
LEAD = {}
for words, groups in _LEAD:
    for w in words.split(): LEAD[w] = groups
# the item that best stands for a sub-category when browsing broadly: a steak for meat, coffee itself for coffee & tea
HERO = {
 'food/meat': 'steak steaks ribeye striploin strip sirloin filet mignon tenderloin tomahawk porterhouse picanha york',
 'food/coffee': 'coffee beans roast',
}

_FORMAT = [('art', re.compile(r'\b(?:print|prints|poster|posters|canvas|artwork|artworks|painting|paintings|portrait|lithograph|giclee)\b')),
           ('fashion/clothing', re.compile(r'\b(?:t ?shirts?|tees?|hoodies?|sweatshirts?|crewnecks?|jerseys?|apparel|polo)\b')),
           ('fashion/accessories', re.compile(r'\b(?:caps?|hats?|snapbacks?|beanies?|tote)\b')),
           ('gifts', re.compile(r'\b(?:merch|merchandise|stickers?|keychains?|patch|patches|pins?|magnets?)\b')),
           ('home/kitchen', re.compile(r'\b(?:mugs?|tumblers?)\b'))]
def format_node(title):
    """A node when the title says what kind of thing it is (print, poster, t-shirt, cap, sticker, mug) - used so a shop's
    main category ("coffee") is never guessed for its posters and t-shirts."""
    t = norm(title)
    for n, rx in _FORMAT:
        if rx.search(t): return n
    return ''

# --- Adult shop flag (rule-based, zero AI). Dedicated erotic shops: every product is Adult. ---
import urllib.parse

# Hosts of shops whose catalogue is adult, even when the "sells" line is vague (Desiree.io).
ADULT_HOSTS = {
    'peachlip.com', 'siliconwives.com', 'lingerieharnessboutique.com',
    'sissylover.com', 'desiree.io',
}
# Name / sells / tags / description: dedicated shop, not a clothing shop that mentions "lingerie".
_ADULT_SHOP = re.compile(
    r'\b(sex dolls?|sex toys?|sextoys?|adult toys?|adult (?:store|shop|products?)|'
    r'sex ?shops?|erotic(?:a)? shops?|love dolls?|lovedolls?|'
    r'silicone and tpe|tpe sex|feminization|sexual wellness|'
    r'fetish (?:wear|shop|boutique)|bdsm shop|sexspielzeug|'
    r'juguetes? sexual(?:es)?|seksspeeltje|sexleksak)\b'
)
# Share of a shop\'s own titles that match the adult title rule.
_ADULT_TITLE_RX = None

def _adult_title_rx():
    global _ADULT_TITLE_RX
    if _ADULT_TITLE_RX is None:
        alts = sorted({norm(w.replace('-', ' ')) for w in ADULT_WORDS.split()}, key=len, reverse=True)
        _ADULT_TITLE_RX = re.compile(r'\b(?:' + '|'.join(re.escape(a) for a in alts if a) + r')\b')
    return _ADULT_TITLE_RX

# Title contexts where an adult keyword is something else (concrete vibrators, pinpointers).
_ADULT_SKIP = re.compile(
    r'\b(?:unisex|uni sex|single sex|sex pistols|cigarettes after sex|'
    r'concrete|beton\w*|pinpointer|vibrator unit|vibrator motor|'
    r'wibrator do|packing vibrator|silo vibrator|the vibrators)\b'
)

def adult_title(title):
    """True when the title itself is an adult product (no shop context)."""
    t = norm(title)
    return bool(t and _adult_title_rx().search(t) and not _ADULT_SKIP.search(t))

def _host(url):
    if not url: return ''
    try:
        h = urllib.parse.urlparse(url if '://' in url else 'https://' + url).hostname or ''
    except Exception:
        h = ''
    return h.lower()[4:] if h.lower().startswith('www.') else h.lower()

def is_adult_shop(name='', sells='', tags=None, description='', website='', category='', titles=None):
    """Dedicated erotic shop? Category 'Adult', a known host, shop-text cues, or a catalogue
    that is mostly adult products (at least 15 hits and 25% of titles)."""
    if (category or '').strip().lower() == 'adult':
        return True
    if _host(website) in ADULT_HOSTS:
        return True
    # Auto-generated shop tags are too noisy (Sun Transmissions was tagged
    # "sexual wellness & adult toys"). Use the shop's own name, sells, description.
    hay = norm(' '.join(x for x in (name, sells, description) if x))
    if hay and _ADULT_SHOP.search(hay):
        return True
    if titles:
        n = 0
        hits = 0
        for t in titles:
            if not t: continue
            n += 1
            if adult_title(t): hits += 1
        if n >= 15 and hits >= 15 and hits / n >= 0.25:
            return True
    return False
