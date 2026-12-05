#!/usr/bin/env python3
"""Grade product-search top-10s (zero AI, regex judges per query).
usage: search_grade_r2.py before.json:TRAIL after.json:TRAIL [more.json:TRAIL]  -> table + per-query junk list
TRAIL = number of ' | ' fields after the title (live fetch = 3, local harness = 2)."""
import json, re, sys
HW = r"(hardware wallet|trezor|coldcard|ledger (nano|stax|flex|hw)|nano (x|s)\b|bitbox|blockstream jade|jade (plus|classic)|seedsigner|passport (prime|core|batch|–|-)|foundation passport|keystone|keepkey|satochip|satodime|tapsigner|onekey|ngrave|ellipal|safepal|krux|specter|cypherock|signing device|kasse|cold ?wallet|portal wallet)"
HW_NEG = r"(\bcase\b|hardcase|\bpod\b|sleeve|pouch|cable|skin|protector|\bhdd\b|my passport|honda|nike|leather|battery|tin\b|\bstand\b)"
LAP = r"(laptop|notebook|macbook|thinkpad|chromebook|zenbook|vivobook|ideapad|elitebook|probook|starbook|starfighter|ultrabook|xps 1)"
LAP_NEG = r"(\bbag\b|backpack|sleeve|\bcase\b|\bstand\b|memory|dimm|\bram\b|charger|adapter|battery|lapdesk|\bdesk\b|warranty|\block\b|cooler|\bskin\b|\bdock|cable|\btas\b|rugzak|paper|journal|planner|\bhoes\b|extension)"
HP = r"(headphone|headset|earbud|earphone|airpods|\biem\b|in-ear|ath-|loewe leo)"
HP_NEG = r"(\bamp\b|amplifier|\bdac\b|\bstand\b|hanger|cable|\bpads?\b|cushion|\bcase\b|adapter|extension)"
CHOC = r"(chocolate|chocolat|cacao|cocoa|praline|truffle|schokolade|brigadeiro)"
CHOC_NEG = r"(shoe|sneaker|jordan|candle|soap|scrub|\blip|balm|shirt|\bmug\b|colou?r)"
GC = r"(gift ?card|voucher|e-?gift|giftcard)"
GPU = r"(graphics card|graphic card|video card|geforce|radeon|\brtx ?\d|\bgtx|quadro|tesla p|\barc a\d|matrox|\bgpu\b)"
GPU_NEG = r"(macbook|laptop|server|playstation|xbox|bracket|riser|cable|holder|imac|mac mini|ipad|notebook|\bpc\b|computer|bring your own|desktop|anti-sag|waterblock|backplate|\bnuc\b|rs\d{3})"
WINE = r"(wine|\bvino\b|\bvin\b|cabernet|merlot|pinot|chardonnay|sauvignon|riesling|syrah|shiraz|malbec|champagne|prosecco|\bcava\b|ros[ée]\b|bordeaux|chianti|rioja|\bbrut\b|ch[âa]teau|tempranillo|grenache|sangiovese)"
WINE_NEG = r"(glass|opener|aerator|stopper|chiller|\brack\b|print|poster|shirt|gift card|vinegar|\btour\b|tasting|\bart\b)"
RED = r"(red wine|rouge|rosso|tinto|rotwein|cabernet|merlot|pinot noir|syrah|shiraz|malbec|tempranillo|sangiovese|chianti|rioja|barolo|zinfandel|grenache|nebbiolo|primitivo|montepulciano|carm[eé]n[eè]re|bordeaux|red blend|\bred\b)"
RED_NEG = r"(glass|opener|vinegar|white|blanc|\bros[ée]\b|champagne|prosecco|\bbrut\b)"
J = {
 'hardware wallet': (HW, HW_NEG), 'bitcoin hardware wallet': (HW, HW_NEG), 'hardwre wallet': (HW, HW_NEG),
 'ledger': (HW, HW_NEG + r"|shredder|sconce|lamp"), 'trezor': (HW, HW_NEG), 'trezr': (HW, HW_NEG), 'coldcard': (HW, HW_NEG),
 'seed storage': (r"(steel|metal|titanium|seed ?plate|seed ?phrase|seed backup|cryptosteel|billfodl|blockplate|seedfan|stamp|punch|washer|seed ?(storage|keeper|card)|backup|capsule|bip ?39|mnemonic|cryptotag|coldti|seedor)", r"(chia|cumin|garden|\bbook\b|sprout|plant|organic|vegetable|flower|hardware wallet|trezor safe|ledger nano|jade\b)"),
 'steel backup': (r"(steel|metal|titanium|seed ?plate|seed ?phrase|seed backup|cryptosteel|billfodl|blockplate|seedfan|stamp|punch|washer|seed ?(storage|keeper|card)|backup plate|capsule|bip ?39|mnemonic|cryptotag|coldti|seedor|keep metal)", r"(knife|pan\b|bottle|straw|mug|watch|hardware wallet\b(?! backup)|trezor safe|ledger nano)"),
 'bitcoin miner': (r"(bitaxe|nerd ?\w*axe|nerdminer|nerd miner|antminer|whatsminer|avalon|asic|\bminer\b|heatbit|braiins|hashboard|mining|ks0|iceriver|hash)", r"(magic|\bmtg\b|pendant|funko|pop!|leaf|gold miner|shirt|hoodie|sticker|\bbook\b|\bmug\b|\btoy\b|figure|imperial|mole|card game|\(\w{2,4}-\d+\)|fan\b|psu|power supply|cable|case\b|shroud)"),
 'node': (r"(start9|umbrel|raspiblitz|mynode|nodl|\bnode\b|server one|embassy|full node)", r"(hoodie|shirt|sweat|bluesound|\btee\b|\bcap\b|sticker|\bmug\b|node nation|streamer|\bnode 2|\bhat\b)"),
 'laptop': (LAP, LAP_NEG), 'labtop': (LAP, LAP_NEG),
 'gaming laptop': (r"(gaming laptop|gaming notebook|\brog\b|tuf gaming|legion|predator|nitro|omen|victus|alienware|katana|raider|stealth|titan|cyborg|aorus|msi (g|sword|vector)|laptop)", LAP_NEG + r"|mouse|motherboard|\bpc\b|keyboard|headset|care|b\d{3}m"),
 'iphone': (r"iphone", r"(\bcase\b|cover|protector|glass|cable|charger|adapter|to iphone|for iphone|lens|mount|holder|strap|microdot|skin|\bstand\b|magsafe|wallet|capa|funda|etui|coque|battery)"),
 'iphnoe': (r"iphone", r"(\bcase\b|cover|protector|glass|cable|charger|adapter|to iphone|for iphone|lens|mount|holder|strap|microdot|skin|\bstand\b|magsafe|wallet|capa|funda|etui|coque|battery)"),
 'phone case': (r"(\bcases?\b|cover|capa|funda|etui|coque|ovitek|h[uü]lle|folio|bumper)", r"(magnets\b|replacement|watch|airpods|laptop|guitar)"),
 'headphones': (HP, HP_NEG), 'headphnes': (HP, HP_NEG), 'wireless headphones': (HP, HP_NEG + r"|guitar"),
 'coffee': (r"(coffee|espresso|kaffe|caf[ée]\b|beans|roast|decaf|cold brew)", r"(dripper|\bmat\b|grinder|machine|maker|\bmug\b|\bcup\b|filter|scale|kettle|nibs|press\b|scrub|soap|candle|shirt|hoodie|compost|tamper|brewer|\bpot\b|table)"),
 'tea': (r"(\btea\b|matcha|chai|oolong|pu-?erh|sencha|tisane|rooibos|herbal|teas\b)", r"(gaiwan|caddy|\bball\b|strainer|infuser|\bcup\b|\bpot\b|\bset\b|cards|tree|light|towel|kettle|\bmug\b|shirt)"),
 'wine': (WINE, WINE_NEG), 'red wine': (RED, RED_NEG),
 'beef': (r"(beef|steak|ribeye|brisket|wagyu|sirloin|tenderloin|biltong|jerky|tapa|kobe)", r"(\bdog\b|\bcat\b|\bpet\b|treat|chew|shirt|seasoning|\brub\b|sauce|spice)"),
 't-shirt': (r"(t-?shirt|\btee\b|tshirt)", r"(sticker|print\b|poster|\bmug\b)"),
 'hoodie': (r"(hoodie|hooded|sweatshirt|pullover|hoody)", r"(sticker|\bmug\b)"),
 'sneakers': (r"(sneaker|trainer|shoe|low tops?|high tops?|runner)", r"(sock|laces\b|cleaner|shirt|keychain|charm|protector)"),
 'running shoes': (r"(running|runner|trainer|sneaker|cloud).*|.*(shoe|sneaker|trainer)", r"(sock|laces\b|cleaner|shirt|insole|shorts|jacket|watch)"),
 'watch': (r"(watch|chronograph|rolex|omega|seiko|cartier|patek|audemars|iwc|tudor|casio|g-shock|ref\.|dial)", r"(\bbox\b|\broll\b|winder|strap|\bband\b|\bcase\b|watch tool|pouch|\bstand\b|cushion|\btv\b|watchlist)"),
 'book': (r"(book|ebook|e-book|paperback|hardcover|novel|edition|bundle|\bset\b)", r"(bookmark|bookend|booking|bookshelf|book light|notebook|book stand|book bag|book cover)"),
 'gift card': (GC, r"(holder|\bbox\b|envelope|\btest\b)"), 'amazon gift card': (r"amazon.*(gift|card|voucher)|(gift|card|voucher).*amazon", r"(holder|\bbox\b|envelope|\btest\b)"),
 'esim': (r"e-?sim", r"(adapter|tray|ejector)"), 'vpn': (r"vpn", r"(router)"),
 '3d printer': (r"(3d printer|3d-printer|prusa (mk|core|xl|mini|sl)|core one|bambu|flashforge|creality|elegoo|anycubic|formlabs|qidi|snapmaker|resin printer)", r"(filament|nozzle|hotend|extruder|spare|enclosure|upgrade|sheet|print bed|build plate|cable|\bfan\b|\bbelt\b|\btool\b|robot arm|dobot|resin\b(?! (3d )?printer))"),
 'gpu': (GPU, GPU_NEG), 'graphics card': (GPU, GPU_NEG),
 'monitor': (r"(monitor|display)", r"(bracket|\barm\b|mount|\bstand\b|studio|speaker|baby|heart|light ?bar|cable|riser|glucose|blood|jib|crane)"),
 'keyboard': (r"(keyboard|keychron|\btkl\b|keypad|psr-)", r"(shirt|hoodie|\btee\b|keycap|cover|skin|wrist rest|\bcase\b|sticker|folio)"),
 'chair': (r"(chair|stool|lounger|recliner)", r"(cover|cushion|\bmat\b|caster|wheel|\bleg\b|sticker|star trek)"),
 'supplements': (r"(supplement|vitamin|capsule|protein|omega|magnesium|zinc|collagen|creatine|bcaa|probiotic|nootropic|tablet|powder|gumm|extract|complex)", r"(lubegard|transmission|limited-slip|shirt|\bbook\b)"),
 'chocolate': (CHOC, CHOC_NEG), 'chocolat': (CHOC, CHOC_NEG), 'dark chocolate': (r"(dark|\b[6-9]\d ?%|noir|bitter).*" + CHOC + "|" + CHOC + r".*(dark|\b[6-9]\d ?%|noir)", CHOC_NEG),
 'honey': (r"(honey|honig|miel|m[aā]nuka|comb)", r"(bottom|bikini|swim|\blip|balm|soap|candle|scrub|shampoo|lotion|dipper|spoon|colou?r|shirt|mustard)"),
 'art': (r"(\bart\b|print|painting|canvas|poster|sculpture|drawing|photograph|lithograph|gicl[eé]e|artwork|original)", r"(sticker|shirt|card game)"),
 'jewelry': (r"(jewel|\bring\b|necklace|bracelet|earring|pendant|brooch|chain|anklet|charm|\bset\b)", r"(\bbox\b|cleaner|organizer|display|tray|bonney|starter deck|\bop\d|\bdeck\b|watch|royal oak)"),
 'gold': (r"(\bbars?\b|coin|bullion|krugerrand|\boz\b|ounce|gram|\d+ ?g\b|kilo|karat|carat|\b(9|10|14|18|22|24) ?k\b|\bring\b|necklace|chain|bracelet|earring|pendant|sovereign|eagle|maple|philharmonic|britannia|kangaroo|nugget|solid gold|gold[- ]plated|gold leaf)", r"(detector|\bpan\b|batea|testing|stinger|geoground|sneaker|shirt|hoodie|\bcard\b|low tops?)"),
 'silver coin': (r"(coin|round|bullion)", r"(village|bake|ornament|figurine|holder|capsule|album)"),
 'toys': (r"(toy|figure|funko|lego|plush|puzzle|doll|game|puppet|squishy|kids|blocks|bubble|\brc\b|\bcar\b|chest)", r"(addicted toys|plug|anal|c-ring|vibrator|dildo|\bsex|chew|\bdog\b|\bcat\b|\bpet\b)"),
}
def load(spec):
    fn, trail = spec.rsplit(':', 1)
    d = json.load(open(fn)); trail = int(trail)
    return {q: [t.rsplit(' | ', trail)[0] for t in v['top'][:10]] for q, v in d.items()}
def grade(q, titles):
    pos, neg = J[q]
    rel = [bool(re.search(pos, t, re.I)) and not re.search(neg, t, re.I) for t in titles]
    return sum(rel[:5]), sum(rel[:10]), [t for t, r in zip(titles, rel) if not r]
def main():
    runs = [load(a) for a in sys.argv[1:]]
    names = [a.rsplit(':', 1)[0].split('/')[-1] for a in sys.argv[1:]]
    qs = [q for q in runs[0] if q in J]
    tot = [[0, 0] for _ in runs]
    print('query'.ljust(26) + ''.join(f'{n[:22]:>24}' for n in names))
    junk = {}
    for q in qs:
        row = q.ljust(26)
        for i, r in enumerate(runs):
            p5, p10, bad = grade(q, r.get(q, []))
            tot[i][0] += p5; tot[i][1] += p10
            row += f'{f"{p5}/5  {p10}/10":>24}'
            junk.setdefault(q, []).append(bad)
        print(row)
    print('TOTAL'.ljust(26) + ''.join(f'{f"{a}/{5*len(qs)}  {b}/{10*len(qs)}":>24}' for a, b in tot))
    print(f'\nqueries graded: {len(qs)}')
    print('\nNot relevant (judged junk) per query, last run:')
    for q in qs:
        if junk[q][-1]: print(f'  {q}: ' + ' || '.join(t[:60] for t in junk[q][-1]))
main()
