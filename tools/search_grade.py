#!/usr/bin/env python3
"""Grade product-search regression output (tools/search_regress.ts JSON): precision@5/@10 per query.
Usage: python3 tools/search_grade.py before.json after.json   Zero AI, regex judgements only."""
import json, re, sys
P3 = (r'(3d printer|prusa (core one|xl\+?( five| \(active)?|mk4s|mini\+)|original prusa (sl1s|mk4s|mini)|bambu lab a1|formlabs form|flashforge (creator|adventurer|ad5x))', r'(upgrade|enclosure|filament|sheet|toolhead|learn more|maintenance|conversion|for )')
R = {
 '3d printer': P3, 'three d printer': P3, '3D-printer': P3, '3d printers': P3,
 'printer': (r'printer', r'(stand|mug|hat|money printer|our printers|browse all)'),
 'iphone 15': (r'iphone 15', r'(case|clear|tough|magsafe|wallet|folio|glass|protector|cover|gems|marble|disco|crystal|blox)'),
 'coffee beans': (r'coffee|kaffe', r'(cooler|tray|tube|grinder|cupping|lesson|powder|cellar|chocolate)'),
 'hardware wallet': (r'(hardware wallet|trezor|ledger nano|coldcard|bitbox|jade|seedsigner|passport|keepkey|satochip|keystone|onekey|tapsigner|krux|specter|safepal|ngrave|ellipal|cypherock|signing device)', r'(case|cover|pod|bag|faraday|\bkeep\b)'),
 'gift card amazon': (r'amazon', r'xx^'),
 'tshirt': (r't-?\s?shirt|\btee\b', r'xx^'),
 'laptop': (r'(laptop|notebook|macbook|thinkpad|chromebook|starbook|starfighter|elitebook|probook|zenbook|vivobook|ideapad|ultrabook|clevo|xps 1)', r'(bag|briefcase|backpack|\btas\b|case|sleeve|powerbank|dock|shield|stand|urban|topload|charger|adapter|cooler)'),
 'running shoes': (r'running', r'xx^'),
 'vpn': (r'vpn', r'(router|firewall)'),
 'esim': (r'esim', r'(router|iphone)'),
 'trezor': (r'trezor', r'(ovitek|case|cover|keep)'),
 'honey': (r'honey|miel|honig', r'(spoon|dipper|soap|candle|lip|scrub|isla|shampoo|balm)'),
 'steak': (r'steak|ribeye|sirloin|wagyu|striploin|t-bone|filet|tomahawk', r'(knife|knives|seasoning|rub|sauce|grill|board|spice|mug|shirt)'),
 'hoodie': (r'hood', r'xx^'),
 'headphones': (r'(headphone|earbud|earphone|headset|airpods)', r'(stand|case|cable|pad|adapter|hanger|hook)'),
 'usb c cable': (r'usb.?c|type.?c', r'xx^'),
 '4k monitor': (r'(4k|uhd|3840)', r'(pcie|graphics card|\bgpu\b|geforce|radeon|quadro|matrox|earphone)'),
 'ssd': (r'ssd', r'(enclosure|case|adapter|kotelo)'),
 'funko pop': (r'funko', r'xx^'),
 'olive oil': (r'olive oil', r'(soap|sardine|octopus|tuna|popcorn|softgel|bottle|\bin olive oil|mackerel|anchov)'),
 'bitcoin book': (r'(book|e-book|ebook)', None),
}
BTC = re.compile(r'(bitcoin|satoshi|genesis|btc|broken money|sovereign)', re.I)
def ok(q, line):
    title = line.rsplit(' | ', 2)[0]
    pos, neg = R[q]
    if not re.search(pos, title, re.I): return False
    if q == 'bitcoin book': return bool(BTC.search(title))
    return not re.search(neg, title, re.I)
def prec(d, q, n):
    top = d.get(q, {}).get('top', [])[:n]
    return sum(ok(q, t) for t in top)
if __name__ == '__main__':
    b, a = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
    tb5 = ta5 = tb10 = ta10 = 0; worse = []
    print(f"{'query':18} P@5 before->after   P@10 before->after   total before->after   ms after")
    for q in R:
        if q not in b or q not in a: continue
        b5, a5, b10, a10 = prec(b, q, 5), prec(a, q, 5), prec(b, q, 10), prec(a, q, 10)
        tb5 += b5; ta5 += a5; tb10 += b10; ta10 += a10
        if a5 < b5 or a10 < b10: worse.append(q)
        print(f"{q:18} {b5}/5 -> {a5}/5        {b10:2}/10 -> {a10:2}/10        {b[q]['total']:6} -> {a[q]['total']:6}     {a[q]['ms']}")
    n = len([q for q in R if q in a])
    print(f"\nTOTAL P@5 {tb5}/{5*n} -> {ta5}/{5*n}   P@10 {tb10}/{10*n} -> {ta10}/{10*n}   worse: {worse or 'none'}")
