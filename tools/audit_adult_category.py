#!/usr/bin/env python3
"""Pre-deploy audit of the Adult product recategorisation. Zero AI.
Writes logs/adult_category_reclass.json and a short text summary.
"""
import json, os, random, sys, collections, datetime
sys.path.insert(0, os.path.dirname(__file__))
import prodcat

B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_JSON = os.path.join(B, 'logs', 'adult_category_reclass.json')
OUT_TXT = os.path.join(B, 'logs', 'adult_category_reclass.txt')

# Map shop business categories to a fallback taxonomy node (mirrors prodcat.match).
def shop_fallback(category):
    c = (category or '').strip().lower()
    if c == 'adult': return 'adult'
    if c in ('apparel', 'fashion & accessories'): return 'fashion/clothing'
    if c in ('food & beverages', 'food & beverage'): return 'food'
    if c in ('tech', 'electronics'): return 'electronics'
    if c == 'health': return 'health'
    if c == 'media': return 'books'
    if c == 'education': return 'services'
    if c == 'app': return 'services'
    if c == 'travel': return 'travel'
    if c in ('art & collectibles',): return 'art'
    return ''

def main():
    docs = json.load(open(os.path.join(B, 'app/data/search-index.json')))['docs']
    random.seed(28)
    n_items = 0
    now_adult = []  # dicts
    flagged_shops = []
    from_taxo = collections.Counter()
    from_shopcat = collections.Counter()
    unflagged_title_adult = []

    for d in docs:
        path = os.path.join(B, 'crawl', 'products', d['id'] + '.json')
        if not os.path.exists(path):
            continue
        try:
            items = json.load(open(path)).get('items') or []
        except Exception:
            continue
        titles = [it[0] for it in items if it and it[0]]
        if not titles:
            continue
        flagged = prodcat.is_adult_shop(
            d.get('name') or '', d.get('sells') or '', None,
            d.get('description') or '', d.get('website') or '', d.get('category') or '',
            titles)
        if flagged:
            flagged_shops.append({
                'id': d['id'], 'name': d['name'], 'website': d.get('website'),
                'previousCategory': d.get('category'), 'newCategory': 'Adult',
                'products': len(titles), 'sells': d.get('sells') or '',
            })
        for title in titles:
            n_items += 1
            title_node = prodcat.classify(title) or ''
            final = 'adult' if flagged else title_node
            if final != 'adult':
                continue
            prev = title_node or shop_fallback(d.get('category')) or 'NONE'
            if flagged and title_node == 'adult':
                prev = 'adult'  # already filed Adult by title
            elif flagged and not title_node:
                prev = shop_fallback(d.get('category')) or 'NONE'
            rec = {
                'title': title[:120],
                'shop': d['name'],
                'shopId': d['id'],
                'previousShopCategory': d.get('category') or '',
                'previousNode': prev,
                'titleNode': title_node or 'NONE',
                'reason': 'adult-shop' if flagged else 'title-keyword',
            }
            now_adult.append(rec)
            from_taxo[prev] += 1
            from_shopcat[d.get('category') or 'NONE'] += 1
            if not flagged:
                unflagged_title_adult.append(rec)

    moved = [r for r in now_adult if r['previousNode'] != 'adult']
    already = len(now_adult) - len(moved)
    samples = random.sample(moved, min(30, len(moved))) if moved else []

    out = {
        'writtenAt': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        'catalogItemsScanned': n_items,
        'productsNowAdult': len(now_adult),
        'alreadyAdultByTitle': already,
        'productsMoved': len(moved),
        'movedFromTaxonomyNode': dict(from_taxo.most_common()),
        'movedFromShopCategory': dict(from_shopcat.most_common()),
        'dedicatedAdultShops': flagged_shops,
        'titleKeywordHitsAtOtherShops': unflagged_title_adult,
        'samplesMoved': samples,
        'falsePositiveNotes': [
            'Bare sex/sexy/erotic/lingerie/fetish/lubricant/lube/bondage/porn/penis/g-spot/gode are not title keywords.',
            'Those words were hitting Sex Pistols merch, sexy dresses, uni-sex, chain lubricant, Tourbillon Erotic, Porno For Pyros, Bondage heels, G-Spot triggers, Gode Nacht, and concrete vibrators.',
            'Word boundaries already avoid Essex, Sussex, sextant, unisex (unless written uni-sex, which is now skipped).',
            'Auto-generated shop tags are ignored for the shop flag (Sun Transmissions was wrongly tagged sexual wellness & adult toys).',
            'T-shirts, prints and stickers that mention an adult word stay merch unless the shop is a dedicated adult shop.',
            'The Vibrators (punk band) and metal-detector / concrete vibrators are skipped.',
            'Ordinary underwear, swimwear and lingerie at clothing shops stay in Clothing; the same items at a dedicated erotic shop go to Adult via the shop flag.',
            'Two condom listings at Donaulife and a penis pump at Quick Extender Pro are title-based Adult hits at non-adult shops (kept).',
        ],
    }
    os.makedirs(os.path.join(B, 'logs'), exist_ok=True)
    json.dump(out, open(OUT_JSON, 'w'), ensure_ascii=False, indent=2)
    lines = []
    a = lines.append
    a(f"Adult recategorisation audit  {out['writtenAt']}")
    a(f"Catalog items scanned: {n_items}")
    a(f"Products now in Adult: {len(now_adult)}")
    a(f"  already Adult by title keywords: {already}")
    a(f"  moved into Adult: {len(moved)}")
    a('')
    a('Moved/filed from taxonomy node:')
    for k, v in from_taxo.most_common():
        a(f'  {v:6d}  {k}')
    a('')
    a('Shop business category of Adult products:')
    for k, v in from_shopcat.most_common():
        a(f'  {v:6d}  {k}')
    a('')
    a('Dedicated adult shops (all products -> Adult, shop category -> Adult):')
    for s in flagged_shops:
        a(f"  {s['name']}  {s['previousCategory']} -> Adult  {s['products']} products  {s['website']}")
    a('')
    a(f'Title-keyword Adult hits at other shops: {len(unflagged_title_adult)}')
    for r in unflagged_title_adult:
        a(f"  ({r['previousShopCategory']}) {r['shop']}: {r['title']}")
    a('')
    a('30 random samples of products moved into Adult:')
    for r in samples:
        a(f"  [{r['previousNode']}] ({r['previousShopCategory']}) {r['shop']}: {r['title']}")
    a('')
    a('False-positive handling:')
    for n in out['falsePositiveNotes']:
        a('  - ' + n)
    open(OUT_TXT, 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))
    print(f'\nWrote {OUT_JSON} and {OUT_TXT}')

if __name__ == '__main__':
    main()
