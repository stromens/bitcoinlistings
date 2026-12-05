#!/usr/bin/env python3
"""be-BOP storefront catalogs from the shop's public SvelteKit payload.

be-BOP (https://be-bop.io) embeds the catalog in the homepage (and
/catalog, /searchlist/default) SSR `data = [...]` blob: name, VAT-excluded
price, stock counts and pictures. When displayVatIncludedInProduct is on,
the amount shown to customers is HT * (1 + rate/100), using the rate from
vatProfiles or the platform's standard country table — the same table the
shop's own vat/i18n JS uses (data/bebop_vat_rates.json). Checkout at
Domaine de Pymont-Marguerye confirms 125 EUR HT + 20% FR VAT = 150 EUR TTC.

Zero AI tokens. Some be-BOP shops set hideFromSearchEngines, which writes
``User-agent: *`` / ``Disallow: /`` at the end of robots.txt. Those hosts
are listed in data/crawl_despite_robots.json (the maintainer owns that
robots.txt risk). Honest UA + at least 2 s between requests.
"""
from __future__ import annotations

import _paths  # noqa: E402
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.parse import urljoin, urlparse

B = Path(_paths.ROOT_S)
VAT_PATH = B / 'data' / 'bebop_vat_rates.json'
HONEST_UA = 'BitcoinListingsBot/1.0 (+https://bitcoinlistings.org/bot)'
BEBOP_MIN_DELAY = 2.0

_VAT = None


def vat_rates() -> dict:
    global _VAT
    if _VAT is None:
        try:
            _VAT = json.loads(VAT_PATH.read_text())
        except Exception:
            _VAT = {}
    return _VAT


def is_bebop_html(html: str) -> bool:
    t = html or ''
    low = t.lower()
    if 'be-bop.io' in low or 'bebop-light' in low or 'bebop-dark' in low:
        return True
    if '/_app/immutable' in t and (
        '/product/' in t or '/searchlist' in t or 'bootik-session' in low or 'cmsagewall' in low
    ):
        return True
    return False


def _fmt_price(amount, currency: str) -> str:
    if amount is None or amount == '':
        return ''
    try:
        q = Decimal(str(amount))
    except Exception:
        return ''
    cur = (currency or '').upper()
    places = 0 if cur in {'JPY', 'XPF', 'XAF', 'XOF', 'SAT', 'KRW'} else 2
    q = q.quantize(Decimal('1').scaleb(-places), rounding=ROUND_HALF_UP)
    if places == 0:
        return str(int(q))
    if q == q.to_integral():
        return str(int(q))
    return f'{q:.{places}f}'


def _ttc(ht, rate) -> Decimal | None:
    try:
        base = Decimal(str(ht))
        r = Decimal(str(rate or 0))
    except Exception:
        return None
    return base * (1 + r / Decimal(100))


def parse_js_literal(src: str, i: int = 0):
    """Parse a JS object/array literal subset (no functions except new Date / void 0)."""
    n = len(src)

    def skip(j):
        while j < n and src[j] in ' \t\r\n':
            j += 1
        return j

    def parse_str(j, q):
        j += 1
        out = []
        while j < n:
            c = src[j]
            if c == q:
                return ''.join(out), j + 1
            if c == '\\' and j + 1 < n:
                nxt = src[j + 1]
                esc = {
                    'n': '\n', 'r': '\r', 't': '\t', '\\': '\\',
                    '/': '/', '"': '"', "'": "'",
                }
                if nxt == 'u' and j + 5 < n:
                    try:
                        out.append(chr(int(src[j + 2:j + 6], 16)))
                        j += 6
                        continue
                    except Exception:
                        pass
                out.append(esc.get(nxt, nxt))
                j += 2
                continue
            out.append(c)
            j += 1
        raise ValueError('unterminated string')

    def parse_key(j):
        j = skip(j)
        if j < n and src[j] in '"\'':
            return parse_str(j, src[j])
        m = re.match(r'[A-Za-z_$][\w$]*', src[j:])
        if not m:
            raise ValueError(f'bad key at {j}')
        return m.group(0), j + m.end()

    def parse_value(j):
        j = skip(j)
        if j >= n:
            raise ValueError('unexpected end')
        c = src[j]
        if c in '"\'':
            return parse_str(j, c)
        if c == '{':
            return parse_obj(j)
        if c == '[':
            return parse_arr(j)
        if src.startswith('void 0', j) or src.startswith('undefined', j):
            return None, j + (6 if src.startswith('void 0', j) else 9)
        if src.startswith('new Date(', j):
            k = src.find(')', j)
            inner = src[j + 9:k].strip()
            try:
                ms = int(inner)
                # keep ISO so later code can ignore it
                from datetime import datetime, timezone
                val = datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
            except Exception:
                val = inner
            return val, k + 1
        if src.startswith('true', j) and (j + 4 == n or not src[j + 4].isalnum()):
            return True, j + 4
        if src.startswith('false', j) and (j + 5 == n or not src[j + 5].isalnum()):
            return False, j + 5
        if src.startswith('null', j) and (j + 4 == n or not src[j + 4].isalnum()):
            return None, j + 4
        m = re.match(r'-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?', src[j:])
        if m:
            raw = m.group(0)
            val = float(raw) if ('.' in raw or 'e' in raw.lower()) else int(raw)
            return val, j + m.end()
        raise ValueError(f'bad value at {j}: {src[j:j+40]!r}')

    def parse_obj(j):
        j = skip(j) + 1
        out = {}
        while True:
            j = skip(j)
            if j < n and src[j] == '}':
                return out, j + 1
            key, j = parse_key(j)
            j = skip(j)
            if j >= n or src[j] != ':':
                raise ValueError(f'missing colon at {j}')
            val, j = parse_value(j + 1)
            out[key] = val
            j = skip(j)
            if j < n and src[j] == ',':
                j += 1
                continue
            if j < n and src[j] == '}':
                return out, j + 1
            raise ValueError(f'bad object at {j}')

    def parse_arr(j):
        j = skip(j) + 1
        out = []
        while True:
            j = skip(j)
            if j < n and src[j] == ']':
                return out, j + 1
            val, j = parse_value(j)
            out.append(val)
            j = skip(j)
            if j < n and src[j] == ',':
                j += 1
                continue
            if j < n and src[j] == ']':
                return out, j + 1
            raise ValueError(f'bad array at {j}')

    i = skip(i)
    return parse_value(i)


def extract_svelte_data(html: str):
    """Return the SvelteKit `data = [...]` array from an SSR page, or None."""
    if not html:
        return None
    # last `data = [` before kit.start / Promise.all
    anchors = []
    for mark in ('kit.start', 'Promise.all'):
        k = html.rfind(mark)
        if k != -1:
            anchors.append(k)
    end = min(anchors) if anchors else len(html)
    start = html.rfind('data = [', 0, end)
    if start == -1:
        start = html.rfind('data=[', 0, end)
        if start == -1:
            return None
    i = html.find('[', start)
    try:
        data, _ = parse_js_literal(html, i)
    except Exception:
        return None
    return data if isinstance(data, list) else None


def _walk_dicts(obj, acc=None):
    acc = acc if acc is not None else []
    if isinstance(obj, dict):
        acc.append(obj)
        for v in obj.values():
            _walk_dicts(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _walk_dicts(v, acc)
    return acc


def _vat_country(layout: dict) -> str:
    if not isinstance(layout, dict):
        return ''
    if layout.get('vatCountry'):
        return str(layout['vatCountry']).upper()
    seller = layout.get('sellerIdentity') or layout.get('shopInformation') or {}
    addr = (seller or {}).get('address') or {}
    if isinstance(addr, dict) and addr.get('country'):
        return str(addr['country']).upper()
    if layout.get('bebopCountry'):
        return str(layout['bebopCountry']).upper()
    return ''


def _rate_for(product: dict, layout: dict) -> Decimal:
    country = _vat_country(layout)
    if not country:
        return Decimal(0)
    profiles = layout.get('vatProfiles') or []
    pid = product.get('productVatProfileId') or product.get('vatProfileId')
    if pid and isinstance(profiles, list):
        for p in profiles:
            if not isinstance(p, dict):
                continue
            if str(p.get('_id') or '') == str(pid):
                rates = p.get('rates') or {}
                if country in rates:
                    try:
                        return Decimal(str(rates[country]))
                    except Exception:
                        pass
    table = vat_rates()
    if country in table:
        try:
            return Decimal(str(table[country]))
        except Exception:
            return Decimal(0)
    return Decimal(0)


def _visible(product: dict) -> bool:
    actions = product.get('actionSettings') or {}
    shop = actions.get('eShop') if isinstance(actions, dict) else None
    if isinstance(shop, dict) and shop.get('visible') is False:
        return False
    return True


def _format_width(pic: dict, target: int = 256) -> int:
    """be-BOP only serves pre-generated widths (a /format/250 URL 404s unless 250 exists)."""
    fm = (pic.get('storage') or {}).get('formats') or []
    widths = [int(f['width']) for f in fm if isinstance(f, dict) and f.get('width')]
    if not widths:
        return target
    return min(widths, key=lambda w: (abs(w - target), w))


def _picture_url(base: str, pictures: list, product_id: str) -> str:
    cands = []
    for pic in pictures or []:
        if not isinstance(pic, dict):
            continue
        if str(pic.get('productId') or '') != str(product_id):
            continue
        pid = pic.get('_id') or ''
        if not pid:
            continue
        order = pic.get('order')
        order_n = order if isinstance(order, (int, float)) else len(cands)
        cands.append((order_n, len(cands), str(pid), pic))
    if not cands:
        return ''
    cands.sort()
    pid, pic = cands[0][2], cands[0][3]
    width = _format_width(pic)
    return urljoin(base if base.endswith('/') else base + '/', f'picture/raw/{pid}/format/{width}')


def _stock(product: dict) -> str:
    if product.get('preorder') is True:
        return 'preorder'
    st = product.get('stock')
    if not isinstance(st, dict) or 'available' not in st:
        return ''
    try:
        avail = Decimal(str(st.get('available')))
    except Exception:
        return ''
    return 'in' if avail > 0 else 'out'


def catalog_from_data(data, base: str) -> tuple[list, str]:
    """Build catalog rows from a parsed SvelteKit data array. Returns (items, currency)."""
    layout = {}
    products = []
    pictures = []
    display_ttc = False
    main_cur = ''
    for node in _walk_dicts(data):
        if not isinstance(node, dict):
            continue
        if 'currencies' in node and isinstance(node.get('currencies'), dict):
            layout = node
            display_ttc = bool(node.get('displayVatIncludedInProduct'))
            main_cur = (node['currencies'].get('main') or node['currencies'].get('priceReference') or '') or main_cur
        # Product rows appear both in cmsData.products and as stand-alone
        # objects on listing pages (name + price + _id).
        if isinstance(node.get('name'), str) and isinstance(node.get('price'), dict) and node.get('_id'):
            products.append(node)
        if isinstance(node.get('products'), list):
            for p in node['products']:
                if isinstance(p, dict) and (p.get('_id') or p.get('name')):
                    products.append(p)
        if isinstance(node.get('pictures'), list):
            for pic in node['pictures']:
                if isinstance(pic, dict) and pic.get('_id'):
                    pictures.append(pic)
    # unique products, first wins then later pages can fill missing fields
    by_id = {}
    for p in products:
        pid = str(p.get('_id') or (p.get('alias') or [None])[0] or '')
        if not pid:
            continue
        if pid not in by_id:
            by_id[pid] = p
        else:
            # merge missing keys
            for k, v in p.items():
                if k not in by_id[pid] or by_id[pid][k] in (None, '', [], {}):
                    by_id[pid][k] = v
    items = []
    currency = (main_cur or '').upper()
    for pid, p in by_id.items():
        if not _visible(p):
            continue
        name = (p.get('name') or '').strip()
        if not name:
            continue
        alias = p.get('alias')
        slug = ''
        if isinstance(alias, list) and alias:
            slug = str(alias[0])
        elif isinstance(alias, str) and alias:
            slug = alias
        else:
            slug = pid
        path = f'/product/{slug}'
        price_obj = p.get('price') if isinstance(p.get('price'), dict) else {}
        ht = price_obj.get('amount')
        cur = (price_obj.get('currency') or currency or '').upper()
        if not currency and cur:
            currency = cur
        price = ''
        if ht is not None:
            if display_ttc:
                ttc = _ttc(ht, _rate_for(p, layout))
                price = _fmt_price(ttc, cur) if ttc is not None else ''
            else:
                price = _fmt_price(ht, cur)
        img = _picture_url(base, pictures, pid)
        stock = _stock(p)
        # Leave extra empty: a long shortDescription is indexed as its own
        # product row (empty path, no price) and inflates catCount.
        items.append([name[:110], path, 'p', '', img, '', price, cur if price else '', stock])
    return items, currency


def _body(r):
    if r is None or isinstance(r, (str, Exception)):
        return ''
    if getattr(r, 'status_code', 0) != 200:
        return ''
    return r.text or ''


def _fetch(polite, s, url, rules):
    # Prefer polite() so delay / budgets apply; pass our honest UA when the
    # helper accepts headers (refresh_products.polite does).
    try:
        r = polite(
            s, url, rules, timeout=25,
            headers={'User-Agent': HONEST_UA, 'Accept-Language': 'fr-FR,fr;q=0.9,en;q=0.8'},
        )
    except TypeError:
        r = polite(s, url, rules, timeout=25)
    return r


def bebop(s, base, rules, cap, polite, allowed, log=None):
    """Adapter signature compatible with refresh_products / shop_adapters."""
    def _log(msg):
        if log:
            log(msg)
        else:
            print(msg, flush=True)

    base = (base or '').rstrip('/') + '/'
    host = urlparse(base).netloc.lower()
    pages = [base, urljoin(base, 'catalog'), urljoin(base, 'searchlist/default')]
    all_data = []
    detected = False
    for i, url in enumerate(pages):
        if rules and not allowed(rules, url):
            continue
        r = _fetch(polite, s, url, rules)
        html = _body(r)
        if not html:
            # first page miss: not be-BOP or blocked
            if i == 0:
                return [], '', '', False
            continue
        if i == 0 and not is_bebop_html(html):
            return [], '', '', False
        detected = True
        data = extract_svelte_data(html)
        if data:
            all_data.extend(data if isinstance(data, list) else [data])
        # homepage is enough for most shops; only hit catalog pages when
        # the home payload had no products.
        if i == 0:
            items, currency = catalog_from_data(data or [], base)
            if items:
                _log(f'bebop {host}: {len(items)} products from homepage, currency={currency}')
                return items, currency, 'bebop', False
    if not detected:
        return [], '', '', False
    items, currency = catalog_from_data(all_data, base)
    _log(f'bebop {host}: {len(items)} products, currency={currency}')
    if cap and cap > 0:
        items = items[:cap]
    return items, currency, 'bebop', False
