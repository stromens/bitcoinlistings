#!/usr/bin/env python3
"""Reparse/recrawl gift-card rows with bad or missing prices. Zero AI.

Uses the fixed dec()/money() in crawl_giftcards.py. Never invents a price:
if a shop value cannot be parsed as money, priceMin/priceMax are left blank.
"""
from __future__ import annotations
import _paths  # noqa: E402
import json, os, sys, time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse, parse_qs
sys.path.insert(0, (_paths.ROOT_S + '/tools'))
import crawl_giftcards as g

CR = 'https://www.cryptorefills.com/'
CB = 'https://www.coinsbee.com/'


def is_inverted(c):
    a, b = c.get('priceMin'), c.get('priceMax')
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and a > b


def is_blank_price(c):
    a, b = c.get('priceMin'), c.get('priceMax')
    dens = c.get('denominations') or []
    return a in (None, '') and b in (None, '') and not dens


def apply_prices(c, raw_min, raw_max, dens=None):
    pmin = g.money(raw_min)
    pmax = g.money(raw_max)
    pmin, pmax = g.normalize_price_pair(pmin, pmax)
    if dens:
        dens = g.unique_nums(dens)
        c['denominations'] = dens
        if pmin is None and dens:
            pmin = dens[0]
        if pmax is None and dens:
            pmax = dens[-1]
    c['priceMin'] = pmin
    c['priceMax'] = pmax
    return pmin is not None or pmax is not None or bool(c.get('denominations'))


def recategorize(c):
    if c.get('category') != 'Other':
        return False
    nb = g.norm_brand(c.get('brand') or '')
    if nb in g.BRAND_CAT:
        c['category'] = g.BRAND_CAT[nb]
        return True
    # try the raw brand alone so a food word in a long title cannot steal it
    cat = g.categorize(c.get('brand') or '', fallback='Other')
    if cat == 'Other':
        cat = g.categorize(c.get('brand') or '', c.get('title') or '', fallback='Other')
    if cat != 'Other':
        c['category'] = cat
        return True
    return False


def extract_currency(raw_min, raw_max, cc):
    cur = ''
    for raw in (raw_min, raw_max):
        if not raw:
            continue
        t = str(raw)
        if '€' in t or 'EUR' in t:
            cur = 'EUR'
        elif '£' in t or 'GBP' in t:
            cur = 'GBP'
        elif '¥' in t or 'JPY' in t or '￥' in t:
            cur = 'JPY'
        elif '$' in t or 'USD' in t:
            cur = cur or 'USD'
    return cur


def main():
    t0 = time.time()
    data = json.load(open(g.OUT))
    cards = data['cards']
    by_url = defaultdict(list)
    for i, c in enumerate(cards):
        by_url[c.get('productUrl') or ''].append(i)

    inv = sum(1 for c in cards if is_inverted(c))
    blank = sum(1 for c in cards if is_blank_price(c))
    print(f'starting repair: {inv} inverted, {blank} unparseable/blank prices', flush=True)

    cr_gift, cr_top = set(), set()
    cb_paths = set()
    for c in cards:
        if not (is_inverted(c) or is_blank_price(c)):
            continue
        if c.get('shopName') == 'Cryptorefills':
            parts = [p for p in urlparse(c['productUrl']).path.split('/') if p]
            if len(parts) >= 2 and parts[0] == 'en':
                (cr_top if 'mobile_top_up' in c['productUrl'] else cr_gift).add(parts[1])
        elif c.get('shopName') == 'CoinsBee':
            u = c['productUrl']
            pr = urlparse(u)
            cb_paths.add(f'{pr.scheme}://{pr.netloc}{pr.path}')

    print(f'recrawl targets: CR gift {len(cr_gift)} countries, CR top-up {len(cr_top)}, CoinsBee {len(cb_paths)} paths', flush=True)

    sess = g.session()
    updated = 0
    cleared = 0
    failed_pages = 0
    robots = 0

    # ---- Cryptorefills country pages ----
    if cr_gift or cr_top:
        rules = g.load_robots(sess, CR)
        shop = next(s for s in g.SHOPS if s['key'] == 'cryptorefills')

        def cr_update_from_objs(objs, slug, kind):
            nonlocal updated, cleared
            path = 'gift_cards' if kind == 'giftcard' else 'mobile_top_up'
            n = 0
            for b in objs:
                brand = (b.get('brand') or b.get('family') or '').strip()
                if not brand:
                    continue
                pslug = g.cr_slug(brand)
                product_url = f'https://www.cryptorefills.com/en/{slug}/{path}/{pslug}'
                raw_min, raw_max = b.get('min'), b.get('max')
                idxs = by_url.get(product_url) or []
                if not idxs:
                    # try any card with this brand+slug
                    continue
                for i in idxs:
                    c = cards[i]
                    before = (c.get('priceMin'), c.get('priceMax'))
                    okp = apply_prices(c, raw_min, raw_max)
                    if not c.get('currency'):
                        cur = extract_currency(raw_min, raw_max, c.get('countryCode'))
                        if cur:
                            c['currency'] = cur
                    after = (c.get('priceMin'), c.get('priceMax'))
                    if after != before:
                        if after == (None, None) and before != (None, None):
                            cleared += 1
                        else:
                            updated += 1
                        n += 1
            return n

        def visit(slug, kind):
            nonlocal robots, failed_pages
            path = 'gift_cards' if kind == 'giftcard' else 'mobile_top_up'
            url = f'https://www.cryptorefills.com/en/{slug}/{path}'
            rr = g.fetch(sess, url, rules, timeout=45, headers={'RSC': '1', 'Accept': 'text/x-component'})
            if rr == 'robots':
                robots += 1
                return []
            if not g.ok(rr):
                failed_pages += 1
                return []
            text = rr.text or ''
            if kind == 'giftcard':
                pos = text.find('"brands":[')
                objs = []
                if pos >= 0:
                    raw = g.extract_json_array(text, pos)
                    if raw:
                        try:
                            data_ = json.loads(raw.replace('$$', '$'))
                            objs = [b for b in data_ if isinstance(b, dict)]
                        except Exception:
                            objs = []
                if not objs:
                    objs = [b for b in g.extract_brand_objs(text)
                            if (b.get('kind') or 'giftcard') in ('giftcard', 'gift_card', '')]
            else:
                objs = [b for b in g.extract_brand_objs(text)
                        if (b.get('kind') or '').lower() in
                        ('mobile_recharge', 'topup', 'mobile_top_up', 'refill', 'phonetopup')
                        or str(b.get('category') or '').startswith('mobile')]
            return objs

        for label, slugs, kind in (
            ('gift-cards', sorted(cr_gift), 'giftcard'),
            ('top-ups', sorted(cr_top), 'topup'),
        ):
            print(f'crawling Cryptorefills {label} ({len(slugs)} countries)', flush=True)
            for i, slug in enumerate(slugs, 1):
                objs = visit(slug, kind)
                cr_update_from_objs(objs, slug, kind)
                if i % 25 == 0 or i == len(slugs):
                    print(f'  {label} {i}/{len(slugs)} countries; updated {updated}, cleared {cleared}', flush=True)

    # ---- CoinsBee problem product pages ----
    if cb_paths:
        print(f'crawling {len(cb_paths)} CoinsBee product pages', flush=True)
        shop = next(s for s in g.SHOPS if s['key'] == 'coinsbee')
        # Reuse parse logic by fetching and reading JSON-LD the same way as crawl_coinsbee
        def parse_cb(url, html):
            offers = []
            for block in g.json_ld_blocks(html):
                typ = block.get('@type')
                typ = typ[0] if isinstance(typ, list) else typ
                if typ == 'Product':
                    off = block.get('offers')
                    if isinstance(off, list):
                        offers.extend(o for o in off if isinstance(o, dict))
                    elif isinstance(off, dict):
                        offers.append(off)
            rows = []
            for off in offers:
                cur = off.get('priceCurrency') or ''
                low, high = off.get('lowPrice', off.get('price')), off.get('highPrice', off.get('price'))
                product_url = off.get('url') or url
                dens = []
                # some pages list offers[] with price
                if off.get('@type') in ('AggregateOffer', 'Offer', None) or True:
                    rows.append((product_url, low, high, cur, dens, off))
            return rows

        def one(url):
            sess = g.session()
            try:
                r = sess.get(
                    url, timeout=20, allow_redirects=True,
                    impersonate=os.environ.get('IMP', 'chrome'),
                    headers={'Accept-Language': 'en-US,en;q=0.9'}, max_redirects=8,
                )
                if getattr(r, 'status_code', 0) != 200:
                    return url, 'fail', []
                return url, 'ok', parse_cb(url, r.text or '')
            except Exception:
                return url, 'fail', []

        done = 0
        with ThreadPoolExecutor(max_workers=5) as ex:
            futs = [ex.submit(one, u) for u in sorted(cb_paths)]
            for fut in as_completed(futs):
                url, status, rows = fut.result()
                done += 1
                if status != 'ok':
                    failed_pages += 1
                    continue
                # map each offer url to cards
                for product_url, low, high, cur, dens, off in rows:
                    idxs = by_url.get(product_url) or []
                    # also match cards whose URL is this path + ?c=
                    if not idxs:
                        for u, ii in by_url.items():
                            if u.split('?')[0] == product_url.split('?')[0]:
                                # only apply if country matches
                                q = parse_qs(urlparse(product_url).query)
                                cc = (q.get('c') or [''])[0].upper()
                                for i in ii:
                                    card_cc = (cards[i].get('countryCode') or '').upper()
                                    if cc and card_cc and cc == card_cc:
                                        idxs.append(i)
                    for i in idxs:
                        c = cards[i]
                        if not (is_inverted(c) or is_blank_price(c)):
                            continue
                        before = (c.get('priceMin'), c.get('priceMax'))
                        okp = apply_prices(c, low, high, dens)
                        if cur and not c.get('currency'):
                            c['currency'] = cur
                        after = (c.get('priceMin'), c.get('priceMax'))
                        if after != before:
                            if after == (None, None) and before != (None, None):
                                cleared += 1
                            else:
                                updated += 1
                if done % 40 == 0 or done == len(cb_paths):
                    print(f'  coinsbee {done}/{len(cb_paths)}; updated {updated}, cleared {cleared}', flush=True)

    # Any remaining inverted prices: re-run normalize on already-parsed numbers
    # (cannot recover '1,000' → 1 without the raw string). If still inverted
    # and untrustworthy, blank them.
    still_inv = 0
    for c in cards:
        if is_inverted(c):
            a, b = g.normalize_price_pair(c.get('priceMin'), c.get('priceMax'))
            if (a, b) != (c.get('priceMin'), c.get('priceMax')):
                c['priceMin'], c['priceMax'] = a, b
                if a is None and b is None:
                    cleared += 1
                else:
                    updated += 1
            if is_inverted(c):
                still_inv += 1
                c['priceMin'] = None
                c['priceMax'] = None
                cleared += 1

    recat = 0
    for c in cards:
        if recategorize(c):
            recat += 1

    elapsed = round(time.time() - t0, 1)
    inv2 = sum(1 for c in cards if is_inverted(c))
    blank2 = sum(1 for c in cards if is_blank_price(c))
    print(f'repair done in {elapsed}s: updated {updated}, cleared untrustworthy {cleared}, recategorized {recat}', flush=True)
    print(f'remaining inverted {inv2}, blank prices {blank2}, robots {robots}, failed pages {failed_pages}', flush=True)

    orig = data.get('originalCrawlSeconds') or data.get('elapsedSeconds')
    payload, cat_c, ctry_c, brands = g.write_output(
        data.get('shops') or [], cards,
        elapsed=round((data.get('elapsedSeconds') or 0) + elapsed, 1),
        partial=False,
    )
    final = json.load(open(g.OUT))
    final['originalCrawlSeconds'] = orig
    final['topupFillSeconds'] = data.get('topupFillSeconds')
    final['priceRepairSeconds'] = elapsed
    final['partial'] = False
    tmp = g.OUT.with_suffix('.json.tmp')
    with open(tmp, 'w') as f:
        json.dump(final, f, ensure_ascii=False, indent=2, default=str)
        f.write('\n')
    os.replace(tmp, g.OUT)
    print('categories', final.get('countsByCategory'))
    print(f'total cards {final["cardCount"]}, brands {final["brandCount"]}, unique {final["uniqueBrands"]}')
    print('wrote', g.OUT, g.OUT.stat().st_size)


if __name__ == '__main__':
    main()
