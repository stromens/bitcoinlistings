#!/usr/bin/env python3
"""Derive SEO data for gift-card hubs from data/giftcards (zero AI, no network).
Writes app/data/giftcards-seo.json: provider shops (cards, Lightning/on-chain) and Wave 1 brand pages.
Run after crawl_giftcards / any gift-card refresh. Safe to re-run."""
import json, os, re, sys, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GC = os.path.join(ROOT, 'app', 'data', 'giftcards')
OUT = os.path.join(ROOT, 'app', 'data', 'giftcards-seo.json')

# Wave 1 (SEO spec 3.9): slug -> (display name, exact brandKeys or prefix rule)
WAVE1 = {
    'amazon': ('Amazon', ['amazon']),
    'steam': ('Steam', ['steam', 'steam usd', 'steam eur', 'steam wallet']),
    'playstation': ('PlayStation', ['playstation', 'playstation store', 'playstation plus']),
    'apple': ('Apple', ['apple', 'itunes', 'app store and itunes', 'apple itunes']),
    'google-play': ('Google Play', ['google play']),
    'netflix': ('Netflix', ['netflix', 'netflix europe']),
    'uber': ('Uber', ['uber', 'uber rides', 'uber eur']),
    'uber-eats': ('Uber Eats', ['uber eats', 'uber and uber eats usd', 'uber and uber eats', 'uber and uber eats eur']),
    'xbox': ('Xbox', None),
    'roblox': ('Roblox', ['roblox', 'roblox usd', 'roblox eur']),
    'airbnb': ('Airbnb', ['airbnb']),
    'spotify': ('Spotify', ['spotify', 'spotify premium']),
    'ikea': ('IKEA', ['ikea']),
    'zalando': ('Zalando', ['zalando']),
    'twitch': ('Twitch', ['twitch']),
    'starbucks': ('Starbucks', ['starbucks']),
    'disney': ('Disney', ['disney', 'disney usd']),
    'nordvpn': ('NordVPN', ['nordvpn']),
}

def main():
    idx = json.load(open(os.path.join(GC, 'index.json')))
    rows_by_id = {r['id']: r for r in idx}
    key_to_slug = {}
    for slug, (name, keys) in WAVE1.items():
        if keys:
            for k in keys: key_to_slug[k] = slug
    for r in idx:
        k = r['brandKey']
        if k == 'xbox' or k.startswith('xbox '):
            if not re.search(r'(points|version|series|edition|vc|ultimate team)', k) or k.startswith('xbox game pass') or k in ('xbox games', 'xbox live', 'xbox'):
                key_to_slug[k] = 'xbox'
    providers = {}
    brands = {s: {'name': WAVE1[s][0], 'slug': s, 'cats': collections.Counter(), 'countries': {}, 'shops': {}} for s in WAVE1}
    for fn in sorted(os.listdir(os.path.join(GC, 'offers'))):
        if not fn.endswith('.json'): continue
        for row in json.load(open(os.path.join(GC, 'offers', fn))):
            offers = row.get('offers') or []
            idxrow = rows_by_id.get(row['id'])
            slug = key_to_slug.get(idxrow['brandKey']) if idxrow else None
            cc = row.get('countryCode')
            for o in offers:
                p = providers.setdefault(o['shopId'], {'shopId': o['shopId'], 'name': o['shopName'], 'cards': 0, 'lightning': False, 'onchain': False})
                p['cards'] += 1
                if o.get('payment') == 'lightning': p['lightning'] = True
                elif o.get('payment'): p['onchain'] = True
                if slug:
                    b = brands[slug]
                    b['cats'][row.get('category') or '']+=1
                    b['countries'].setdefault(cc, row.get('country'))
                    s = b['shops'].setdefault(o['shopId'], {'shopId': o['shopId'], 'name': o['shopName'], 'lightning': False, 'onchain': False, 'ccs': {}})
                    if o.get('payment') == 'lightning': s['lightning'] = True
                    elif o.get('payment'): s['onchain'] = True
                    if o.get('productUrl'): s['ccs'].setdefault(cc, o['productUrl'])
    out_brands = {}
    for slug, b in brands.items():
        if not b['shops']: continue
        shops = []
        for s in b['shops'].values():
            best = s['ccs'].get('US') or (next(iter(s['ccs'].values())) if s['ccs'] else '')
            shops.append({'shopId': s['shopId'], 'name': s['name'], 'lightning': s['lightning'], 'onchain': s['onchain'], 'countries': len(s['ccs']), 'url': best})
        shops.sort(key=lambda x: (-x['countries'], x['name']))
        # max shops in one country (for the >=3 rule)
        percc = collections.Counter()
        for s in b['shops'].values():
            for cc in s['ccs']: percc[cc]+=1
        out_brands[slug] = {'name': b['name'], 'slug': slug, 'category': (b['cats'].most_common(1) or [('', 0)])[0][0],
                            'countries': len(b['countries']), 'maxShopsInCountry': max(percc.values() or [0]), 'shops': shops}
    prov = sorted(providers.values(), key=lambda x: -x['cards'])
    json.dump({'builtFrom': json.load(open(os.path.join(GC, 'meta.json'))).get('generatedAt'), 'providers': prov, 'brands': out_brands},
              open(OUT, 'w'), separators=(',', ':'), ensure_ascii=False)
    print('providers', len(prov), 'wave1 brands', len(out_brands), 'bytes', os.path.getsize(OUT))
    for s, b in out_brands.items(): print(' ', s, len(b['shops']), 'shops', b['countries'], 'countries', 'max/cc', b['maxShopsInCountry'])

main()
