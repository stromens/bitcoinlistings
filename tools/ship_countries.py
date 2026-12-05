#!/usr/bin/env python3
"""Per-shop 'ships to' countries from each shop's own public data. Zero AI, zero paid APIs.

RULE (2026-12-02, the maintainer after BarokSpiegel): countries are set ONLY from a real checkout / cart
country list or a platform API that returns the shop's shipping zones (Shopify checkout + meta.json zones,
WooCommerce checkout / Store API rates, EasyWebshop cart shipping estimator). Text (policy / FAQ / terms pages,
the listing's shipsTo words, a postal address) NEVER sets countries: such a result is parked under
rec['unverified'] and the record stays level 'none' = unknown (no Ships-to shown). Unknown is treated by the
site as "no evidence": the shop matches only its own home country in ships= filters (app/lib/ships.ts), no
listing text is used to widen it. Manual overrides (data/shipping_overrides.json) still win.
Sources 2-3 below are therefore kept only as 'unverified' hints; they are never shown or filtered on.

Evidence, best first (each shop record keeps its source, URL, snippet and date):
  0. checkout      (2026-12-01, the maintainer) the Country/Region list in the shop's real checkout, which wins
                   over everything else. Shopify: one shippable variant via /cart/add.js, then /checkout
                   (serialized-graphql shop.shippingCountries / select countryCode); compared with meta.json
                   zones (rec.checkout.zones). WooCommerce: the restricted ship-to list below (a full ~250
                   list is the Woo default and falls through to the rates probe). Other platforms: a
                   cart/checkout page with a country <select>. 220+ countries = worldwide (missing ones in
                   'except'). Unpaid sessions only: no contact/address/payment, no order, cart cleared.
  1. woo-checkout  WooCommerce: one shippable product put in a cart through the Store API, then the
                   shop's own checkout 'Ship to' country list. Only a restricted list (<200) counts;
                   the default all-countries list says nothing about zones and is not used.
  2. policy-text   the shop's shipping / delivery pages (Shopify /policies/shipping-policy and pages
                   linked from the homepage). Country names only inside shipping sentences without a
                   negation; names after 'except/excluding' are subtracted; 'from/based in/made in'
                   names are ignored. 'Worldwide' only when the shop says it; 'international' is kept
                   as region INTL (countries not listed). EU / Europe / North America / Nordics are
                   kept as regions, never expanded into countries.
  3. listing       the existing listing shipsTo text (region or country words), region-level only.
  none             no info: the filter keeps the old rule (shop's home country).
robots.txt + Crawl-delay are honoured (Shopify's /cart/ is robots-disallowed, so no Shopify zone probe).
A failed probe never replaces older evidence.

Usage: ship_countries.py [--new] [--stale-days N] [--max N] [--workers 8] [--no-woo] [ids...]
"""
from __future__ import annotations
import _paths  # noqa: E402
import argparse, json, os, re, sys, time, threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from curl_cffi import requests as cr
from bs4 import BeautifulSoup

B = Path(_paths.ROOT_S)
OUT = B / 'data' / 'shipping_countries.json'
OVERRIDES = B / 'data' / 'shipping_overrides.json'
ISO = json.load(open(B / 'data' / 'iso_countries.json'))
CODES = [c['code'] for c in ISO]
LOG = Path('/tmp/bls/ship_countries.jsonl')
_lock = threading.RLock()

EU = ['AT','BE','BG','HR','CY','CZ','DK','EE','FI','FR','DE','GR','HU','IE','IT','LV','LT','LU','MT','NL','PL','PT','RO','SK','SI','ES','SE']
REGIONS = {
    'EU': EU,
    'EEA': EU + ['IS', 'LI', 'NO'],
    'EUROPE': EU + ['AL','AD','BY','BA','FO','GI','GG','IS','IM','JE','XK','LI','MD','MC','ME','MK','NO','RU','SM','RS','CH','UA','GB','VA','AX'],
    'NORDICS': ['DK', 'FI', 'IS', 'NO', 'SE', 'FO', 'AX'],
    'NA': ['US', 'CA', 'MX'],
    'GCC': ['AE', 'SA', 'QA', 'KW', 'BH', 'OM'],
    'LATAM': ['AR','BO','BR','CL','CO','CR','CU','DO','EC','SV','GT','HN','MX','NI','PA','PY','PE','UY','VE'],
    'SADC': ['ZA','BW','NA','LS','SZ','ZW','MZ','ZM','MW','AO','MG','MU','SC','TZ','CD','KM'],
}

# ---------- country names for text parsing ----------
EXTRA = {
    'US': ['usa', 'u.s.a', 'u.s.', 'united states of america', 'the states', 'contiguous us', 'continental us', 'lower 48', '48 contiguous'],
    'GB': ['uk', 'u.k.', 'great britain', 'britain', 'england', 'scotland', 'wales', 'northern ireland', 'mainland uk', 'vereinigtes königreich', 'royaume-uni', 'reino unido', 'regno unito', 'storbritannien'],
    'NL': ['holland', 'nederland', 'niederlande', 'pays-bas', 'países bajos', 'paesi bassi'],
    'DE': ['deutschland', 'allemagne', 'alemania', 'germania', 'tyskland', 'duitsland', 'niemcy', 'německo', 'nemecko'],
    'AT': ['österreich', 'osterreich', 'autriche', 'oostenrijk', 'österrike', 'rakousko'],
    'CH': ['schweiz', 'suisse', 'svizzera', 'suiza', 'zwitserland'],
    'SE': ['sverige', 'schweden', 'suède', 'suecia', 'svezia', 'zweden'],
    'NO': ['norge', 'norwegen', 'norvège', 'noruega', 'norvegia', 'noorwegen'],
    'DK': ['danmark', 'dänemark', 'danemark', 'dinamarca', 'danimarca', 'denemarken'],
    'FI': ['suomi', 'finnland', 'finlande', 'finlandia'],
    'FR': ['frankreich', 'francia', 'frankrijk', 'frankrike'],
    'ES': ['españa', 'espana', 'spanien', 'espagne', 'spagna', 'spanje'],
    'IT': ['italia', 'italien', 'italie', 'italië'],
    'BE': ['belgië', 'belgique', 'belgien', 'bélgica', 'belgio'],
    'LU': ['luxemburg', 'luxemburgo', 'lussemburgo'],
    'PL': ['polska', 'polen', 'pologne', 'polonia'],
    'PT': ['portugal'],
    'IE': ['éire', 'irland', 'irlande', 'irlanda', 'republic of ireland'],
    'CZ': ['czech republic', 'česko', 'česká republika', 'tschechien', 'tchéquie'],
    'SK': ['slovensko', 'slowakei'],
    'HU': ['magyarország', 'ungarn'],
    'GR': ['griechenland', 'grèce', 'grecia'],
    'HR': ['hrvatska', 'kroatien'],
    'SI': ['slovenija', 'slowenien'],
    'RO': ['rumänien', 'roumanie', 'rumania'],
    'BG': ['bulgarien'],
    'TR': ['türkiye', 'turkiye', 'türkei'],
    'KR': ['south korea', 'republic of korea'],
    'AE': ['uae', 'u.a.e', 'united arab emirates'],
    'CN': ['mainland china', 'prc'],
    'HK': ['hong kong'],
    'ZA': ['south africa', 'rsa', 'suid-afrika'],
    'NZ': ['aotearoa'],
    'MX': ['méxico'],
    'BR': ['brasil'],
    'CA': ['kanada'],
    'JP': ['japan', 'japon', 'giappone'],
    'CZ_': [],
}
SKIP_NAMES = {'georgia', 'jersey', 'guernsey', 'chad', 'jordan', 'turkey', 'china', 'niger', 'mali', 'togo', 'oman', 'peru', 'iran', 'cuba', 'india', 'israel', 'monaco', 'guinea', 'dominica', 'panama', 'kosovo'}
# skipped names are still accepted when written with a clear country context below
NAME2CODE: list[tuple[str, str]] = []
for c in ISO:
    names = {c['name'].lower()} | {a.lower() for a in c.get('alt', []) if a}
    if c.get('official'):
        names.add(c['official'].lower())
    for n in names:
        NAME2CODE.append((n, c['code']))
for code, al in EXTRA.items():
    if code in CODES:
        for n in al:
            NAME2CODE.append((n, code))
NAME2CODE = sorted(set(NAME2CODE), key=lambda x: -len(x[0]))
SAFE_AMBIG = {'china', 'india', 'israel', 'peru', 'oman', 'cuba', 'iran', 'monaco', 'panama', 'kosovo', 'turkey'}  # accepted when capitalised in source text
NAME_RE = [(re.compile(r'(?<![\w-])' + re.escape(n) + r'(?![\w-])', re.I if n not in SKIP_NAMES else 0), n, code) for n, code in NAME2CODE if n not in SKIP_NAMES or n in SAFE_AMBIG]
# case-sensitive capitalised forms for the ambiguous-but-common names
NAME_RE = [(re.compile(r'(?<![\w-])' + re.escape(n.title()) + r'(?![\w-])') if n in SAFE_AMBIG else rx, n, code) for rx, n, code in NAME_RE]

SHIP_WORDS = re.compile(r'\b(ship|ships|shipped|shipping|deliver|delivers|delivered|delivery|deliveries|dispatch|post to|send to|we send|versand|versenden|versendet|liefern|lieferung|lieferbar|livraison|livrons|livrer|expédi\w*|envío|envios|envíos|enviamos|envio|verzend\w*|leveren|levering|spedi\w*|consegn\w*|frakt|leverans|skickar|wysył\w*|dostaw\w*|entrega\w*|doprav\w*|doruč\w*)', re.I)
NEG = re.compile(r"\b(not|n't|cannot|unable|no longer|never|nicht|kein\w*|pas|niet|geen|non|inte|nie)\b|\bno (shipping|delivery|international)\b|\bdo(es)? not\b|\bwe (don't|do not)\b", re.I)
EXCEPT = re.compile(r'\b(except|excluding|excludes|exclusion|with the exception of|other than|apart from|außer|ausgenommen|sauf|excepto|excepté|behalve|tranne|utom)\b', re.I)
FROM_CTX = re.compile(r'(\bfrom|based in|located in|made in|warehouse\w*( in)?|headquartered in|aus|depuis|desde|vanuit|da|från|z|origin\w*|return\w*( to)?|ret\w+ address)\s+(the\s+)?$', re.I)
WORLD = re.compile(r'\b(worldwide|world-wide|world wide|all over the world|anywhere in the world|around the world|across the (globe|world)|every country|all countries|to any country|globally|global shipping|weltweit|in die ganze welt|dans le monde entier|partout dans le monde|a todo el mundo|en todo el mundo|in tutto il mondo|wereldwijd|hela världen|över hela världen|na cały świat|do całego świata|para todo o mundo|celosvětově)\b', re.I)
INTL = re.compile(r'\b(international(ly)?( shipping| delivery| orders| customers| destinations)?|internationale[rn]? versand|international|à l\'international|internacional\w*|internazional\w*|internationaal)\b', re.I)
REGION_PATTERNS = [
    ('EU', re.compile(r'\b(european union|eu(-| )?(countries|member states|länder|land|zone|wide)|within the eu|in the eu|to the eu|all eu|whole eu|the eu\b|eu\b|europäische union|union européenne|unión europea|unione europea|europese unie|unia europejska|\beu-?\b)', re.I)),
    ('EEA', re.compile(r'\b(eea|european economic area|ewr)\b', re.I)),
    ('EUROPE', re.compile(r'\b(europe|european countries|europa|l\'europe|across europe|all of europe|ganz europa|toute l\'europe|toda europa)\b', re.I)),
    ('NA', re.compile(r'\b(north america|nordamerika|amérique du nord)\b', re.I)),
    ('NORDICS', re.compile(r'\b(nordic countries|nordics|scandinavia|norden|skandinavien)\b', re.I)),
    ('GCC', re.compile(r'\b(gcc countries|gulf countries)\b', re.I)),
    ('LATAM', re.compile(r'\b(latin america|latinoamérica|américa latina)\b', re.I)),
]
LINK_RE = re.compile(r'(ship|deliver|versand|liefer|livraison|envio|envío|spedizion|verzend|frakt|leverans|wysy|dostaw|doprav|zasil|lieferung)', re.I)
# second-tier pages that often carry the shipping rules (terms, FAQ, AGB, CGV, imprint...)
LINK_RE2 = re.compile(r'(terms|conditions|\bagb\b|/agb|\bcgv\b|/cgv|faq|frequently|impressum|imprint|legal|mentions|condiciones|t[ée]rminos|voorwaarden|villkor|regulamin|obchodn|condizioni|vop\b|allgemeine|kaufbedingungen|bedingungen|help|hilfe|aide|ayuda)', re.I)


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%S%z')


def log(rec):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        with open(LOG, 'a') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')


# ---------- robots ----------
def robots(s, base):
    rules = {'delay': 0.4, 'dis': []}
    try:
        r = s.get(urljoin(base, '/robots.txt'), timeout=12)
        if r.status_code == 200:
            applies = False
            for raw in (r.text or '').splitlines():
                line = raw.split('#', 1)[0].strip()
                if not line:
                    continue
                low = line.lower()
                if low.startswith('user-agent:'):
                    applies = line.split(':', 1)[1].strip() == '*'
                elif applies and low.startswith('disallow:'):
                    p = line.split(':', 1)[1].strip()
                    if p:
                        rules['dis'].append(p)
                elif applies and low.startswith('crawl-delay:'):
                    try:
                        rules['delay'] = max(0.4, float(line.split(':', 1)[1].strip()))
                    except ValueError:
                        pass
    except Exception:
        pass
    return rules


def ok(rules, url):
    p = urlparse(url).path or '/'
    for d in rules['dis']:
        d2 = d.split('*', 1)[0]
        if d2 and p.startswith(d2) and ('*' not in d or d2 not in ('/',)):
            return False
    return True


class Fetch:
    def __init__(self, base):
        self.s = cr.Session(impersonate='chrome')
        self.base = base
        self.rules = robots(self.s, base)
        self.last = 0.0
        self.n = 0
        self.deadline = time.time() + 360  # per-shop budget

    def wait(self):
        if self.rules['delay'] > 30 or time.time() > self.deadline:
            raise TimeoutError('crawl-delay over 30 s or shop budget used')
        d = self.rules['delay'] - (time.time() - self.last)
        if d > 0:
            time.sleep(d)
        self.last = time.time()
        self.n += 1

    def get(self, url, force=False, **kw):
        # force: the checkout probe only (the maintainer asked for the shops' real checkout pages, read the
        # same way a shopper's checkout test does: one cart line, one checkout page, no order)
        if not force and not ok(self.rules, url):
            return 'robots'
        try:
            self.wait()
        except TimeoutError as e:
            return e
        try:
            return self.s.get(url, timeout=kw.pop('timeout', 20), headers={'Accept-Language': 'en-US,en;q=0.9', **kw.pop('headers', {})}, allow_redirects=True, **kw)
        except Exception as e:
            return e

    def post(self, url, body, headers, force=False, form=None):
        if not force and not ok(self.rules, url):
            return 'robots'
        try:
            self.wait()
        except TimeoutError as e:
            return e
        try:
            if form is not None:
                return self.s.post(url, data=form, timeout=25, headers=headers, allow_redirects=False)
            return self.s.post(url, data=json.dumps(body), timeout=25, headers={'Content-Type': 'application/json', 'Accept': 'application/json', **headers})
        except Exception as e:
            return e


def good(r):
    return not isinstance(r, (str, Exception)) and getattr(r, 'status_code', 0) == 200


# ---------- WooCommerce Store API ----------
PICKUP = re.compile(r'pickup|pick_up|collect|abhol|retrait', re.I)


CHECKOUT_PATHS = ['checkout/', 'kasse/', 'afrekenen/', 'commande/', 'finalizar-compra/', 'cassa/', 'kassa/', 'zamowienie/', 'pokladna/', 'checkout-2/', 'finalizar-pedido/', 'paiement/']


def woo_probe(f: Fetch, base):
    """Countries offered in the shop's own checkout 'Ship to' list (classic select or block wcSettings),
    with one shippable product in the cart. A full ~250-country list is the WooCommerce default and is
    NOT used as evidence (zones may still be narrower); only a restricted list counts."""
    from urllib.parse import unquote
    api = urljoin(base, 'wp-json/wc/store/v1/')
    r = f.get(api + 'products?per_page=30&stock_status=instock', headers={'Accept': 'application/json'})
    if not good(r):
        return None, f'products {getattr(r, "status_code", r)}', ''
    try:
        prods = [p for p in r.json() if p.get('type') == 'simple' and p.get('is_purchasable') and p.get('is_in_stock')]
    except Exception:
        return None, 'products not json', ''
    if not prods:
        return None, 'no simple in-stock product', ''
    r = f.get(api + 'cart', headers={'Accept': 'application/json'})
    if not good(r):
        return None, f'cart {getattr(r, "status_code", r)}', ''
    H = {'Nonce': r.headers.get('nonce') or ''}
    shippable = False
    for p in prods[:8]:
        r = f.post(api + 'cart/add-item', {'id': p['id'], 'quantity': 1}, H)
        if isinstance(r, (str, Exception)) or r.status_code not in (200, 201):
            continue
        try:
            j = r.json()
        except Exception:
            continue
        if j.get('needs_shipping'):
            shippable = True
            break
        for it in j.get('items', []):
            f.post(api + 'cart/remove-item', {'key': it['key']}, H)
    if not shippable:
        return None, f'no shippable product (digital shop?) {min(len(prods), 8)} tried', ''
    paths = list(CHECKOUT_PATHS)
    # the shop's own checkout URL: homepage wc_add_to_cart_params.cart_url -> cart page checkout button
    r = f.get(base)
    if good(r):
        m = re.search(r'"cart_url"\s*:\s*"([^"]+)"', r.text or '')
        if m:
            cu = m.group(1).replace('\\/', '/')
            rc = f.get(cu)
            if good(rc):
                m2 = re.search(r'<a[^>]+href="([^"]+)"[^>]*class="[^"]*checkout-button', rc.text or '') or re.search(r'class="[^"]*checkout-button[^"]*"[^>]*href="([^"]+)"', rc.text or '')
                if m2:
                    paths.insert(0, m2.group(1))
    for path in paths:
        u = urljoin(base, path)
        r = f.get(u)
        if not good(r):
            continue
        h = r.text or ''
        codes = None
        m = re.search(r'<select[^>]*name="shipping_country"[^>]*>(.*?)</select>', h, re.S)
        mh = re.search(r'<input[^>]*type="hidden"[^>]*name="shipping_country"[^>]*value="([A-Z]{2})"[^>]*readonly', h)
        if m:
            codes = re.findall(r'<option value="([A-Z]{2})"', m.group(1))
        elif mh:
            codes = [mh.group(1)]  # WooCommerce renders a single allowed ship-to country as a fixed field
        else:
            m = re.search(r"wcSettings\s*=\s*(?:wcSettings\s*\|\|\s*)?JSON\.parse\(\s*decodeURIComponent\(\s*'([^']+)'", h)
            if m:
                try:
                    ws = json.loads(unquote(m.group(1)))
                    sc = ws.get('shippingCountries') or (ws.get('countryData') and {k: 1 for k, v in ws['countryData'].items() if v.get('allowShipping')})
                    if isinstance(sc, dict):
                        codes = [k for k in sc if re.fullmatch(r'[A-Z]{2}', k)]
                except Exception:
                    codes = None
        if codes is None:
            if 'woocommerce' in h.lower() and ('checkout' in path or 'kasse' in path):
                return None, f'checkout {path} without a ship-to list', u
            continue
        codes = sorted(set(codes) & set(CODES))
        if not codes:
            return None, 'empty ship-to list', u
        if len(codes) >= 200:
            return None, f'default all-countries list ({len(codes)}), not used', u
        return codes, f'{len(codes)} countries in checkout ship-to list', u
    return None, 'no checkout page found', ''



# Store API shipping-rate probe: with one shippable product already in the guest cart, set only the
# ship-to country (no order, no email) and read the rates the shop's own zones return. Pickup rates
# are ignored. Rates for every remote test country (Mongolia, Bolivia, Kenya, Iceland) mean a zone
# covers 'everywhere else' -> worldwide; otherwise only the countries that got a rate are listed.
RATE_TESTS = [('US', 'NY', '10001'), ('GB', '', 'SW1A 1AA'), ('DE', '', '10115'), ('MN', '', '15160'), ('BO', '', ''), ('KE', '', '00100'), ('IS', '', '101'),
              ('NL', '', '1012 AB'), ('FR', '', '75001'), ('ES', '', '28001'), ('IT', '', '00184'), ('CH', '', '8001'), ('CA', 'ON', 'M5V 2T6'),
              ('AU', 'NSW', '2000'), ('ZA', 'GP', '2000'), ('BR', 'SP', '01310-100'), ('JP', 'JP13', '100-0001')]
REMOTE = {'MN', 'BO', 'KE', 'IS'}


def woo_rates(f: Fetch, base, home=''):
    api = urljoin(base, 'wp-json/wc/store/v1/')
    r = f.get(api + 'cart', headers={'Accept': 'application/json'})
    if not good(r):
        return None, None, 'rates: cart unavailable'
    try:
        if not r.json().get('needs_shipping'):
            return None, None, 'rates: cart has no shippable item'
    except Exception:
        return None, None, 'rates: cart not json'
    H = {'Nonce': r.headers.get('nonce') or ''}
    tests = list(RATE_TESTS)
    if home and home in CODES and home not in {t[0] for t in tests}:
        tests.insert(0, (home, '', ''))
    got, tried, errs = [], [], 0
    for cc, st, pc in tests:
        a = {'country': cc, 'state': st, 'postcode': pc, 'city': 'Test', 'address_1': '1 Main Street', 'first_name': '', 'last_name': ''}
        rr = f.post(api + 'cart/update-customer', {'shipping_address': a, 'billing_address': a}, H)
        if isinstance(rr, (str, Exception)):
            break
        if rr.status_code != 200:
            errs += 1
            continue
        try:
            rates = [x for pk in rr.json().get('shipping_rates') or [] for x in pk.get('shipping_rates') or []]
        except Exception:
            continue
        tried.append(cc)
        if any(not PICKUP.search((x.get('method_id') or '') + ' ' + (x.get('name') or '')) for x in rates):
            got.append(cc)
    if not tried:
        return None, None, f'rates: no country accepted ({errs} errors)'
    world = REMOTE <= set(got)
    return sorted(got), world, f'rates for {len(got)} of {len(tried)} test countries' + (' incl. Mongolia, Bolivia, Kenya, Iceland' if world else '')


# ---------- policy text ----------
def page_text(html):
    soup = BeautifulSoup(html or '', 'html.parser')
    for t in soup(['script', 'style', 'noscript', 'select', 'option', 'svg', 'form', 'iframe']):
        t.decompose()
    for t in soup.find_all(attrs={'class': re.compile(r'locali[sz]|country|currency|language|lang-switch|selector', re.I)}):
        t.decompose()
    for t in soup.find_all(['br', 'p', 'div', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'td', 'th', 'section', 'article', 'table', 'ul', 'ol', 'dt', 'dd', 'header', 'footer', 'nav', 'title']):
        t.insert_after('\n')
    return re.sub(r'[ \t\r\f\v]+', ' ', soup.get_text(''))


ABBR = [(re.compile(r'\bU\.\s?S\.(\s?A\.)?', re.I), 'USA'), (re.compile(r'\bU\.\s?K\.', re.I), 'UK'), (re.compile(r'\bU\.\s?A\.\s?E\.', re.I), 'UAE'),
        (re.compile(r'\b(e\.g|i\.e|z\.\s?B|bzw|etc|approx|incl|excl|inkl|ca|no|nr|St|Mt)\.', re.I), lambda m: m.group(1))]


def sentences(text):
    for rx, rep in ABBR:
        text = rx.sub(rep, text)
    for block in text.split('\n'):
        block = block.strip()
        if 8 <= len(block) <= 1500:
            for snt in re.split(r'(?<=[.!?])\s+', block):
                if 8 <= len(snt) <= 600:
                    yield snt


def names_in(s):
    found, spans = [], []
    for rx, n, code in NAME_RE:
        for m in rx.finditer(s):
            a, b = m.span()
            if any(a < y and b > x for x, y in spans):
                continue
            pre = s[max(0, a - 28):a]
            far = s[max(0, a - 90):a].lower()
            fm = list(re.finditer(r'\b(from|aus|depuis|desde|vanuit|från|based in|located in|warehouse|fulfil+ment cent(er|re))\b', far))
            if FROM_CTX.search(pre) or (fm and not re.search(r'\b(to|nach|vers|à|hacia|naar|till|into|within|in die|innerhalb)\b', far[fm[-1].end():])):
                spans.append((a, b))
                continue
            post = s[b:b + 16].lower()
            if re.match(r"\s*(post|postal|mail|parcel|courier|express|dollars?|pounds?|time|standard time|made|grown|roasted)\b", post) or n in ('jersey',) or s[max(0, a - 4):a].lower() == 'new ':
                spans.append((a, b))
                continue
            spans.append((a, b))
            found.append((a, code))
    return [c for _a, c in sorted(found)]


PARTIAL_WORLD = re.compile(r'\b(most|many|numerous|several|selected|select|certain|some|various|over \d+|more than \d+|\d+\+?|99%? of( all)?)\s+(other\s+)?(countries|destinations|locations)', re.I)
NEG_SHIP_TO = re.compile(r"(not|n't|cannot|unable to|no longer)\s+(currently\s+|yet\s+|able to\s+)?(ship|deliver|send|offer (shipping|delivery))\w*\s+(to|in|into)\b", re.I)
OUTSIDE = re.compile(r"\b(outside( of)?|beyond|außerhalb|en dehors d[eu]|fuera de|buiten|utanför|poza)\b", re.I)
NEG_INTL = re.compile(r"(not|n't|no|cannot|unable to)\s+(currently\s+)?(offer\s+|provide\s+)?(ship\w*|deliver\w*)?\s*(international|internationally|overseas|abroad|worldwide|outside)", re.I)
SANCTION = re.compile(r'\b(sanction\w*|embargo\w*|restricted (countries|destinations))\b', re.I)


def parse_policy(text):
    out = {'countries': set(), 'except': set(), 'regions': set(), 'world': False, 'snips': []}
    no_intl = False
    only_stmt = False
    intl_strong = False
    for s in sentences(text):
        if not SHIP_WORDS.search(s):
            continue
        if s.rstrip().endswith('?') or re.match(r'\s*(do|does|can|will|could|are|is)\s+(you|we|they|it)\b', s, re.I):
            continue  # FAQ question, not a statement
        low = s.lower()
        if re.search(r'\b(return|returns|retour|rücksend|devoluc|reso)\w*\b', low) and not re.search(r'\bship', low):
            continue
        if SANCTION.search(s):
            for c in names_in(s[SANCTION.search(s).start():]):
                out['except'].add(c)
            continue
        neg = bool(NEG.search(s))
        if neg:
            if NEG_INTL.search(s):
                no_intl = True
            om = OUTSIDE.search(s)
            if om and NEG.search(s[:om.start()]):
                # "we do not ship outside the US" = the US only
                cs = names_in(s[om.end():])
                if cs:
                    out['countries'].update(cs)
                    if len(out['snips']) < 4:
                        out['snips'].append(s[:220])
                continue
            nm = NEG_SHIP_TO.search(s)
            if nm:
                for c in names_in(s[nm.end():]):
                    out['except'].add(c)
            continue
        em = EXCEPT.search(s)
        head, tail = (s[:em.start()], s[em.end():]) if em else (s, '')
        hit = False
        words = len(s.split())
        wm = WORLD.search(head)
        if wm and not PARTIAL_WORLD.search(head):
            out['world'] = True
            hit = True
        elif (wm or INTL.search(head) or PARTIAL_WORLD.search(head)) and words >= 4:
            out['regions'].add('INTL')
            hit = True
        for rg, rx in REGION_PATTERNS:
            if rx.search(head):
                out['regions'].add(rg)
                hit = True
        cs = names_in(head)
        if cs:
            out['countries'].update(cs)
            hit = True
            if re.search(r'\b(only|exclusively|nur|uniquement|solamente|únicamente|alleen|endast|wyłącznie)\b', low):
                only_stmt = True
        if 'INTL' in out['regions'] and re.search(r'\bavailable\b|\bwe (also )?(ship|deliver|offer)\b|\bships? (to|internationally|worldwide)\b', low):
            intl_strong = True
        if em:
            for c in names_in(tail):
                out['except'].add(c)
                hit = True
        if hit and len(out['snips']) < 4 and s[:220] not in out['snips']:
            out['snips'].append(s[:220])
    if only_stmt and not intl_strong:
        out['regions'].discard('INTL')
    # a country the shop names as a destination is never removed by an 'except' elsewhere
    # (e.g. 'EU (except Germany, Austria): ...' next to its own Germany line)
    out['except'] -= out['countries']
    if no_intl:
        # the shop says it does not ship internationally: drop worldwide / international claims
        out['world'] = False
        out['regions'].discard('INTL')
    out['countries'] -= out['except']
    return out


def policy_pages(f: Fetch, base, src):
    urls, urls2 = [], []
    if src.startswith('shopify'):
        urls.append(urljoin(base, '/policies/shipping-policy'))
        urls2.append(urljoin(base, '/policies/terms-of-service'))
    r = f.get(base)
    if good(r):
        soup = BeautifulSoup(r.text or '', 'html.parser')
        host = urlparse(r.url).netloc.lower().removeprefix('www.')
        for a in soup.find_all('a', href=True):
            href = a['href'].strip()
            label = (a.get_text(' ') or '') + ' ' + href
            tier = 1 if LINK_RE.search(label) else (2 if LINK_RE2.search(label) else 0)
            if not tier:
                continue
            u = urljoin(r.url, href).split('#')[0]
            h2 = urlparse(u).netloc.lower().removeprefix('www.')
            if h2 != host or u in urls or re.search(r'\.(pdf|jpg|png)$', u, re.I):
                continue
            if re.search(r'/(products?|collections?|cart|checkout|account|tracking|track)/', urlparse(u).path, re.I) and 'polic' not in u:
                continue
            (urls if tier == 1 else urls2).append(u)
    linked = len(urls)
    for path in (['pages/shipping', 'pages/shipping-policy', 'pages/shipping-information', 'pages/faq'] if src.startswith('shopify') else ['shipping/', 'shipping-policy/', 'delivery/', 'faq/']):
        if linked >= 2:
            break
        u = urljoin(base, path)
        if u not in urls:
            urls.append(u)
    f.home = r
    pages = [(r.url, r.text)] if good(r) else []  # the homepage itself (announcement bars, footers)
    seen = set()
    todo = [u for u in urls[:7] + urls2[:4] if not (u in seen or seen.add(u))]
    for u in todo:
        rr = f.get(u)
        if good(rr) and 'html' in (rr.headers.get('content-type') or ''):
            pages.append((rr.url, rr.text))
    return pages



# ---------- round 2 (2026-12-01): more evidence, still only the shop's own data ----------
def shopify_meta(f: Fetch, base):
    """Shopify's public /meta.json: ships_to_countries = the countries in the shop's own shipping zones
    ('*' = a 'Rest of world' zone), country = the store address. Not robots-disallowed."""
    r = f.get(urljoin(base, 'meta.json'), headers={'Accept': 'application/json'})
    if not good(r):
        return None
    try:
        j = r.json()
    except Exception:
        return None
    if not isinstance(j, dict) or 'myshopify_domain' not in j:
        return None
    return j


def shopify_digital(f: Fetch, base):
    """True when every variant of every product in /products.json has requires_shipping false."""
    r = f.get(urljoin(base, 'products.json?limit=250'), headers={'Accept': 'application/json'})
    if not good(r):
        return None, ''
    try:
        ps = r.json().get('products') or []
    except Exception:
        return None, ''
    vs = [v for p in ps for v in (p.get('variants') or [])]
    if not vs:
        return None, ''
    ship = sum(1 for v in vs if v.get('requires_shipping'))
    if ship:
        return False, f'{ship} of {len(vs)} variants need shipping'
    return True, f'all {len(vs)} variants of {len(ps)} products have requires_shipping=false'


CHALLENGE = re.compile(r'(cf-chl|challenge-platform|just a moment\.\.\.|attention required|cf-browser-verification|captcha|ddos-guard|sucuri website firewall|access denied|incapsula|perimeterx|px-captcha|are you a robot|verify you are human)', re.I)


def blocked_reason(f: Fetch):
    """Why the homepage could not be read: robots, blocked (403/429/challenge), unreachable or ''. """
    r = getattr(f, 'home', None)
    if r == 'robots':
        return 'robots'
    if isinstance(r, Exception) or r is None:
        return 'unreachable'
    if isinstance(r, str):
        return 'unreachable'
    if r.status_code in (401, 403, 429, 503) or (r.status_code == 200 and len(r.text or '') < 20000 and CHALLENGE.search((r.text or '')[:20000])):
        return 'blocked'
    if r.status_code >= 400:
        return f'http {r.status_code}'
    return ''


DIGITAL_ONLINE = re.compile(r"\b((instant|immediate|digital|electronic|online|automatic|email|e-mail)\s+(delivery|download|activation)|(instantly|digitally|electronically|immediately|automatically)\s+(delivered|sent)|delivered\s+(instantly\s+|digitally\s+|electronically\s+|immediately\s+)?(by|via|to your|per)\s+(e-?mail|inbox|whatsapp|telegram|sms)|(sent|delivered|emailed) to your (e-?mail|inbox|account)|download link|(no|without) (physical )?(shipping|delivery)( is)? (required|needed|involved)|nothing (will be |is )?shipped|(available|delivered|usable|accessible) (worldwide|world-wide|globally|from anywhere|anywhere in the world)|digital (product|item|good|download)s? only|qr code (by|via) e-?mail)\b", re.I)
DIGITAL_NAME = re.compile(r"\b(e-?sim|esims?|account|konto|licen[cs]e|licen[cs]ja|subscription|abonnement|abo\b|download|ebook|e-book|pdf|voucher|gift ?card|giftcard|ticket|tickets|entrada|course|kurs|curso|membership|mitgliedschaft|webinar|seminar|consultation|beratung|signal|indicator|expert advisor|\bea\b|template|preset|plugin|theme|software|key|klucz|hosting|vps|domain|vpn|data plan|top-?up|recharge|credit|tokens?|nft|digital)\b", re.I)
SERVICE_CATS = {'services', 'app', 'travel', 'legal & services', 'charity', 'education', 'media'}


def jsonld_countries(html):
    """addressCountry of the shop's own Organization/LocalBusiness address, and any
    OfferShippingDetails.shippingDestination countries, from JSON-LD."""
    addr, dest = set(), set()
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html or '', re.S | re.I):
        try:
            j = json.loads(m.group(1).strip())
        except Exception:
            continue
        def code_of(v):
            if isinstance(v, dict):
                v = v.get('name') or v.get('@id') or ''
            v = (v or '').strip()
            if re.fullmatch(r'[A-Za-z]{2}', v) and v.upper() in CODES:
                return v.upper()
            if v.upper() == 'UK':
                return 'GB'
            for n, c in NAME2CODE:
                if v.lower() == n:
                    return c
            return None
        def walk(o, parent=''):
            if isinstance(o, list):
                for x in o:
                    walk(x, parent)
            elif isinstance(o, dict):
                t = o.get('@type'); t = ' '.join(t) if isinstance(t, list) else (t or '')
                for k, v in o.items():
                    if k == 'addressCountry':
                        c = code_of(v)
                        if c:
                            (dest if parent == 'shippingDestination' else addr).add(c) if parent in ('shippingDestination', 'address') else None
                    else:
                        walk(v, k)
        walk(j)
    return addr, dest


def woo_base_country(html):
    from urllib.parse import unquote
    h = html or ''
    if 'baseLocation' not in h and 'baseLocation' not in unquote(h[:400000]):
        return None
    m = re.search(r'"baseLocation"\s*:\s*\{\s*"country"\s*:\s*"([A-Z]{2})', unquote(h))
    return m.group(1) if m and m.group(1) in CODES else None


NATIONWIDE = re.compile(r'\b(nationwide|nation-wide|countrywide|country-wide|landesweit|bundesweit|deutschlandweit|österreichweit|schweizweit|dans toute la france|en toute la france|en toda españa|a toda españa|in heel nederland|in tutta italia|hela sverige|i hela landet|po celej polsce|po celé čr)\b', re.I)


# ---------- listing shipsTo fallback ----------
def listing_fallback(shipsTo):
    t = (shipsTo or '').strip()
    if not t:
        return None
    out = parse_policy('We ship to ' + t + '.') if not SHIP_WORDS.search(t) else parse_policy(t)
    if re.fullmatch(r'[A-Z]{2}', t) and t in CODES:
        out['countries'].add(t)
    if t == 'UK':
        out['countries'].add('GB')
    return out


def shop_list():
    """Every listed shop (snapshot + extra confirmed listings, minus excluded ids), so a shop added a minute
    ago by add_shops.py can be read before the next index build. Dead shops (index siteStatus) are skipped."""
    snap = json.load(open(B / 'data' / 'listings_snapshot.json'))
    L = list(snap['businesses'])
    have = {x['id'] for x in L}
    ex = B / 'data' / 'extra_confirmed_listings.json'
    if ex.exists():
        for b in json.load(open(ex)).get('businesses') or []:
            if b.get('id') and b['id'] not in have:
                L.append(b); have.add(b['id'])
    excl = set(json.load(open(B / 'data' / 'excluded_ids.json')))
    uc = B / 'data' / 'excluded_unconfirmed_ids.json'
    if uc.exists():
        u = json.load(open(uc))
        excl |= set(u['ids'] if isinstance(u, dict) else u)
    status = {}
    try:
        for d in json.load(open(B / 'app' / 'data' / 'search-index.json'))['docs']:
            status[d['id']] = d.get('siteStatus')
    except Exception:
        pass
    shops = []
    for d in L:
        if d['id'] in excl or status.get(d['id']) == 'dead':
            continue
        cf = B / 'crawl' / 'products' / f"{d['id']}.json"
        src, base, cj = '', '', {}
        if cf.exists():
            try:
                cj = json.load(open(cf))
                src, base = cj.get('src') or '', cj.get('base') or ''
            except Exception:
                pass
        site = d.get('website') or ''
        if not base:
            p = urlparse(site if '://' in site else 'https://' + site)
            base = f'{p.scheme}://{p.netloc}/' if p.netloc else ''
        if not base:
            continue
        cat = d.get('category'); cat = (cat.get('name') if isinstance(cat, dict) else cat) or ''
        priced, titles = 0, []
        if cf.exists():
            try:
                priced = sum(1 for it in (cj.get('items') or []) if len(it) > 6 and it[6])
                titles = [it[0] for it in (cj.get('items') or []) if len(it) > 6 and it[6] and it[0]][:40]
            except Exception:
                pass
        shops.append({'id': d['id'], 'name': (d.get('name') or '').strip(), 'base': base, 'src': src, 'shipsTo': d.get('shipsTo') or '', 'cc': ((d.get('country') or {}).get('code') or ''), 'cat': cat, 'priced': priced, 'titles': titles})
    return shops


# ---------- round 3 (2026-12-01, the maintainer): the shop's real checkout country list ----------
# Shopify: one in-stock shippable variant via POST /cart/add.js, then GET /checkout (an unpaid session, as
# a shopper's checkout test; no contact, address or payment entered, no order). The checkout page carries
# meta[name=serialized-graphql] -> shop.shippingCountries, the exact list in the 'Country/Region'
# dropdown (it is the same in every market locale tested), and the rendered <select name="countryCode">.
# This is what a buyer can actually choose, so it wins over every other source. ~220+ countries = worldwide.
WORLD_MIN = 220
NOT_COUNTRY = {'AQ', 'BV', 'HM'}


def _shopify_ck_parse(h):
    import html as _h
    codes = None
    m = re.search(r'name="serialized-graphql" content="([^"]*)"', h)
    if m:
        try:
            g = json.loads(_h.unescape(m.group(1)))
            for v in g.values():
                if isinstance(v, dict) and isinstance(v.get('shop'), dict) and isinstance(v['shop'].get('shippingCountries'), list):
                    codes = [c.get('value') for c in v['shop']['shippingCountries'] if isinstance(c, dict)]
                    break
        except Exception:
            codes = None
    if codes is None:
        m = re.search(r'<select[^>]*name="countryCode"[^>]*>(.*?)</select>', h, re.S)
        if m:
            codes = re.findall(r'value="([A-Z]{2})"', m.group(1))
    if codes is None:
        return None
    return sorted({c for c in codes if isinstance(c, str) and c in CODES})


def shopify_checkout(f: Fetch, base, meta=None):
    out = {'platform': 'shopify', 'codes': None, 'status': 'fail', 'note': '', 'at': now()}
    r = f.get(urljoin(base, 'products.json?limit=250'), headers={'Accept': 'application/json'})
    vid = None
    if good(r):
        try:
            for p in r.json().get('products') or []:
                for v in p.get('variants') or []:
                    if v.get('available') and v.get('requires_shipping'):
                        vid = v['id']; break
                if vid:
                    break
        except Exception:
            pass
    if not vid:
        out['note'] = 'no in-stock shippable variant in products.json' + ('' if good(r) else f' ({getattr(r, "status_code", r)})')
        return out
    r = f.post(urljoin(base, 'cart/add.js'), {'items': [{'id': vid, 'quantity': 1}]}, {}, force=True)
    if isinstance(r, (str, Exception)) or r.status_code != 200:
        out['note'] = f'cart/add.js {getattr(r, "status_code", type(r).__name__)}'
        if not isinstance(r, (str, Exception)) and r.status_code in (403, 429):
            out['status'] = 'blocked'
        return out
    r = f.get(urljoin(base, 'checkout'), force=True, timeout=30)
    try:
        f.post(urljoin(base, 'cart/clear.js'), {}, {}, force=True)
    except Exception:
        pass
    if isinstance(r, (str, Exception)):
        out['note'] = f'checkout {type(r).__name__}'
        return out
    u = str(r.url)
    h = r.text or ''
    if r.status_code in (401, 403, 429) or '/checkpoint' in u or '/challenge' in u or (CHALLENGE.search(h[:30000]) and 'serialized-graphql' not in h):
        out['status'] = 'blocked'
        out['note'] = f'checkout shows a challenge / captcha ({r.status_code}), not bypassed'
        return out
    if '/password' in u:
        out['note'] = 'store password page'
        return out
    if '/checkouts/' not in u:
        out['note'] = f'checkout redirected to {urlparse(u).path[:40]} ({r.status_code})'
        return out
    codes = _shopify_ck_parse(h)
    if not codes:
        out['note'] = 'checkout page without a country list'
        return out
    out.update(codes=codes, status='ok', note=f'{len(codes)} countries in the checkout Country/Region list')
    # Shopify Markets: the checkout list can be scoped to the buyer's market. When the zones name countries
    # the first checkout did not offer, re-open checkout with the storefront set to such a country
    # (the theme's own /localization form, as a shopper switching country) and add what it offers.
    if meta is not None and len(codes) < WORLD_MIN:
        z = {c for c in (meta.get('ships_to_countries') or []) if c in CODES}
        miss = sorted(z - set(codes), key=lambda c: (c not in ('US', 'GB', 'DE', 'CA', 'AU', 'FR'), c))
        tried = []
        for cc in miss[:6]:
            if cc in codes or len(tried) >= 3:
                continue
            tried.append(cc)
            f.post(urljoin(base, 'localization'), None, {}, force=True, form={'form_type': 'localization', '_method': 'put', 'country_code': cc, 'return_to': '/'})
            ra = f.post(urljoin(base, 'cart/add.js'), {'items': [{'id': vid, 'quantity': 1}]}, {}, force=True)
            if isinstance(ra, (str, Exception)) or ra.status_code != 200:
                break
            r2 = f.get(urljoin(base, 'checkout'), force=True, timeout=30)
            f.post(urljoin(base, 'cart/clear.js'), {}, {}, force=True)
            if isinstance(r2, (str, Exception)) or '/checkouts/' not in str(r2.url):
                continue
            c2 = _shopify_ck_parse(r2.text or '') or []
            if set(c2) - set(codes):
                codes = sorted(set(codes) | set(c2))
        if tried:
            out['marketsTried'] = tried
            out.update(codes=codes, note=f'{len(codes)} countries in the checkout Country/Region list (storefront country also set to {",".join(tried)})')
    if meta is not None:
        z = [c for c in (meta.get('ships_to_countries') or []) if isinstance(c, str)]
        zc = {c for c in z if c in CODES}
        if '*' in z:
            out['zones'] = {'rest_of_world': True, 'n': len(zc), 'checkoutWorldwide': len(codes) >= WORLD_MIN}
        else:
            out['zones'] = {'n': len(zc), 'onlyCheckout': sorted(set(codes) - zc), 'onlyZones': sorted(zc - set(codes))}
    return out


def other_checkout(f: Fetch, base):
    """Non-Shopify / non-Woo shops: a checkout or cart page that renders a shipping-country <select>
    without a cart (robots honoured, nothing posted). None when no such page."""
    for path in ['checkout', 'checkout/', 'cart', 'basket', 'kosik', 'warenkorb']:
        r = f.get(urljoin(base, path))
        if not good(r):
            continue
        h = r.text or ''
        for m in re.finditer(r'<select[^>]*(?:name|id)="([^"]*countr[^"]*)"[^>]*>(.*?)</select>', h, re.S | re.I):
            # only a shipping-country list counts; a generic billing/address list says nothing about delivery
            if 'ship' not in m.group(1).lower() and 'deliver' not in m.group(1).lower():
                continue
            codes = sorted(set(re.findall(r'value="([A-Z]{2})"', m.group(2))) & set(CODES))
            if codes:
                return {'platform': 'other', 'codes': codes, 'status': 'ok', 'url': str(r.url), 'note': f'{len(codes)} countries in {path} {m.group(1)} list', 'at': now()}
    return None


def apply_checkout(rec, ck, base):
    """The checkout list replaces every other source. The earlier result is kept in rec['prev']."""
    codes = ck['codes']
    prev = {k: rec.get(k) for k in ('level', 'source', 'worldwide')}
    prev['countries'] = list(rec.get('countries') or [])
    prev['regions'] = list(rec.get('regions') or [])
    if rec.get('source') != 'checkout':
        rec['prev'] = prev
    world = len(codes) >= WORLD_MIN
    rec.update(level='worldwide' if world else 'country', source='checkout', countries=codes, regions=[], worldwide=world)
    # Shopify lists US territories (PR, GU, VI, AS, MP, FM, MH, PW, UM) as US states, not as countries
    terr = {'PR', 'GU', 'VI', 'AS', 'MP', 'FM', 'MH', 'PW', 'UM'} if 'US' in codes and ck.get('platform') == 'shopify' else set()
    rec['except'] = sorted(set(CODES) - set(codes) - NOT_COUNTRY - terr) if world else []
    rec['url'] = ck.get('url') or base
    rec['checkout'] = {k: ck[k] for k in ('platform', 'at') if k in ck}
    rec['checkout']['n'] = len(codes)
    if ck.get('zones'):
        rec['checkout']['zones'] = ck['zones']
    rec['evidence'] = [f"the shop's checkout Country/Region list: {len(codes)} countries" + (' (worldwide)' if world else ': ' + ', '.join(codes)[:200])]
    rec.pop('blocked', None)
    return rec


# ---------- 2026-12-02: text evidence never sets countries ----------
TRUSTED_SOURCES = {'checkout', 'woo-checkout', 'shopify-zones', 'woo-rates', 'manual-override', 'digital-service', 'digital-digital'}
TEXT_SOURCES = {'policy-text', 'listing', 'shop-address'}


def demote_text(rec):
    """A record whose countries came from text (policy page, listing words, postal address) becomes unknown.
    The old result is kept under rec['unverified'] for the audit only. Returns True when it changed."""
    if not rec or rec.get('source') not in TEXT_SOURCES:
        return False
    rec['unverified'] = {k: rec.get(k) for k in ('level', 'source', 'worldwide', 'countries', 'regions', 'except', 'url', 'evidence', 'at')}
    rec.update(level='none', source='', countries=[], regions=[], worldwide=False)
    rec['except'] = []
    rec['url'] = ''
    rec['evidence'] = []
    rec['demotedAt'] = now()
    return True


EW_UA = 'BitcoinListingsBot/1.0 (+https://bitcoinlistings.org)'


def easywebshop_checkout(base):
    """EasyWebshop: put one product in the cart (POST /cart, as the shop's own Add-to-cart form does), then read
    the cart page's shipping-estimate Country list (select[name=shipping_country], 'Schatting van verzendkosten').
    That list is the shop's configured delivery countries; the checkout address dropdown (~250) is a generic address
    list and says nothing about delivery. Honest user agent, one product, one cart, 5 s between requests,
    nothing submitted beyond Add to cart, no order, no payment. Returns the checkout dict or None (not EasyWebshop)."""
    s = cr.Session(headers={'User-Agent': EW_UA, 'Accept-Language': 'en-US,en;q=0.9'})
    out = {'platform': 'easywebshop', 'codes': None, 'status': 'fail', 'note': '', 'at': now(), 'url': urljoin(base, 'cart')}

    def get(u, **kw):
        time.sleep(5)
        try:
            return s.get(u, timeout=25, **kw)
        except Exception as e:
            return e

    r = get(base)
    if isinstance(r, Exception) or r.status_code != 200:
        return None
    if 'easywebshop' not in (r.text or '').lower():
        return None
    if r.status_code == 429 or 'temporarily limited' in r.text:
        out['status'] = 'blocked'; out['note'] = 'rate limited (429)'; return out
    seen, queue, prod = set(), [], None
    pages = [r] + []
    def details(resp):
        return [urljoin(str(resp.url), h) for h in re.findall(r'href="([^"#]*?/detail/[^"#]+)"', resp.text or '')]
    def cats(resp):
        hs = re.findall(r'href="(/[^"#?]+)"', resp.text or '')
        bad = ('/account', '/cart', '/contact', '/info', '/lang', '/search', '/privacy', '/terms', '/img', '/shops/', '/page/', '/http/', '/ajax', '/checkout', '/detail/')
        return [urljoin(str(resp.url), h) for h in hs if not any(b in h for b in bad)]
    todo = [urljoin(base, 'webshop')] + [u for u in cats(r) if u.rstrip('/') != base.rstrip('/')]
    cur, tried = r, 0
    while True:
        for u in [u for u in details(cur) if u not in seen][:3]:
            seen.add(u)
            pr = get(u)
            if not isinstance(pr, Exception) and pr.status_code == 200 and re.search(r'<form[^>]*webshop_detailform', pr.text or ''):
                prod = pr; break
        if prod or tried >= 8:
            break
        nxt_u = next((u for u in todo if u not in seen), None)
        if not nxt_u:
            break
        seen.add(nxt_u); tried += 1
        nxt = get(nxt_u)
        if isinstance(nxt, Exception) or nxt.status_code != 200:
            continue
        cur = nxt
        todo = todo + [u for u in cats(cur) if u not in seen and u not in todo]
    if not prod:
        out['note'] = 'no product with an add-to-cart form found'; return out
    m = re.search(r'<form[^>]*webshop_detailform.*?</form>', prod.text, re.S)
    form = m.group(0)
    data = {}
    for n, v in re.findall(r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', form):
        data[n] = v
    for n, v in re.findall(r'<input[^>]*name="([^"]+)"[^>]*type="hidden"[^>]*value="([^"]*)"', form):
        data[n] = v
    data['amount'] = '1'
    for n, body in re.findall(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', form, re.S):
        vals = [v for v in re.findall(r'<option[^>]*value="([^"]+)"', body) if v]
        if vals:
            data[n] = vals[0]
    time.sleep(5)
    try:
        pr = s.post(urljoin(str(prod.url), '/cart'), data=data, timeout=25, allow_redirects=True)
    except Exception as e:
        out['note'] = f'add to cart {type(e).__name__}'; return out
    if pr.status_code == 429 or 'temporarily limited' in (pr.text or ''):
        out['status'] = 'blocked'; out['note'] = 'rate limited (429)'; return out
    h = pr.text or ''
    if 'shipping_country' not in h:
        cr_ = get(urljoin(base, 'cart'))
        h = '' if isinstance(cr_, Exception) else (cr_.text or '')
    m = re.search(r'<select[^>]*name="shipping_country"[^>]*>(.*?)</select>', h, re.S)
    if not m:
        out['note'] = 'cart without a shipping-estimate country list'; return out
    codes = sorted({c for c in re.findall(r'<option[^>]*value="([A-Z]{2})"', m.group(1)) if c in CODES})
    if not codes:
        out['note'] = 'empty shipping-estimate country list'; return out
    out.update(codes=codes, status='ok', note=f'{len(codes)} countries in the cart shipping-estimate list')
    return out


def run_one(shop, do_woo=True, old=None):
    f = Fetch(shop['base'])
    rec = {'at': now(), 'countries': [], 'regions': [], 'worldwide': False, 'except': [], 'level': 'none', 'source': '', 'url': '', 'evidence': [], 'notes': []}
    meta = None
    if not shop['src'].startswith('woo') and shop['src'] not in ('magento', 'shoptet', 'bigcommerce', 'vinoshipper'):
        meta = shopify_meta(f, shop['base'])
    if meta is not None:
        z = [c for c in (meta.get('ships_to_countries') or []) if isinstance(c, str)]
        codes = sorted({c for c in z if c in CODES})
        if '*' in z or codes:
            rec['source'] = 'shopify-zones'
            rec['url'] = urljoin(shop['base'], 'meta.json')
            rec['countries'] = codes
            rec['worldwide'] = '*' in z
            rec['level'] = 'worldwide' if '*' in z else 'country'
            rec['evidence'] = [('Shopify shipping zones: ' + ('Rest of world + ' if '*' in z else '') + ', '.join(codes))[:220]]
            rec['notes'].append(f'meta.json ships_to_countries {len(codes)}' + (' + *' if '*' in z else ''))
    ck = None
    if meta is not None or shop['src'].startswith('shopify'):
        ck = shopify_checkout(f, shop['base'], meta)
        rec['notes'].append('shopify checkout: ' + ck['note'])
    elif not shop['src'].startswith('woo'):
        ck = other_checkout(f, shop['base'])
        if not ck:
            ck = easywebshop_checkout(shop['base'])
        if ck:
            rec['notes'].append('checkout: ' + ck['note'])
    # 1. Woo zones
    fresh_woo = old and old.get('source') in ('woo-checkout', 'checkout') and (old.get('checkout') or {}).get('platform', 'woo') == 'woo' and old.get('at', '') >= time.strftime('%Y-%m-%d', time.localtime(time.time() - 14 * 86400))
    if fresh_woo and not do_woo:
        return dict(old)
    if do_woo and shop['src'].startswith('woo'):
        yes, note, wurl = woo_probe(f, shop['base'])
        rec['notes'].append('woo: ' + note)
        if yes:
            rec['countries'] = sorted(yes)
            rec['level'] = 'country'
            rec['source'] = 'checkout'
            rec['checkout'] = {'platform': 'woo', 'n': len(yes), 'at': now()}
            rec['url'] = wurl
            rec['evidence'].append('checkout ship-to list: ' + note)
        elif re.search(r'default all-countries|no checkout page|without a ship-to list|empty ship-to', note):
            if 'default all-countries' in note:
                rec['checkoutFull'] = {'platform': 'woo', 'note': note, 'at': now()}
            got, world, rnote = woo_rates(f, shop['base'], shop['cc'])
            rec['notes'].append(rnote)
            if got:
                rec['countries'] = got
                rec['worldwide'] = bool(world)
                rec['level'] = 'worldwide' if world else 'country'
                rec['source'] = 'woo-rates'
                rec['url'] = shop['base']
                rec['evidence'].append('WooCommerce shipping rates (Store API cart): ' + rnote + ': ' + ', '.join(got))
    # 2. policy text
    pol = {'countries': set(), 'except': set(), 'regions': set(), 'world': False, 'snips': []}
    purl = ''
    texts, htmls = [], []
    try:
        for u, html in policy_pages(f, shop['base'], shop['src']):
            txt = page_text(html)
            texts.append((u, txt)); htmls.append((u, html))
            p = parse_policy(txt)
            if p['countries'] or p['regions'] or p['world']:
                purl = purl or u
            pol['countries'] |= p['countries']; pol['except'] |= p['except']; pol['regions'] |= p['regions']
            pol['world'] = pol['world'] or p['world']; pol['snips'] += p['snips']
    except Exception as e:
        rec['notes'].append(f'policy error {type(e).__name__}')
    pol['countries'] -= pol['except']
    if rec['source'] == 'shopify-zones' and pol['except']:
        rec['except'] = sorted(set(pol['except']) - set(rec['countries']))
    if rec['level'] == 'none' and (pol['countries'] or pol['regions'] or pol['world']):
        rec['source'] = 'policy-text'
        rec['url'] = purl
        rec['countries'] = sorted(pol['countries'])
        rec['regions'] = sorted(pol['regions'] - ({'INTL'} if pol['world'] else set()))
        rec['worldwide'] = pol['world']
        rec['except'] = sorted(pol['except'])
        rec['level'] = 'worldwide' if pol['world'] else ('country' if pol['countries'] and not rec['regions'] else ('region' if rec['regions'] else 'country'))
        rec['evidence'] = pol['snips'][:4]
    # 3. listing text fallback
    if rec['level'] == 'none':
        lf = listing_fallback(shop['shipsTo'])
        if not (lf and (lf['countries'] or lf['regions'] or lf['world'])) and shop['cc'] in ('WW', 'EU'):
            # the listing's own country field is a region ("Worldwide" / "European Union")
            lf = {'countries': set(), 'except': set(), 'regions': {'EU'} if shop['cc'] == 'EU' else set(), 'world': shop['cc'] == 'WW', 'snips': []}
            shop = {**shop, 'shipsTo': 'listing country: ' + ('Worldwide' if shop['cc'] == 'WW' else 'European Union')}
        if lf and (lf['countries'] or lf['regions'] or lf['world']):
            rec['source'] = 'listing'
            rec['countries'] = sorted(lf['countries'])
            rec['regions'] = sorted(lf['regions'] - ({'INTL'} if lf['world'] else set()))
            rec['worldwide'] = lf['world']
            rec['except'] = sorted(lf['except'])
            rec['level'] = 'worldwide' if lf['world'] else 'region'
            rec['evidence'] = [shop['shipsTo'][:220]]
    # 4. digital goods / services: a distinct status, never 'ships to'
    if rec['level'] == 'none':
        dig, why, kind = None, '', 'digital'
        if meta is not None and meta.get('ships_to_countries') == []:
            d2, w2 = shopify_digital(f, shop['base'])
            if d2:
                dig, why = True, 'no Shopify shipping zones; ' + w2
        elif shop['src'].startswith('shopify') or meta is not None:
            d2, w2 = shopify_digital(f, shop['base'])
            if d2:
                dig, why = True, w2
        svc = shop.get('cat', '').lower()
        titles = shop.get('titles') or []
        dname = titles and sum(1 for t in titles if DIGITAL_NAME.search(t)) * 2 >= len(titles)
        said = any(DIGITAL_ONLINE.search(snt) and not NEG.search(snt) for _u, txt in texts for snt in sentences(txt))
        if not dig:
            wn = next((n for n in rec['notes'] if n.startswith('woo: no shippable product')), None)
            # WooCommerce reports needs_shipping=false for every product when the shop switched shipping
            # calculation off (shipping arranged separately), so this alone does not mean digital goods.
            if wn and (svc in ('services', 'travel', 'app', 'legal & services') or dname or said):
                dig, why = True, 'WooCommerce cart: ' + wn[5:].replace(' (digital shop?)', ' needs shipping:') + (', digital product names' if dname else '')
            elif wn:
                rec['notes'].append('woo cart needs no shipping but the products look physical: shipping not calculated at checkout')
        if not dig and meta is None and not shop['src'].startswith('woo') and svc in SERVICE_CATS - {'media'} and (not shop.get('priced') or dname or said):
            dig, why, kind = True, f"listing category {shop['cat']}" + ('' if shop.get('priced') else ', no priced products in the catalog') + (', digital product names' if dname and shop.get('priced') else '') + ', no shipping step found', 'service'
        if dig:
            online = None
            for u, txt in texts:
                for snt in sentences(txt):
                    if DIGITAL_ONLINE.search(snt) and not NEG.search(snt):
                        online = (u, snt[:220]); break
                if online:
                    break
            rec['level'] = 'digital'
            rec['source'] = 'digital-' + kind
            rec['worldwide'] = bool(online)
            rec['url'] = online[0] if online else ''
            rec['evidence'] = [why] + ([online[1]] if online else [])
    # 5. the shop's own address: 'ships within <country> (other destinations unknown)', a weak signal
    if rec['level'] == 'none':
        addr, src_a, snip = None, '', ''
        if meta is not None and meta.get('country') in CODES:
            addr, src_a = meta['country'], 'Shopify store address'
        for u, html in htmls:
            if addr:
                break
            wc = woo_base_country(html)
            if wc:
                addr, src_a = wc, 'WooCommerce store base location'
                break
            a1, dest = jsonld_countries(html)
            if dest:
                rec.update(level='country', source='policy-text', url=u, countries=sorted(dest), evidence=['JSON-LD shippingDestination: ' + ', '.join(sorted(dest))])
                break
            if len(a1) == 1:
                addr, src_a = next(iter(a1)), 'address in the shop\'s structured data'
        if not addr and shop['cc'] in CODES:
            # a postal address on the shop's own pages (footer, imprint, contact) that names the listing country
            for u, txt in texts:
                for line in txt.split('\n'):
                    line = line.strip()
                    if 10 <= len(line) <= 220 and re.search(r'\b\d{4,6}\b|\b[A-Z]{1,2}\d{1,2}[A-Z]? ?\d[A-Z]{2}\b', line) and re.search(r'(str(\.|aße|asse|eet)?|st\.|road|rd\.|avenue|ave\.|ulica|ul\.|rue|via|calle|straat|weg|gasse|cesta|náměstí|nám\.|ulice|\d+\s*,)', line, re.I):
                        hit = [code for rx, n, code in NAME_RE if code == shop['cc'] and rx.search(line)]
                        if hit:
                            addr, src_a = shop['cc'], "postal address on the shop's own page"
                            snip = line[:160]
                            break
                if addr:
                    break
        nat = None
        for u, txt in texts:
            for snt in sentences(txt):
                if NATIONWIDE.search(snt) and SHIP_WORDS.search(snt) and not NEG.search(snt):
                    nat = (u, snt[:220]); break
            if nat:
                break
        if rec['level'] == 'none' and addr and (not shop['cc'] or shop['cc'] == addr or (shop['cc'] == 'UK' and addr == 'GB')):
            rec['level'] = 'domestic'
            rec['source'] = 'shop-address' if not nat else 'policy-text'
            rec['countries'] = [addr]
            rec['url'] = nat[0] if nat else ''
            rec['evidence'] = [f'{src_a}: {addr}' + (f' ({snip})' if snip else '')] + ([nat[1]] if nat else [])
        elif rec['level'] == 'none' and addr:
            rec['notes'].append(f'address {addr} ({src_a}) differs from listing country {shop["cc"]}: not used')
    demote_text(rec)  # text (policy / listing words / address) never sets countries
    if ck and ck.get('codes'):
        rec = apply_checkout(rec, ck, shop['base'])
    elif ck and ck.get('status') == 'blocked':
        rec['checkoutBlocked'] = ck['note']
    if rec['level'] == 'none':
        b = blocked_reason(f)
        if b:
            rec['blocked'] = b
    rec['requests'] = f.n
    return rec


def load_overrides():
    """Manual ships-to overrides (data/shipping_overrides.json). Always win over probes."""
    try:
        raw = json.load(open(OVERRIDES))
    except FileNotFoundError:
        return {}
    shops = raw.get('shops') if isinstance(raw, dict) else None
    return shops if isinstance(shops, dict) else {}


def apply_overrides(data):
    """Write manual overrides into data; keep the previous probe under prev. Returns how many were applied."""
    n = 0
    for sid, spec in load_overrides().items():
        if not isinstance(spec, dict):
            continue
        rec = dict(data.get(sid) or {})
        if rec.get('source') != 'manual-override' and rec:
            rec['prev'] = {k: rec.get(k) for k in ('level', 'source', 'worldwide', 'countries', 'regions', 'url', 'evidence', 'at')}
        rec['countries'] = list(spec.get('countries') or [])
        rec['regions'] = list(spec.get('regions') or [])
        rec['worldwide'] = bool(spec.get('worldwide'))
        rec['except'] = list(spec.get('except') or [])
        rec['level'] = spec.get('level') or ('worldwide' if rec['worldwide'] else 'country')
        rec['source'] = 'manual-override'
        rec['url'] = spec.get('url') or rec.get('url') or ''
        rec['evidence'] = list(spec.get('evidence') or rec.get('evidence') or [])
        rec['at'] = rec.get('at') or now()
        rec['overrideAt'] = now()
        notes = list(rec.get('notes') or [])
        note = spec.get('note')
        if note and note not in notes:
            notes.append(note)
        rec['notes'] = notes
        data[sid] = rec
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ids', nargs='*')
    ap.add_argument('--new', action='store_true', help='only shops without a record')
    ap.add_argument('--stale-days', type=float, default=0, help='also redo records older than N days')
    ap.add_argument('--max', type=int, default=0)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--no-woo', action='store_true')
    ap.add_argument('--replace', action='store_true', help='a re-read without evidence replaces the old record (after a parser fix)')
    ap.add_argument('--budget-min', type=float, default=0, help='stop scheduling new shops after N minutes')
    a = ap.parse_args()
    data = json.load(open(OUT)) if OUT.exists() else {}
    n_dem = sum(1 for r in data.values() if demote_text(r))
    if n_dem:
        print(f'text-sourced records made unknown: {n_dem}', flush=True)
    ov = load_overrides()
    if ov:
        n_ov = apply_overrides(data)
        print(f'overrides {n_ov}', flush=True)
    shops = shop_list()
    if a.ids:
        shops = [s for s in shops if s['id'] in set(a.ids)]
    else:
        def due(s):
            r = data.get(s['id'])
            if not r:
                return True
            if a.stale_days:
                try:
                    t = time.mktime(time.strptime(r['at'][:19], '%Y-%m-%dT%H:%M:%S'))
                    return time.time() - t > a.stale_days * 86400
                except Exception:
                    return True
            return False
        if a.new or a.stale_days:
            shops = [s for s in shops if due(s)]
        # oldest first
        shops.sort(key=lambda s: (data.get(s['id']) or {}).get('at', ''))
    if ov:
        shops = [s for s in shops if s['id'] not in ov]
    if a.max:
        shops = shops[:a.max]
    t0 = time.time()
    print(f'shops {len(shops)}', flush=True)
    done = 0

    def save():
        if ov:
            apply_overrides(data)
        tmp = OUT.with_suffix('.tmp')
        json.dump(data, open(tmp, 'w'), ensure_ascii=False, indent=0, sort_keys=True)
        os.replace(tmp, OUT)

    def job(s):
        if a.budget_min and time.time() - t0 > a.budget_min * 60:
            return s, None
        return s, run_one(s, not a.no_woo, data.get(s['id']))

    if not shops:
        save()
        return

    with ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(job, s) for s in shops]
        for fu in as_completed(futs):
            try:
                s, rec = fu.result()
            except Exception as e:
                print('ERR', e, flush=True)
                continue
            if rec is None:
                continue
            old = data.get(s['id'])
            # never replace live evidence with a failed probe
            strong = ('country', 'region', 'worldwide')
            weaker = rec['level'] == 'none' or (rec['level'] in ('domestic', 'digital') and old and old.get('level') in strong)
            if not a.replace and weaker and old and old.get('level') not in (None, 'none') and old.get('source') != 'listing':
                old['lastTryAt'] = rec['at']
                old.setdefault('notes', [])
                rec = old
            with _lock:
                data[s['id']] = rec
                done += 1
                log({'id': s['id'], 'name': s['name'], **{k: rec[k] for k in ('level', 'source')}, 'n': len(rec['countries'])})
                if done % 10 == 0:
                    save()
            print(f"{done}/{len(shops)} {s['name'][:30]:30} {rec['level']:9} {rec['source']:12} c={len(rec['countries'])} r={','.join(rec['regions'])} w={rec['worldwide']}", flush=True)
    save()
    import collections
    print('levels', collections.Counter(r['level'] for r in data.values()))
    print('sources', collections.Counter(r['source'] or 'none' for r in data.values()))


if __name__ == '__main__':
    main()
