#!/usr/bin/env python3
"""Extend the Woo Store API shipping-rate probe to the EU-27 (incl. SE) for sampled (woo-rates) shops and
unknown Woo shops. Same method as tools/ship_countries.py woo_rates: one shippable item in a guest cart,
set only the ship-to country, read the rates the shop's own zones return (pickup ignored). No order, no email.
Honest UA BitcoinListingsBot/1.0, robots.txt + Crawl-delay honoured (min 1.5 s between requests per shop).
Writes only work/ipship/woo_eu_results.jsonl (never app/ or data/)."""
import _paths  # noqa: E402
import json, os, re, sys, time
from urllib.parse import urljoin, urlparse
from curl_cffi import requests as cr
from concurrent.futures import ThreadPoolExecutor, as_completed

B = _paths.ROOT_S
OUT = (_paths.WORK_S + '/ipship/woo_eu_results.jsonl')
UA = 'BitcoinListingsBot/1.0 (+https://bitcoinlistings.org)'

EU_TESTS = [('AT', '', '1010'), ('BE', '', '1000'), ('BG', '', '1000'), ('HR', '', '10000'), ('CY', '', '1010'), ('CZ', '', '110 00'),
            ('DK', '', '1050'), ('EE', '', '10111'), ('FI', '', '00100'), ('FR', '', '75001'), ('DE', '', '10115'), ('GR', '', '105 57'),
            ('HU', '', '1051'), ('IE', '', 'D02 X285'), ('IT', '', '00184'), ('LV', '', 'LV-1050'), ('LT', '', '01100'), ('LU', '', '1111'),
            ('MT', '', 'VLT 1117'), ('NL', '', '1012 AB'), ('PL', '', '00-001'), ('PT', '', '1100-148'), ('RO', '', '010011'),
            ('SK', '', '811 01'), ('SI', '', '1000'), ('ES', '', '28001'), ('SE', '', '111 20')]
BASE_TESTS = [('US', 'NY', '10001'), ('GB', '', 'SW1A 1AA'), ('MN', '', '15160'), ('BO', '', ''), ('KE', '', '00100'), ('IS', '', '101'),
              ('CH', '', '8001'), ('CA', 'ON', 'M5V 2T6'), ('AU', 'NSW', '2000'), ('ZA', 'GP', '2000'), ('BR', 'SP', '01310-100'), ('JP', 'JP13', '100-0001')]
PICKUP = re.compile(r'pickup|pick_up|pick-up|local_pickup|abholung|collect', re.I)


def robots(s, base):
    rules = {'delay': 1.5, 'dis': []}
    try:
        r = s.get(urljoin(base, '/robots.txt'), timeout=12)
        if r.status_code == 200:
            applies = False
            for raw in (r.text or '').splitlines():
                line = raw.split('#', 1)[0].strip()
                low = line.lower()
                if low.startswith('user-agent:'):
                    applies = line.split(':', 1)[1].strip() == '*'
                elif applies and low.startswith('disallow:'):
                    p = line.split(':', 1)[1].strip()
                    if p:
                        rules['dis'].append(p)
                elif applies and low.startswith('crawl-delay:'):
                    try:
                        rules['delay'] = max(1.5, float(line.split(':', 1)[1].strip()))
                    except ValueError:
                        pass
    except Exception:
        pass
    return rules


def allowed(rules, url):
    p = urlparse(url).path or '/'
    for d in rules['dis']:
        d2 = d.split('*', 1)[0]
        if d2 and p.startswith(d2) and not (d2 == '/' ):
            return False
        if d == '/':
            return False
    return True


class F:
    def __init__(self, base):
        self.s = cr.Session(headers={'User-Agent': UA, 'Accept-Language': 'en-US,en;q=0.9'})
        self.rules = robots(self.s, base)
        self.last = 0
        self.n = 1
        self.deadline = time.time() + 600

    def req(self, method, url, **kw):
        if not allowed(self.rules, url):
            return 'robots'
        if self.rules['delay'] > 30:
            return 'crawl-delay>30'
        d = self.rules['delay'] - (time.time() - self.last)
        if d > 0:
            time.sleep(d)
        if time.time() > self.deadline:
            return 'budget'
        self.last = time.time()
        self.n += 1
        try:
            return self.s.request(method, url, timeout=25, **kw)
        except Exception as e:
            return f'ERR {type(e).__name__}'


def good(r):
    return not isinstance(r, str) and r.status_code == 200


def probe(shop):
    base = shop['base']
    f = F(base)
    res = {'id': shop['id'], 'name': shop['name'].strip(), 'base': base, 'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'tested': [], 'got': [], 'note': ''}
    api = urljoin(base, 'wp-json/wc/store/v1/')
    r = f.req('GET', api + 'cart', headers={'Accept': 'application/json'})
    if not good(r):
        res['note'] = f'cart {getattr(r, "status_code", r)}'
        return res
    nonce = r.headers.get('nonce') or r.headers.get('Nonce') or ''
    H = {'Nonce': nonce, 'Content-Type': 'application/json', 'Accept': 'application/json'}
    try:
        cart = r.json()
    except Exception:
        res['note'] = 'cart not json'
        return res
    if not cart.get('items'):
        pr = f.req('GET', api + 'products?per_page=30&stock_status=instock', headers={'Accept': 'application/json'})
        if not good(pr):
            res['note'] = f'products {getattr(pr, "status_code", pr)}'
            return res
        try:
            prods = [p for p in pr.json() if p.get('is_purchasable') and p.get('is_in_stock')]
        except Exception:
            res['note'] = 'products not json'
            return res
        added = False
        for p in prods[:8]:
            if p.get('type') not in ('simple', None):
                continue
            ar = f.req('POST', api + 'cart/add-item', data=json.dumps({'id': p['id'], 'quantity': 1}), headers=H)
            if not isinstance(ar, str) and ar.status_code in (200, 201):
                try:
                    if ar.json().get('needs_shipping'):
                        added = True
                        nonce = ar.headers.get('nonce') or nonce
                        H['Nonce'] = nonce
                        break
                except Exception:
                    pass
        if not added:
            res['note'] = 'no shippable product added'
            return res
    elif not cart.get('needs_shipping'):
        res['note'] = 'cart has no shippable item'
        return res
    tests = list(EU_TESTS) + list(BASE_TESTS)
    home = (shop.get('countryCode') or '').upper()
    if re.fullmatch(r'[A-Z]{2}', home) and home not in {t[0] for t in tests}:
        tests.insert(0, (home, '', ''))
    errs = 0
    for cc, st, pc in tests:
        a = {'country': cc, 'state': st, 'postcode': pc, 'city': 'Test', 'address_1': '1 Main Street', 'first_name': '', 'last_name': ''}
        rr = f.req('POST', api + 'cart/update-customer', data=json.dumps({'shipping_address': a, 'billing_address': a}), headers=H)
        if isinstance(rr, str):
            res['note'] = f'stopped: {rr}'
            break
        if rr.status_code != 200:
            errs += 1
            if errs >= 5:
                res['note'] = f'stopped: {errs} errors (last {rr.status_code})'
                break
            continue
        try:
            rates = [x for pk in rr.json().get('shipping_rates') or [] for x in pk.get('shipping_rates') or []]
        except Exception:
            continue
        res['tested'].append(cc)
        if any(not PICKUP.search((x.get('method_id') or '') + ' ' + (x.get('name') or '')) for x in rates):
            res['got'].append(cc)
    res['requests'] = f.n
    return res


def targets():
    D = json.load(open(f'{B}/data/shipping_countries.json'))
    S = json.load(open(f'{B}/app/data/shipto.json'))['shops']
    m = json.load(open(f'{B}/app/public/ps/meta.json'))
    out = []
    for s in m['shops']:
        src = (D.get(s['id']) or {}).get('source')
        woo = str(s.get('catalogSrc') or '').startswith('woo')
        if src == 'woo-rates':
            out.append(dict(s, why='sampled'))
        elif s['id'] not in S and woo and s['count'] > 0 and src not in ('digital-digital',):
            out.append(dict(s, why='unknown-woo'))
    return out


if __name__ == '__main__':
    ts = targets()
    only = set(sys.argv[1:])
    if only:
        ts = [t for t in ts if t['id'] in only]
    done = set()
    if os.path.exists(OUT):
        for line in open(OUT):
            try:
                done.add(json.loads(line)['id'])
            except Exception:
                pass
    ts = [t for t in ts if t['id'] not in done]
    print(f'targets {len(ts)}', flush=True)
    with ThreadPoolExecutor(4) as ex:
        futs = {ex.submit(probe, t): t for t in ts}
        for fu in as_completed(futs):
            t = futs[fu]
            try:
                r = fu.result()
            except Exception as e:
                r = {'id': t['id'], 'name': t['name'], 'note': f'EXC {e}', 'tested': [], 'got': []}
            r['why'] = t['why']
            with open(OUT, 'a') as fh:
                fh.write(json.dumps(r) + '\n')
            print(r['name'][:28], r['why'], 'tested', len(r['tested']), 'got', len(r['got']), 'SE' if 'SE' in r['got'] else ('se-no' if 'SE' in r['tested'] else 'se-?'), r.get('note', ''), flush=True)
