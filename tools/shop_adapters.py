#!/usr/bin/env python3
"""Shop-specific catalog adapters for custom platforms the generic fallbacks cannot cover.

Each adapter: fn(s, base, rules, polite, allowed) -> (items, currency, src, truncated)
Rows use the normal catalog layout:
  [title, path, 'p', extra, image, cats, price, currency, stock]
Zero AI tokens; only the shop's own public pages; robots.txt + polite() delay honoured.
Never invents prices or stock: price only from the listing's own price field,
stock only from the listing's own stock label.

Scan UK (www.scan.co.uk, custom .NET platform, not Shopify/Woo):
  sitemap/productsxml lists every product URL (~26k). Category "/all" pages
  (from sitemap/categoryxml) list every product of a category on one page
  with name, price inc VAT, stock label and image, so ~300 page fetches cover
  the catalog instead of 26k product-page fetches. Full pass only (src
  'scan-uk' is not in the light pass, which only takes shopify/woo).
"""
from __future__ import annotations
import _paths  # noqa: E402
import json
import html as _html
import re
import time
from pathlib import Path
from urllib.parse import urlparse

SCAN_HOSTS = {'www.scan.co.uk', 'scan.co.uk'}
SCAN_BUDGET_SECS = 40 * 60   # hard stop inside the full pass; a short run merges into the last catalog
SCAN_MIN_DELAY = 0.8         # seconds between requests (robots.txt has no Crawl-delay)


def _txt(s):
    s = re.sub(r'<[^>]+>', ' ', s or '')
    return re.sub(r'\s+', ' ', _html.unescape(s)).strip()


def _body(r):
    if r is None or isinstance(r, (str, Exception)):
        return ''
    if getattr(r, 'status_code', 0) != 200:
        return ''
    return r.text or ''


def _locs(xml):
    return [_html.unescape(u).strip() for u in re.findall(r'<loc>\s*([^<\s]+)\s*</loc>', xml or '')]


LABELS = {}  # stock labels seen (for the log)
_LI = re.compile(r'<li class="(?:[a-z0-9-]+ )*product"')
_END = re.compile(r'</div></div></li>')


def parse_scan_listing(page, cat_label=''):
    """One Scan category page -> catalog rows (only <li class="product"> cards)."""
    rows = []
    starts = [m.start() for m in _LI.finditer(page)]
    for i, st in enumerate(starts):
        chunk = page[st: starts[i + 1] if i + 1 < len(starts) else len(page)]
        m_end = _END.search(chunk)
        if m_end:
            chunk = chunk[:m_end.end()]
        head = chunk[:chunk.find('>') + 1]
        m_href = re.search(r'<span class="description"><a href="(/products/[^"#?]+)"><span>(.*?)</span>(?:<span class="superList">(.*?)</span>)?', chunk, re.S)
        if not m_href:
            continue
        path = m_href.group(1)
        title = _txt(m_href.group(2)) or _txt(_html.unescape(re.search(r'data-description="([^"]*)"', head).group(1)) if 'data-description' in head else '')
        short = _txt(m_href.group(3) or '')
        if not title:
            continue
        maker = _html.unescape((re.search(r'data-manufacturer="([^"]*)"', head) or [None, ''])[1] or '')
        # image: the card's own product photo (540px if present, else 200px)
        img = ''
        m_xl = re.search(r'<img class="image-xl"[^>]*\ssrc="(https://www\.scan\.co\.uk/images/products/[^"]+)"', chunk)
        m_std = re.search(r'<img class="image-std"[^>]*\ssrc="(https://www\.scan\.co\.uk/images/products/[^"]+)"', chunk)
        if m_xl:
            img = m_xl.group(1)
        elif m_std:
            img = m_std.group(1)
        # price: the visible price span of this card (inc VAT), must agree with data-price
        price = ''
        m_dp = re.search(r'data-price="(\d+(?:\.\d{1,2})?)"', head)
        m_sp = re.search(r'<span class="price"><small>&#163;</small>([\d,]+)\.<small>(\d\d)</small></span>', chunk)
        if m_sp:
            # the visible current price (a "Was:" price sits in span.wasPrice and is ignored)
            price = m_sp.group(1).replace(',', '') + '.' + m_sp.group(2)
        # stock: only what the card says
        stock = ''
        if price:
            m_st = re.search(r'<span class="(in|out) stock(?: [a-z0-9-]+)*"[^>]*>([^<]*)<', chunk)
            if m_st:
                lab = m_st.group(2).strip().lower()
                _k = (m_st.group(1), re.sub(r'\d+.*', '#', lab)[:20])
                LABELS[_k] = LABELS.get(_k, 0) + 1
                if m_st.group(1) == 'in' and re.search(r'\b(in|low) stock\b', lab):
                    stock = 'in'
                elif m_st.group(1) == 'out' and re.search(r'pre ?order|due|eta', lab):
                    stock = 'preorder'
        elif 'buyButtonNoPrice' in chunk and 'notify-when-in-stock' in chunk:
            stock = 'out'   # card shows "NOTIFY ME when available" and no price
        if price.endswith('.00'):
            price = price[:-3]
        extra = ' '.join(x for x in [maker, short if short.lower() != title.lower() else ''] if x)[:80]
        cats = (cat_label or '')[:60] + '|' + ','.join(x for x in [maker] if x)[:160]
        rows.append([title[:110], path, 'p', extra, img, cats, price, 'GBP' if price else '', stock])
    return rows


def _log(msg):
    print(time.strftime('%H:%M:%S'), msg, flush=True)


SCAN_MAX_PRODUCT_PAGES = 1500
_PLACEHOLDER = 99999.0   # Scan uses 99999.99 / 999999.00 for "no price"


def parse_scan_product_page(page, path):
    """One Scan product page -> catalog row from its own schema.org microdata, or None."""
    if not page or 'itemprop="price"' not in page and '<h1' not in page:
        return None
    m_h1 = re.search(r'<h1 itemprop="name">(.*?)</h1>', page, re.S) or re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S)
    title = _txt(m_h1.group(1)) if m_h1 else ''
    if not title:
        return None
    m_desc = re.search(r'itemprop="description">(.*?)</h2>', page, re.S)
    long_name = _txt(m_desc.group(1)) if m_desc else ''
    m_img = re.search(r'itemprop="image"[^>]*(?:content|src|href)="(https://www\.scan\.co\.uk/images/products/[^"]+)"', page)
    m_pr = re.search(r'itemprop="price" content="(\d+(?:\.\d+)?)"', page)
    m_cur = re.search(r'itemprop="priceCurrency" content="([A-Z]{3})"', page)
    m_av = re.search(r'itemprop="availability" href="([^"]+)"', page)
    price, cur, stock = '', '', ''
    if m_pr and m_cur and m_cur.group(1) == 'GBP' and 0 < float(m_pr.group(1)) < _PLACEHOLDER:
        price, cur = m_pr.group(1), 'GBP'
        if price.endswith('.00'):
            price = price[:-3]
        if m_av:
            from stock import norm_avail
            stock = norm_avail(m_av.group(1))
    maker = ''
    m_mk = re.search(r'<meta itemprop="brand" content="([^"]{1,40})"', page)
    if m_mk:
        maker = _txt(m_mk.group(1))
    extra = ' '.join(x for x in [maker, long_name if long_name.lower() != title.lower() else ''] if x)[:80]
    return [title[:110], path, 'p', extra, m_img.group(1) if m_img else '', '|' + maker, price, cur, stock]


def scan_uk(s, base, rules, polite, allowed, budget_secs=SCAN_BUDGET_SECS, log=_log):
    t0 = time.monotonic()
    root = 'https://www.scan.co.uk'

    def fetch(u):
        if not allowed(rules, u):
            return ''
        time.sleep(max(0.0, SCAN_MIN_DELAY - rules.get('delay', 0)))
        return _body(polite(s, u, rules, timeout=30))

    sm_products = set()
    for u in _locs(fetch(root + '/sitemap/productsxml')):
        p = urlparse(u).path.rstrip('/').lower()
        if p.startswith('/products/'):
            sm_products.add(p)
    cats = [u for u in _locs(fetch(root + '/sitemap/categoryxml')) if urlparse(u).path.startswith('/shop/')]
    alls = [u for u in cats if u.rstrip('/').endswith('/all')]
    # leaf pages under a category that has no /all page (seen as fallback coverage)
    have_all = {u.rstrip('/')[:-4] for u in alls}
    leaves = []
    for u in cats:
        segs = urlparse(u).path.strip('/').split('/')
        if len(segs) == 4 and segs[-1] not in ('all', 'hot-sellers', 'new-arrivals') and '/'.join([''] + segs[:3]) not in {urlparse(x).path for x in have_all}:
            leaves.append(u)
    order = sorted(set(alls)) + sorted(set(leaves))
    items, seen = [], set()
    pages = truncated = 0
    for u in order:
        if time.monotonic() - t0 > budget_secs:
            truncated = True
            break
        page = fetch(u)
        pages += 1
        if not page:
            continue
        m_h1 = re.search(r'<h1[^>]*>(.*?)</h1>', page, re.S)
        label = _txt(m_h1.group(1)) if m_h1 else ''
        for row in parse_scan_listing(page, label):
            k = row[1].rstrip('/').lower()
            if k in seen:
                continue
            seen.add(k)
            items.append(row)
        if log and pages % 50 == 0:
            log(f'scan-uk pages={pages}/{len(order)} items={len(items)}')
    # Sitemap products that no category page lists (~1-2%): read the product page itself
    # (schema.org microdata: name, price, priceCurrency, availability, image). Capped per pass.
    leftovers = sorted(sm_products - seen)
    page_reads = 0
    for p in leftovers[:SCAN_MAX_PRODUCT_PAGES]:
        if time.monotonic() - t0 > budget_secs:
            truncated = True
            break
        page = fetch(root + p)
        page_reads += 1
        row = parse_scan_product_page(page, p)
        if row:
            seen.add(p)
            items.append(row)
    missing = len(sm_products - seen)
    if log:
        log(f'scan-uk product pages read={page_reads} of leftovers={len(leftovers)}')
    if log:
        log(f'scan-uk done pages={pages} items={len(items)} priced={sum(1 for r in items if r[6])} '
            f'sitemap={len(sm_products)} sitemap_not_listed={missing} truncated={truncated} secs={time.monotonic()-t0:.0f}')
        log('scan-uk stock labels ' + str(sorted(LABELS.items(), key=lambda kv: -kv[1])[:15]))
    return items, 'GBP', 'scan-uk', bool(truncated)



# nadanada.me: public JSON catalog (VPN plans, eSIM bundles, phone numbers).
# Prices and names come only from /api/v2/{vpn/countries,esim/portfolio,phone}.
# eSIM links use /esim/data-plans/{slug}?bundle=… (specials: /esim/nadaeuro, /esim/nadaworld).
NADANADA_HOSTS = {'nadanada.me', 'www.nadanada.me'}


def _nadanada_get(s, url):
    r = s.get(url, timeout=30)
    r.raise_for_status()
    return r.json()


def _price_str(v):
    if v is None or v == '':
        return ''
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v).strip()
    return f'{f:.2f}'



# Country and region plan pages moved from /esim/{slug} to /esim/data-plans/{slug}
# around Dec 2026; the old path now 404s. Nada-Euro and Nadaworld keep dedicated
# purchase pages at /esim/nadaeuro and /esim/nadaworld (also via purchaseUrl).
# ?bundle= is still accepted on the new pages; ?ref= is still the affiliate param.
NADANADA_ESIM_SPECIAL = {'nadaeuro', 'nadaworld'}


def _nadanada_esim_path(slug, bundle_name='', purchase_url=''):
    """Return a site-relative product path that resolves on nadanada.me today."""
    path = ''
    url = (purchase_url or '').strip()
    if url:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        path = parsed.path or ''
        if parsed.query:
            path += '?' + parsed.query
    if not path:
        slug = (slug or '').strip().strip('/')
        if slug in NADANADA_ESIM_SPECIAL:
            path = f'/esim/{slug}'
        elif slug:
            path = f'/esim/data-plans/{slug}'
        else:
            path = '/esim'
    if bundle_name and 'bundle=' not in path:
        path += ('&' if '?' in path else '?') + f'bundle={bundle_name}'
    return path


def nadanada(s, base, rules, polite, allowed, log=_log):
    """Build the catalog from nadanada's public payment/catalog APIs."""
    items = []
    root = 'https://nadanada.me'

    # VPN plans (priced by duration; locations are endpoints, not separate SKUs)
    vpn = _nadanada_get(s, root + '/api/v2/vpn/countries')
    for plan in (vpn.get('data') or {}).get('durations') or []:
        price = _price_str(plan.get('price'))
        unit = (plan.get('unit') or '').strip()
        amount = plan.get('amount') or 1
        try:
            amount_i = int(amount)
        except (TypeError, ValueError):
            amount_i = amount
        if amount_i and amount_i != 1 and unit:
            label = f'VPN {amount_i} {unit}s' if not str(unit).endswith('s') else f'VPN {amount_i} {unit}'
        else:
            label = f'VPN 1 {unit}' if unit else 'VPN plan'
        dur = plan.get('duration')
        path = f'/vpn?plan={dur}' if dur is not None else '/vpn'
        items.append([label[:110], path, 'p', '', '', 'vpn', price, 'USD', 'in'])

    # eSIM bundles (every country, region, Nada-Euro, Nadaworld)
    port = _nadanada_get(s, root + '/api/v2/esim/portfolio')
    pdata = port.get('data') or {}

    def add_bundle(title, slug, bundle, cat='esim', purchase_url=''):
        name = bundle.get('name') or bundle.get('id') or ''
        price = _price_str(bundle.get('price'))
        desc = (bundle.get('description') or bundle.get('title') or title or name or 'eSIM').strip()
        path = _nadanada_esim_path(slug, name, purchase_url)
        items.append([desc[:110], path, 'p', (name or '')[:80], '', cat, price, 'USD', 'in'])

    for c in pdata.get('countries') or []:
        slug = c.get('slug') or (c.get('code') or '').lower()
        cname = c.get('name') or slug
        for b in c.get('bundles') or []:
            add_bundle(cname, slug, b, 'esim')
    for r in pdata.get('regions') or []:
        slug = r.get('slug') or ''
        rname = r.get('name') or slug
        for b in r.get('bundles') or []:
            add_bundle(rname, slug, b, 'esim')
    euro = pdata.get('nadaeuro') or {}
    for b in euro.get('bundles') or []:
        add_bundle(euro.get('name') or 'Nada-Euro', euro.get('slug') or 'nadaeuro', b, 'esim', euro.get('purchaseUrl') or '')
    world = pdata.get('nadaworld') or {}
    for b in world.get('bundles') or []:
        add_bundle(world.get('name') or 'Nadaworld', world.get('slug') or 'nadaworld', b, 'esim', world.get('purchaseUrl') or '')

    # Phone number rental (two purchase durations stated by the shop)
    phone = _nadanada_get(s, root + '/api/v2/phone')
    pricing = (phone.get('pricing') or {}).get('purchase') or {}
    # Values are like "$7 USD (1 month)" — take the number the shop published
    import re as _re
    def phone_item(key, months):
        raw = pricing.get(key) or ''
        m = _re.search(r'\$?([0-9]+(?:\.[0-9]+)?)', raw)
        if not m:
            return
        items.append([f'Phone number — {months} month' + ('s' if months != 1 else ''),
                      f'/phone-numbers?duration={months}', 'p', '', '', 'phone', _price_str(m.group(1)), 'USD', 'in'])
    phone_item('oneMonth', 1)
    phone_item('threeMonths', 3)

    log(f'nadanada adapter: {len(items)} items')
    return items, 'USD', 'nadanada-api', False


# fikatimebooks.com: custom Lightning ebook store; public JSON catalog at /store/api/catalog.
# Titles, USD prices and availability come only from that endpoint.
FIKA_HOSTS = {'fikatimebooks.com', 'www.fikatimebooks.com'}


def fikatimebooks(s, base, rules, polite, allowed, log=_log):
    r = s.get('https://fikatimebooks.com/store/api/catalog', timeout=30)
    r.raise_for_status()
    items = []
    for b in (r.json().get('books') or []):
        title = (b.get('title') or '').strip()
        if not title:
            continue
        slug = b.get('slug') or ''
        path = f'/store/?book={slug}#book-{slug}' if slug else (b.get('page') or '/store/')
        img = b.get('cover') or ''
        if img.startswith('/'):
            img = 'https://fikatimebooks.com' + img
        extra = ' '.join(x for x in [b.get('author') or '', b.get('formats') or ''] if x)[:80]
        stock = 'in' if b.get('available') is True else ('out' if b.get('available') is False else '')
        items.append([title[:110], path, 'p', extra, img, 'ebook', _price_str(b.get('price')), 'USD', stock])
    log(f'fikatimebooks adapter: {len(items)} items')
    return items, 'USD', 'fikatimebooks-api', False



# firsthandbitcoin.com: custom catalog. Public JSON at /products.json (linked
# from robots.txt) has every miner, live USD all-in prices per hosting site,
# and the shop's own availability label. Images are not in that feed; they are
# joined from data/firsthand_images.json (filled from each product page's
# JSON-LD / product photo, zero AI). "Checkout test item" is a placeholder
# and is excluded. The hourly light pass runs this adapter (one JSON request).
FIRSTHAND_HOSTS = {'firsthandbitcoin.com', 'www.firsthandbitcoin.com'}
FIRSTHAND_IMAGES = Path((_paths.ROOT_S + '/data/firsthand_images.json'))


def _firsthand_images():
    try:
        return (json.loads(FIRSTHAND_IMAGES.read_text()).get('images') or {})
    except Exception:
        return {}


def _firsthand_stock(label):
    a = (label or '').strip().lower()
    if a == 'in stock':
        return 'in'
    if a == 'sold out':
        return 'out'
    return ''  # Pre-order / To be released: stated, but not in or out


def _firsthand_default_all_in(product):
    """Shop-stated all-in at the site the storefront picks for a new visitor.

    Matches store.P / store.N: prefer Argentina if the machine has a quote
    there; otherwise the site with the lowest electricity cost per bitcoin.
    If that site's daily profit is negative, switch to the most profitable
    quoted site. Price is hosting[].all_in_per_unit_usd, never recomputed.
    """
    sites = [h for h in (product.get('hosting') or []) if isinstance(h, dict) and h.get('all_in_per_unit_usd') not in (None, '')]
    if not sites:
        return None
    pref = next((h for h in sites if h.get('country') == 'Argentina'), None)
    if pref is None:
        def cost(h):
            v = h.get('electricity_cost_per_btc_usd')
            return (v is None, v if v is not None else 0)
        pref = min(sites, key=cost)
    profit = pref.get('profit_per_day_usd')
    if profit is not None and profit >= 0:
        chosen = pref
    else:
        def prof(h):
            v = h.get('profit_per_day_usd')
            return (v is not None, v if v is not None else float('-inf'))
        chosen = max(sites, key=prof)
    try:
        return float(chosen['all_in_per_unit_usd'])
    except (TypeError, ValueError):
        return None


def firsthand(s, base, rules, polite, allowed, log=_log):
    url = 'https://firsthandbitcoin.com/products.json'
    if rules and not allowed(rules, url):
        log('firsthand: robots disallows products.json')
        return [], '', '', False
    resp = polite(s, url, rules, accept_json=True, timeout=45)
    if not resp or getattr(resp, 'status_code', 0) != 200:
        # polite() may return a response-like object or None
        status = getattr(resp, 'status_code', None)
        log(f'firsthand: products.json failed status={status}')
        return [], '', '', False
    try:
        data = resp.json()
    except Exception as e:
        log(f'firsthand: products.json not json: {e}')
        return [], '', '', False
    images = _firsthand_images()
    items = []
    for p in data.get('products') or []:
        name = (p.get('name') or '').strip()
        if not name or re.search(r'checkout\s+test\s+item', name, re.I):
            continue
        page = (p.get('url') or '').strip()
        if not page:
            continue
        path = urlparse(page).path or page
        img = images.get(page) or images.get(path) or ''
        all_in = _firsthand_default_all_in(p)
        price = _price_str(all_in) if all_in is not None else ''
        # catalog() folds '+' out of the title key, which would merge M63s and
        # M63S+ at the same hashrate; spell plus so each shop SKU stays distinct.
        # Leave extra empty: extras are also appended as unlinked search rows.
        title = re.sub(r'\++', lambda m: ' Plus' * len(m.group()), name)
        items.append([title[:110], path, 'p', '', img, 'miners', price, 'USD', _firsthand_stock(p.get('availability'))])
    log(f'firsthand adapter: {len(items)} items priced={sum(1 for r in items if r[6])}')
    return items, 'USD', 'firsthand', False


ADAPTERS = {h: scan_uk for h in SCAN_HOSTS}
ADAPTERS.update({h: nadanada for h in NADANADA_HOSTS})
ADAPTERS.update({h: fikatimebooks for h in FIKA_HOSTS})
ADAPTERS.update({h: firsthand for h in FIRSTHAND_HOSTS})


# esim21.com: Lightning-only eSIM data plans. Every plan (country and multi-country
# packs) is embedded as `var PLANS = [...]` JSON on the public homepage, with the
# shop's own sats price. Product links point to the plan picker (/?c=ISO3 or
# /?pg=pack), never to /buy/ (robots-disallowed; a GET opens a real invoice).
ESIM21_HOSTS = {'esim21.com', 'www.esim21.com'}


def esim21(s, base, rules, polite, allowed, log=_log):
    import json as _json
    from urllib.parse import quote as _q
    r = s.get('https://esim21.com/', timeout=30)
    r.raise_for_status()
    m = re.search(r'var PLANS = (\[.*?\]);\s*\n', r.text, re.S)
    if not m:
        log('esim21 adapter: PLANS not found')
        return [], 'SAT', 'esim21', False
    items = []
    for p in _json.loads(m.group(1)):
        name = (p.get('name') or '').strip()
        sats = p.get('sats')
        if not name or not isinstance(sats, (int, float)) or sats <= 0:
            continue
        mb = p.get('data_mb') or 0
        data = 'unlimited data' if mb >= 10**12 else (f"{mb/1024:g} GB" if mb >= 1024 else f"{mb} MB")
        days = p.get('validity_days')
        title = f"eSIM {name} - {data}" + (f", {days} days" if days else '')
        if p.get('tab') == 'country' and p.get('country'):
            path = f"/?c={p['country']}"
            extra = (p.get('country_name') or '')[:80]
        else:
            grp = re.sub(r'\s+\d+\s*day.*$', '', name).strip() or name
            path = f"/?pg={_q(grp)}"
            extra = (f"{p.get('country_count')} countries" if p.get('country_count') else '')[:80]
        items.append([title[:110], path, 'p', extra, '', 'eSIM data plan', f"{int(sats)}", 'SAT', 'in'])
    log(f'esim21 adapter: {len(items)} items')
    return items, 'SAT', 'esim21', False


ADAPTERS.update({h: esim21 for h in ESIM21_HOSTS})


# satsdns.com: DNS hosting, secondary DNS, dynamic-DNS hostnames and domain
# registration, priced in sats on the public API (no AI). Fixed product prices
# come from GET https://api.satsdns.com/v1/info (products / prices_sat).
# Live domain register/renew/transfer prices come from
# GET https://api.satsdns.com/v1/domains/prices (same payload as
# https://satsdns.com/prices.json, recomputed every 10s). Product links go to
# /pricing with a fragment so each row has a unique path and lands on the
# public price list. Stock is left blank: the shop does not state inventory.
SATSDNS_HOSTS = {'satsdns.com', 'www.satsdns.com'}
SATSDNS_INFO = 'https://api.satsdns.com/v1/info'
SATSDNS_PRICES = 'https://api.satsdns.com/v1/domains/prices'
SATSDNS_PERIOD_LABEL = {'30d': '30 days', '1y': '1 year'}
SATSDNS_DOMAIN_KIND = (
    ('register', 'domain registration (1 year)'),
    ('renew', 'domain renewal (per year)'),
    ('transfer', 'domain transfer (adds 1 year)'),
)


def _satsdns_json(s, url, log=_log):
    try:
        r = s.get(url, timeout=30, headers={'Accept': 'application/json'})
    except Exception as e:
        log(f'satsdns: {url} failed: {type(e).__name__}: {e}')
        return None
    status = getattr(r, 'status_code', None)
    if status != 200:
        log(f'satsdns: {url} status={status}')
        return None
    try:
        return r.json()
    except Exception as e:
        log(f'satsdns: {url} not json: {e}')
        return None


def _satsdns_sat_item(title, frag, extra, sats):
    if not isinstance(sats, (int, float)) or sats <= 0:
        return None
    return [title[:110], f'/pricing#{frag}', 'p', extra[:80], '', '', str(int(sats)), 'SAT', '']


def satsdns(s, base, rules, polite, allowed, log=_log):
    info = _satsdns_json(s, SATSDNS_INFO, log=log)
    if not isinstance(info, dict):
        return [], 'SAT', 'satsdns', False
    products = info.get('products') if isinstance(info.get('products'), dict) else {}
    prices_sat = info.get('prices_sat') if isinstance(info.get('prices_sat'), dict) else {}
    items = []

    def _period_prices(product_key, fallback_key):
        block = products.get(product_key)
        if not isinstance(block, dict) or not block:
            block = (prices_sat.get(fallback_key) or {}) if fallback_key else {}
        return block if isinstance(block, dict) else {}

    for period, label in SATSDNS_PERIOD_LABEL.items():
        sats = _period_prices('zone_create', 'zone').get(period)
        row = _satsdns_sat_item(f'Hosted zone ({label})', f'hosted-zone-{period}', 'DNSSEC-signed authoritative DNS', sats)
        if row:
            items.append(row)
    for period, label in SATSDNS_PERIOD_LABEL.items():
        sats = _period_prices('secondary_create', 'zone').get(period)
        row = _satsdns_sat_item(f'Secondary DNS zone ({label})', f'secondary-zone-{period}', 'Transfers from your own primary', sats)
        if row:
            items.append(row)
    for period, label in SATSDNS_PERIOD_LABEL.items():
        sats = _period_prices('ddns_create', 'ddns_hostname').get(period)
        row = _satsdns_sat_item(
            f'Dynamic-DNS hostname ({label})',
            f'ddns-hostname-{period}',
            'Hostname under dynkite.com',
            sats,
        )
        if row:
            items.append(row)
    q = _period_prices('zone_queries', None)
    extra_q = q.get('1m')
    if not isinstance(extra_q, (int, float)):
        extra_q = prices_sat.get('extra_queries_1m')
    row = _satsdns_sat_item(
        'Extra queries (1,000,000 more this UTC month)',
        'extra-queries',
        'Added to one zone for the current calendar month',
        extra_q,
    )
    if row:
        items.append(row)

    domain = _satsdns_json(s, SATSDNS_PRICES, log=log)
    if isinstance(domain, dict):
        addon = domain.get('hosting_addon_sat')
        row = _satsdns_sat_item(
            'Hosting add-on (1-year hosted zone with a registration or transfer)',
            'hosting-addon',
            'Added to a domain registration or transfer',
            addon,
        )
        if row:
            items.append(row)
        tlds = domain.get('tlds') if isinstance(domain.get('tlds'), dict) else {}
        for tld, kinds in tlds.items():
            if not isinstance(kinds, dict):
                continue
            tld_l = str(tld).strip().lower().lstrip('.')
            if not tld_l:
                continue
            for kind, label in SATSDNS_DOMAIN_KIND:
                block = kinds.get(kind)
                sats = None
                if isinstance(block, dict):
                    sats = block.get('price_sat')
                elif isinstance(block, (int, float)):
                    sats = block
                row = _satsdns_sat_item(
                    f'.{tld_l} {label}',
                    f'domain-{tld_l}-{kind}',
                    f'Live 1-year .{tld_l} price from the shop price list',
                    sats,
                )
                if row:
                    items.append(row)

    log(f'satsdns adapter: {len(items)} items priced={sum(1 for r in items if r[6])}')
    return items, 'SAT', 'satsdns', False


ADAPTERS.update({h: satsdns for h in SATSDNS_HOSTS})


# semillabitcoin.com: Spanish-language live bitcoin self-custody mentorships
# and courses. Public listing pages /mentorias and /cursos carry each offer's
# own title, image, availability label and the live "Reservar plaza · N €"
# booking price (the current CTA, including a time-limited discount when the
# shop shows one). Product links stay on these public pages. The checkout
# host casa.semillabitcoin.com is never fetched (robots.txt Disallow: /).
# Cheap enough for the hourly light pass (two small HTML pages). Zero AI;
# never invents prices or stock.
SEMILLA_HOSTS = {'semillabitcoin.com', 'www.semillabitcoin.com'}
SEMILLA_PAGES = (
    'https://semillabitcoin.com/mentorias',
    'https://semillabitcoin.com/cursos',
)
SEMILLA_BLOCK = re.compile(r'<div class="web-mentoria">(.*?)</div>', re.S)
SEMILLA_PATH = re.compile(r'<a class="tarjeta[^"]*" href="([^"]+)"')
SEMILLA_TIPO = re.compile(r'<span class="tarjeta-tipo">([^<]+)</span>')
SEMILLA_TIT = re.compile(r'<span class="tarjeta-tit">([^<]+)</span>')
SEMILLA_IMG = re.compile(r'<img[^>]+class="tarjeta-img"[^>]+src="([^"]+)"|<img[^>]+src="([^"]+)"[^>]+class="tarjeta-img"')
SEMILLA_HINT = re.compile(r'<p class="hint web-mentoria-res">(.*?)</p>', re.S)
SEMILLA_CTA_PRICE = re.compile(r'Reservar plaza\s*·\s*([\d][\d.,]*)\s*€')
SEMILLA_ESTADO = re.compile(r'<span class="web-estado[^"]*">(.*?)</span>', re.S)


def _semilla_stock(block):
    m = SEMILLA_ESTADO.search(block)
    if not m:
        return ''
    label = re.sub(r'<[^>]+>', '', m.group(1)).strip().lower()
    if label == 'abierta':
        return 'in'
    if label in ('cerrada', 'completa', 'agotada', 'completa/cerrada'):
        return 'out'
    return ''


def _semilla_parse_block(block, base_origin):
    pm = SEMILLA_PATH.search(block)
    if not pm:
        return None
    href = _html.unescape(pm.group(1).strip())
    path = urlparse(href).path if href.startswith('http') else href.split('?')[0]
    if not path.startswith(('/mentorias/', '/cursos/')):
        return None
    tipo = _html.unescape(SEMILLA_TIPO.search(block).group(1)).strip() if SEMILLA_TIPO.search(block) else ''
    tit = _html.unescape(SEMILLA_TIT.search(block).group(1)).strip() if SEMILLA_TIT.search(block) else ''
    if not tit:
        return None
    title = f'{tipo} de {tit}' if tipo else tit
    im = SEMILLA_IMG.search(block)
    img = ''
    if im:
        img = _html.unescape((im.group(1) or im.group(2) or '').strip())
        if img.startswith('/'):
            img = base_origin + img
        img = img.split('?')[0]
    hint_m = SEMILLA_HINT.search(block)
    extra = ''
    if hint_m:
        extra = re.sub(r'<[^>]+>', '', _html.unescape(hint_m.group(1)))
        extra = re.sub(r'\s+', ' ', extra).strip()[:80]
    pr = SEMILLA_CTA_PRICE.search(block)
    if not pr:
        return None  # never invent a price; skip a card with no live CTA price
    raw = pr.group(1).replace('.', '').replace(',', '.') if ',' in pr.group(1) else pr.group(1)
    price = _price_str(raw)
    if not price:
        return None
    return [title[:110], path, 'p', extra, img, tipo or '', price, 'EUR', _semilla_stock(block)]


def semillabitcoin(s, base, rules, polite, allowed, log=_log):
    origin = 'https://semillabitcoin.com'
    items = []
    seen = set()
    for url in SEMILLA_PAGES:
        if rules and not allowed(rules, url):
            log(f'semillabitcoin: robots disallows {url}')
            continue
        resp = polite(s, url, rules, timeout=30)
        if resp is None or isinstance(resp, (str, Exception)) or getattr(resp, 'status_code', 0) != 200:
            status = getattr(resp, 'status_code', None) if resp is not None and not isinstance(resp, (str, Exception)) else resp
            log(f'semillabitcoin: {url} failed status={status}')
            continue
        page = _body(resp)
        if not page:
            log(f'semillabitcoin: {url} empty body')
            continue
        for block in SEMILLA_BLOCK.findall(page):
            row = _semilla_parse_block(block, origin)
            if not row:
                continue
            path = row[1]
            if path in seen:
                continue
            seen.add(path)
            items.append(row)
    log(f'semillabitcoin adapter: {len(items)} items priced={sum(1 for r in items if r[6])}')
    return items, 'EUR', 'semillabitcoin', False


ADAPTERS.update({h: semillabitcoin for h in SEMILLA_HOSTS})



# be-BOP (SvelteKit) shops: catalog is in the public SSR payload (tools/bebop.py).
# Cheap enough for the hourly light pass (1–3 pages). Hosts whose robots.txt
# would otherwise block fetching are also listed in data/crawl_despite_robots.json.
BEBOP_HOSTS = {'boutique.pymont-marguerye.fr'}


def bebop_adapt(s, base, rules, polite, allowed, log=_log):
    from bebop import bebop as _bebop
    return _bebop(s, base, rules, 0, polite, allowed, log=log)


ADAPTERS.update({h: bebop_adapt for h in BEBOP_HOSTS})


# HideMy.name / hide.mn: VPN plan prices are on the public /en/order/vpn/ page
# (data-title + data-price). hide.mn robots.txt allows that path. hidemy.name
# itself Disallow: / and 301s to hide.mn; listed in crawl_despite_robots.json.
HIDEMY_HOSTS = {'hidemy.name', 'www.hidemy.name', 'hide.mn', 'www.hide.mn'}
HIDEMY_ORDER = 'https://hide.mn/en/order/vpn/'
_HIDEMY_SLUG = {
    'VPN for 1 month': 'vpn-1-month',
    'VPN for 6 months': 'vpn-6-months',
    'VPN for 1 year': 'vpn-1-year',
    'VPN for 2 years': 'vpn-2-years',
    'VPN for 3 years': 'vpn-3-years',
    'VPN for 5 years': 'vpn-5-years',
}


def hidemy(s, base, rules, polite, allowed, log=_log):
    r = polite(s, HIDEMY_ORDER, rules)
    body = _body(r)
    if not body:
        log('hidemy adapter: no body from ' + HIDEMY_ORDER)
        return [], 'USD', 'hidemy', False
    img = 'https://hide.mn/media/img/hmn_preview_prices.jpg'
    items = []
    seen = set()
    for m in re.finditer(r'data-title="([^"]+)"[^>]*data-price="([^"]+)"', body):
        title = _html.unescape(m.group(1)).strip()
        price = m.group(2).strip()
        if not title or not re.fullmatch(r'\d+(?:\.\d+)?', price):
            continue
        slug = _HIDEMY_SLUG.get(title) or re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
        if slug in seen:
            continue
        seen.add(slug)
        path = f'order/vpn/#{slug}'
        items.append([title[:110], path, 'p', '', img, '', price, 'USD', ''])
    log(f'hidemy adapter: {len(items)} items')
    return items, 'USD', 'hidemy', False


ADAPTERS.update({h: hidemy for h in HIDEMY_HOSTS})


ENCRYPTSIM_HOSTS = {'encryptsim.com', 'www.encryptsim.com'}


def encryptsim_adapt(s, base, rules, polite, allowed, log=_log):
    from encryptsim import encryptsim as _enc
    return _enc(s, base, rules, 0, polite, allowed, log=log)


ADAPTERS.update({h: encryptsim_adapt for h in ENCRYPTSIM_HOSTS})


def adapter_for(base):

    return ADAPTERS.get(urlparse(base).netloc.lower())


LIGHT_JSON_HOSTS = set(FIRSTHAND_HOSTS) | set(SATSDNS_HOSTS) | set(SEMILLA_HOSTS) | set(BEBOP_HOSTS) | set(HIDEMY_HOSTS) | set(ENCRYPTSIM_HOSTS)


def light_json_adapter_for(base):
    """Adapters cheap enough for the hourly --json-only light pass."""
    host = urlparse(base).netloc.lower()
    if host in LIGHT_JSON_HOSTS:
        return ADAPTERS.get(host)
    return None


# huvospolok.hu: custom Next.js print-on-demand shop (~186k products, sitemap
# index has no usable product list for the generic crawler). robots.txt allows
# /api/feeds/google-shopping: one public RSS/XML Google Shopping feed (~270 MB)
# with every product's link, title, image, the shop's own HUF price (matches the
# product page JSON-LD) and its own availability label. One request per full
# pass, streamed to a temp file and parsed incrementally. Full pass only (too
# large for the hourly light pass). Never invents prices or stock.
HUVOS_HOSTS = {'huvospolok.hu', 'www.huvospolok.hu'}
HUVOS_FEED = 'https://huvospolok.hu/api/feeds/google-shopping'


def huvospolok(s, base, rules, polite, allowed, log=_log):
    import os
    import tempfile
    import xml.etree.ElementTree as ET
    # Size guard: if the full catalog would push the Vercel source upload over the
    # Hobby 100 MB limit, the chain writes this flag and the adapter stands down
    # (the last stored catalog is kept by refresh_products on an empty fetch).
    if Path((_paths.ROOT_S + '/data/huvospolok_hold')).exists():
        log('huvospolok: data/huvospolok_hold present, skipped')
        return [], '', '', False
    if rules and not allowed(rules, HUVOS_FEED):
        log('huvospolok: robots disallows the feed')
        return [], '', '', False
    fd, tmp = tempfile.mkstemp(prefix='huvos_', suffix='.xml')
    os.close(fd)
    try:
        r = s.get(HUVOS_FEED, timeout=600, stream=True)
        if getattr(r, 'status_code', 0) != 200:
            log(f'huvospolok: feed status={getattr(r, "status_code", None)}')
            return [], '', '', False
        with open(tmp, 'wb') as fh:
            for chunk in r.iter_content():
                if chunk:
                    fh.write(chunk)
        G = '{http://base.google.com/ns/1.0}'
        stock_map = {'in_stock': 'in', 'in stock': 'in', 'out_of_stock': 'out',
                     'out of stock': 'out', 'preorder': 'preorder', 'backorder': 'preorder'}
        items, seen, complete = [], set(), False
        for ev, el in ET.iterparse(tmp, events=('end',)):
            if el.tag == 'channel':
                complete = True
            if el.tag != 'item':
                continue
            def f(tag):
                x = el.find(G + tag)
                return (x.text or '').strip() if x is not None and x.text else ''
            link, title = f('link'), f('title')
            price_raw = f('sale_price') or f('price')
            img, ptype = f('image_link'), _html.unescape(f('product_type'))[:80]
            stock = stock_map.get(f('availability').lower(), '')
            el.clear()
            if not link or not title:
                continue
            path = urlparse(link).path or link
            if path in seen:
                continue
            seen.add(path)
            price, cur = '', 'HUF'
            m = re.match(r'^\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Z]{3})\s*$', price_raw)
            if m:
                cur = m.group(2)
                price = _price_str(float(m.group(1)))
            items.append([_html.unescape(title)[:110], path, 'p', '', img, ptype, price, cur, stock])
        log(f'huvospolok adapter: {len(items)} items priced={sum(1 for r in items if r[6])} complete={complete}')
        return items, 'HUF', 'huvospolok-feed', not complete
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


ADAPTERS.update({h: huvospolok for h in HUVOS_HOSTS})


# bmarket21.com: custom Laravel/Livewire marketplace. Sitemap lists some
# /products/<id> URLs; brand and collection pages list more. Product pages
# carry the listing's own EUR price, gallery image, breadcrumb collection,
# vendor link and stock label. robots.txt Crawl-delay: 1 (honoured via polite).
# Full pass only. Never invents prices or stock. Gift-card / related-product
# prices on the same page are ignored by cutting at "Vous pourriez aussi aimer".
BMARKET_HOSTS = {'bmarket21.com', 'www.bmarket21.com'}


def _bmarket_product_ids(html):
    return {int(x) for x in re.findall(r'/products/(\d+)', html or '')}


def _bmarket_cut(page):
    for marker in ('Vous pourriez aussi aimer', 'You may also like', 'Potrebbe interessarti'):
        i = (page or '').find(marker)
        if i != -1:
            return page[:i]
    return page or ''


def _bmarket_parse(page, path):
    main = _bmarket_cut(page)
    h1 = re.search(r'<h1[^>]*>(.*?)</h1>', main, re.S)
    title = _txt(h1.group(1) if h1 else '')
    if not title:
        return None
    price = ''
    m = re.search(
        r'class="[^"]*text-3xl[^"]*font-bold[^"]*"[^>]*>\s*([0-9]+(?:[.,][0-9]{2})?)\s*(?:&euro;|€)',
        main, re.I)
    if m:
        price = _price_str(m.group(1).replace(',', '.'))
    img = ''
    for u in re.findall(r'https?://[^"\']+/storage/[^"\']+-large\.[a-z0-9]+', main, re.I):
        if '/conversions/' in u:
            img = _html.unescape(u)
            break
    if not img:
        for u in re.findall(r'https?://[^"\']+/storage/[^"\']+', main, re.I):
            lu = u.lower()
            if 'og-image' in lu or '/images/' in lu:
                continue
            img = _html.unescape(u)
            break
    cats = ''
    m = re.search(r'/collections/[a-z0-9-]+"[^>]*>\s*([^<]+?)\s*</a>', main, re.I)
    if m:
        cats = _txt(m.group(1))
    extra = ''
    m = re.search(r'<dt[^>]*>\s*Vendeur\s*</dt>\s*<dd[^>]*>.*?<a[^>]+/brands/\d+"[^>]*>(.*?)</a>', main, re.S | re.I)
    if not m:
        m = re.search(r'/brands/\d+"[^>]*>(.*?)</a>', main, re.S)
    if m:
        extra = re.sub(r'\s*[→»›]\s*$', '', _txt(m.group(1))).strip()[:80]
    stock = ''
    if re.search(
        r'(?:disabled[^>]{0,80}|title="|</svg>\s*)Rupture de stock|Rupture de stock\s*</(?:button|span|p|a)',
        main, re.I,
    ):
        stock = 'out'
    elif re.search(r'\bEn stock\b|\bIn stock\b', main, re.I):
        stock = 'in'
    return [title[:110], path, 'p', extra, img, cats, price, 'EUR', stock]


def bmarket21(s, base, rules, polite, allowed, log=_log):
    host = (urlparse(base).netloc or 'bmarket21.com').lower()
    if host.startswith('www.'):
        origin = f'https://{host}'
    else:
        origin = 'https://bmarket21.com'
    ids = set()
    list_paths = ['/sitemap.xml', '/brands']
    seen_lists = set()

    def fetch_list(path):
        url = path if path.startswith('http') else origin + path
        pth = urlparse(url).path or path
        if pth in seen_lists:
            return ''
        if rules and not allowed(rules, url):
            return ''
        seen_lists.add(pth)
        return _body(polite(s, url, rules, timeout=30))

    body = fetch_list('/sitemap.xml')
    ids |= _bmarket_product_ids(body)
    for path in re.findall(r'/collections/[a-z0-9-]+', body or ''):
        list_paths.append(path)
    for bid in sorted({int(x) for x in re.findall(r'/brands/(\d+)', body or '')}):
        list_paths.append(f'/brands/{bid}')

    brands_html = fetch_list('/brands')
    ids |= _bmarket_product_ids(brands_html)
    for bid in sorted({int(x) for x in re.findall(r'/brands/(\d+)', brands_html or '')}):
        list_paths.append(f'/brands/{bid}')
    # collection slugs from the brands/nav HTML (do not invent slugs)
    for path in re.findall(r'/collections/[a-z0-9-]+', brands_html or ''):
        list_paths.append(path)

    for path in list_paths:
        if path in ('/sitemap.xml', '/brands'):
            continue
        html = fetch_list(path)
        ids |= _bmarket_product_ids(html)
        # brand pages may link more brands; only follow IDs the shop itself linked
        for bid in sorted({int(x) for x in re.findall(r'/brands/(\d+)', html or '')}):
            bpath = f'/brands/{bid}'
            if bpath not in seen_lists:
                list_paths.append(bpath)

    items = []
    for pid in sorted(ids):
        path = f'/products/{pid}'
        url = origin + path
        if rules and not allowed(rules, url):
            continue
        page = _body(polite(s, url, rules, timeout=30))
        if not page:
            continue
        row = _bmarket_parse(page, path)
        if row:
            items.append(row)
    log(f'bmarket21 adapter: {len(items)} items priced={sum(1 for r in items if r[6])} from {len(ids)} ids')
    return items, 'EUR', 'bmarket21', False


ADAPTERS.update({h: bmarket21 for h in BMARKET_HOSTS})


# bitcoinroad.fr: custom apparel shop. French sitemap lists every /produit/*
# URL (English /en/product/* alternates are skipped so each item is once).
# Product pages have JSON-LD Product with EUR price, image and schema.org
# availability; data-price-eur and og:image are fallbacks. robots.txt allows
# /produit/ and /boutique; /panier and /commander are not fetched. One catalog
# row per product URL (sizes are variants on the same page). Full pass only.
# Never invents prices or stock.
BITCOINROAD_HOSTS = {'bitcoinroad.fr', 'www.bitcoinroad.fr'}


def _bitcoinroad_product_paths(html):
    paths = []
    seen = set()
    for loc in _locs(html):
        path = urlparse(_html.unescape(loc)).path or ''
        if path.startswith('/produit/') and '/en/' not in path and path not in ('/produit', '/produit/'):
            if path not in seen:
                seen.add(path)
                paths.append(path)
    for href in re.findall(r'href="(/produit/[^"?#]+|https?://(?:www\.)?bitcoinroad\.fr/produit/[^"?#]+)"', html or ''):
        path = urlparse(href).path if href.startswith('http') else href
        if path.startswith('/produit/') and path not in seen and path not in ('/produit', '/produit/'):
            seen.add(path)
            paths.append(path)
    return paths


def _bitcoinroad_parse(page, path):
    title, price, currency, stock, img = '', '', 'EUR', '', ''
    for raw in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page or '', re.I | re.S):
        try:
            d = json.loads(raw.strip())
        except Exception:
            continue
        if isinstance(d, list):
            d = next((x for x in d if isinstance(x, dict) and x.get('@type') == 'Product'), {})
        if not isinstance(d, dict) or d.get('@type') != 'Product':
            continue
        title = (d.get('name') or '').strip()
        images = d.get('image')
        if isinstance(images, list) and images:
            img = images[0] if isinstance(images[0], str) else ''
        elif isinstance(images, str):
            img = images
        offers = d.get('offers') or {}
        if isinstance(offers, list) and offers:
            offers = offers[0] if isinstance(offers[0], dict) else {}
        if isinstance(offers, dict):
            if offers.get('price') not in (None, ''):
                price = _price_str(str(offers.get('price')).replace(',', '.').replace(' ', ''))
            currency = (offers.get('priceCurrency') or 'EUR').upper() or 'EUR'
            avail = str(offers.get('availability') or '')
            if 'InStock' in avail:
                stock = 'in'
            elif 'OutOfStock' in avail or 'SoldOut' in avail:
                stock = 'out'
        break
    if not title:
        h1 = re.search(r'<h1[^>]*>(.*?)</h1>', page or '', re.S)
        title = _txt(h1.group(1) if h1 else '')
    if not price:
        m = re.search(r'data-price-eur="([^"]+)"', page or '')
        if m:
            m2 = re.search(r'([0-9]+(?:[.,][0-9]{2})?)', _html.unescape(m.group(1)))
            if m2:
                price = _price_str(m2.group(1).replace(',', '.'))
    if not img:
        m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', page or '', re.I)
        if not m:
            m = re.search(r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"', page or '', re.I)
        if m:
            img = _html.unescape(m.group(1))
    cats = ''
    m = re.search(r'href="(/boutique/[a-z0-9-]+)"[^>]*>([^<]+)', page or '', re.I)
    if m:
        cats = _txt(m.group(2))
    if not title:
        return None
    if img.startswith('/'):
        img = 'https://bitcoinroad.fr' + img
    return [title[:110], path, 'p', '', img, cats, price, currency or 'EUR', stock]


def bitcoinroad(s, base, rules, polite, allowed, log=_log):
    origin = 'https://bitcoinroad.fr'
    paths = []
    seen = set()

    def add_paths(html):
        for path in _bitcoinroad_product_paths(html):
            if path not in seen:
                seen.add(path)
                paths.append(path)

    sm = origin + '/sitemap.xml'
    if not rules or allowed(rules, sm):
        add_paths(_body(polite(s, sm, rules, timeout=30)))
    # boutique category pages listed in the sitemap / linked from it
    boutique = []
    # re-read sitemap body was already consumed; fetch allowed /boutique pages from a second sitemap parse if needed
    # (polite may cache? no — we only have paths so far. Harvest /boutique/* from a fresh sitemap fetch is wasteful.)
    # Collect boutique paths from the already-added product pages later if needed; also fetch /boutique.
    for bpath in ['/boutique']:
        url = origin + bpath
        if rules and not allowed(rules, url):
            continue
        html = _body(polite(s, url, rules, timeout=30))
        add_paths(html)
        for p in re.findall(r'href="(/boutique/[a-z0-9-]+)"', html or ''):
            if p not in boutique:
                boutique.append(p)
    for bpath in boutique:
        url = origin + bpath
        if rules and not allowed(rules, url):
            continue
        add_paths(_body(polite(s, url, rules, timeout=30)))

    items = []
    for path in paths:
        url = origin + path
        if rules and not allowed(rules, url):
            continue
        page = _body(polite(s, url, rules, timeout=30))
        if not page:
            continue
        row = _bitcoinroad_parse(page, path)
        if row:
            items.append(row)
    log(f'bitcoinroad adapter: {len(items)} items priced={sum(1 for r in items if r[6])} from {len(paths)} urls')
    return items, 'EUR', 'bitcoinroad', False


ADAPTERS.update({h: bitcoinroad for h in BITCOINROAD_HOSTS})


# Shoptet shops (first: mitochondriak.cz, r132ln 2026-11-29). The generic sitemap
# fallback found nothing: Shoptet's sitemap index points to a gzipped
# /sitemaps/sitemap0.xml.gz and product pages carry no Product JSON-LD, only
# OpenGraph product:price:amount/currency + microdata itemprop price/availability.
# A sitemap URL counts as a product only when its page has product:price:amount.
# Uses the shop's own price, currency, og:image and schema.org availability.
# robots.txt is honoured (/action/, /api/, /export/ are never fetched). Full pass
# only. Never invents prices or stock.
SHOPTET_HOSTS = {'www.mitochondriak.cz', 'mitochondriak.cz'}


def _meta(page, prop):
    m = re.search(r'<meta[^>]+(?:property|itemprop)="%s"[^>]+content="([^"]*)"' % re.escape(prop), page or '', re.I)
    if not m:
        m = re.search(r'<meta[^>]+content="([^"]*)"[^>]+(?:property|itemprop)="%s"' % re.escape(prop), page or '', re.I)
    return _html.unescape(m.group(1)).strip() if m else ''


def _shoptet_parse(page, path):
    price = _meta(page, 'product:price:amount')
    if not price:
        return None
    currency = (_meta(page, 'product:price:currency') or _meta(page, 'priceCurrency') or '').upper()
    title = ''
    h1 = re.search(r'<h1[^>]*>(.*?)</h1>', page or '', re.S)
    if h1:
        # drop Shoptet's <span class="product-appendix"> subtitle (gift/variant note)
        title = _txt(re.sub(r'<span[^>]*product-appendix[^>]*>.*?</span>', ' ', h1.group(1), flags=re.S))
    if not title:
        title = _meta(page, 'og:title')
    img = _meta(page, 'og:image')
    stock = ''
    m = re.search(r'itemprop="availability"[^>]*href="([^"]+)"', page or '', re.I) or re.search(r'href="([^"]+)"[^>]*itemprop="availability"', page or '', re.I)
    if m:
        a = m.group(1)
        if 'InStock' in a:
            stock = 'in'
        elif 'OutOfStock' in a or 'SoldOut' in a:
            stock = 'out'
        elif 'PreOrder' in a:
            stock = 'preorder'
    try:
        price = _price_str(price.replace(',', '.').replace(' ', ''))
    except Exception:
        pass
    if not title:
        return None
    return [title[:110], path, 'p', '', img, '', price, currency, stock]


def shoptet(s, base, rules, polite, allowed, log=_log):
    import gzip
    origin = base.rstrip('/')
    host = urlparse(origin).netloc
    smaps, urls, seen = [origin + '/sitemap.xml'], [], set()
    i = 0
    while i < len(smaps) and i < 20:
        sm = smaps[i]; i += 1
        if rules and not allowed(rules, sm):
            continue
        r = polite(s, sm, rules, timeout=30)
        if r is None or isinstance(r, (str, Exception)) or getattr(r, 'status_code', 0) != 200:
            continue
        data = r.content or b''
        if sm.endswith('.gz') or data[:2] == b'\x1f\x8b':
            try:
                data = gzip.decompress(data)
            except Exception:
                pass
        xml = data.decode('utf-8', 'replace')
        for loc in _locs(xml):
            if '<sitemapindex' in xml:
                if loc not in smaps:
                    smaps.append(loc)
            elif urlparse(loc).netloc == host and loc not in seen:
                seen.add(loc); urls.append(loc)
    items = []
    for u in urls:
        path = urlparse(u).path or '/'
        if path in ('/', '') or re.search(r'/(blog|clanky|kontakty?|obchodni-podminky|faq|cs/cookies)/', path):
            continue
        if rules and not allowed(rules, u):
            continue
        page = _body(polite(s, u, rules, timeout=30))
        if not page:
            continue
        row = _shoptet_parse(page, path)
        if row:
            items.append(row)
    cur = next((r[7] for r in items if r[7]), '')
    log(f'shoptet adapter {host}: {len(items)} items priced={sum(1 for r in items if r[6])} from {len(urls)} urls')
    return items, cur, 'shoptet', False


ADAPTERS.update({h: shoptet for h in SHOPTET_HOSTS})


# BL-80: The Bullish Shop (www.thebullish.shop, custom Next.js). Public JSON at
# /products.json (one request): id, title, USD price, images, category, collection.
# Product page is /product/<id>. The shop prices in USD (page renders "$" + amount
# or sats). No stock field is published, so stock stays unknown ('').
BULLISH_HOSTS = {'www.thebullish.shop', 'thebullish.shop'}


def bullishshop(s, base, rules, polite, allowed, log=_log):
    origin = 'https://www.thebullish.shop'
    r = polite(s, origin + '/products.json', rules, accept_json=True, timeout=30)
    try:
        data = r.json() if getattr(r, 'status_code', 0) == 200 else []
    except Exception:
        data = []
    items = []
    for p in data if isinstance(data, list) else []:
        if not isinstance(p, dict):
            continue
        pid = (p.get('id') or '').strip()
        title = _txt(p.get('title'))
        if not pid or not title:
            continue
        imgs = p.get('images') or []
        img = (imgs[0].get('src') if imgs and isinstance(imgs[0], dict) else '') or ''
        if img.startswith('/'):
            img = origin + img
        price = p.get('price')
        pr = _price_str(price) if isinstance(price, (int, float)) and price > 0 else ''
        cat = (p.get('category') or '').strip()
        cols = [c for c in (p.get('collection') or []) if isinstance(c, str)]
        items.append([title[:110], f'/product/{pid}', 'p', ' '.join([cat] + cols)[:80], img,
                      cat[:60] + '|' + ','.join(cols)[:160], pr, 'USD' if pr else '', ''])
    log(f'bullishshop adapter: {len(items)} items priced={sum(1 for r_ in items if r_[6])}')
    return items, 'USD', 'bullishshop', False


ADAPTERS.update({h: bullishshop for h in BULLISH_HOSTS})
LIGHT_JSON_HOSTS.update(BULLISH_HOSTS)


# BL-80: Wayland Games (www.waylandgames.co.uk, Magento 2, ~52k products). The storefront's own public
# GraphQL endpoint (/graphql, not disallowed in robots.txt) returns name, url_key, image, GBP price and the
# shop's own stock_status, 100 rows per request (~520 requests, full pass only). Sent with our honest
# User-Agent; the browser-impersonating generic crawler gets a bot challenge there, an identified bot does not.
# Stock: IN_STOCK -> in, OUT_OF_STOCK -> out; anything else stays unknown ('').
WAYLAND_HOSTS = {'www.waylandgames.co.uk', 'waylandgames.co.uk'}
_HONEST_UA = 'BitcoinListingsBot/1.0 (+https://bitcoinlistings.org/bot)'
WAYLAND_BUDGET_SECS = 25 * 60


def waylandgames(s, base, rules, polite, allowed, log=_log):
    import time as _t
    origin = 'https://www.waylandgames.co.uk'
    url = origin + '/graphql'
    if rules and not allowed(rules, url):
        log('wayland adapter: /graphql disallowed by robots.txt')
        return [], 'GBP', '', False
    q = ('query($n:Int!,$p:Int!){products(search:"",pageSize:$n,currentPage:$p){total_count items{'
         'name sku url_key stock_status small_image{url} '
         'price_range{minimum_price{final_price{value currency}}}}}}')
    items, seen, cur, total, truncated = [], set(), 'GBP', 0, False
    t0 = _t.time()
    delay = max(float((rules or {}).get('delay') or 0), 0.4)
    page = 1
    while True:
        if _t.time() - t0 > WAYLAND_BUDGET_SECS:
            truncated = True
            log(f'wayland adapter: time budget hit at page {page}')
            break
        # Plain system curl with the honest UA (no browser impersonation). A 403/challenge ends the crawl
        # (never retried, never switched to another client); only transient 429/5xx/timeouts are retried.
        j, code = None, ''
        for attempt in range(4):
            try:
                import subprocess
                out = subprocess.run(
                    ['curl', '-s', '--max-time', '45', '-A', _HONEST_UA, '-H', 'Content-Type: application/json',
                     '-H', 'Accept: application/json', '-d', json.dumps({'query': q, 'variables': {'n': 100, 'p': page}}),
                     '-w', '\n%{http_code}', url],
                    capture_output=True, text=True, timeout=60).stdout
                body, _, code = out.rpartition('\n')
                code = code.strip()
                j = json.loads(body) if code == '200' else None
            except Exception:
                j, code = None, 'err'
            if j is not None or code == '403':
                break
            log(f'wayland adapter: page {page} http {code}; retry {attempt + 1}')
            _t.sleep(15 * (attempt + 1))
        pr = ((j or {}).get('data') or {}).get('products') if isinstance(j, dict) else None
        if not pr:
            truncated = True if page == 1 or items else False
            if page > 1 and not items:
                truncated = True
            log(f'wayland adapter: page {page} failed; stopping with {len(items)}')
            break
        total = pr.get('total_count') or total
        rows = pr.get('items') or []
        if not rows:
            break
        for p in rows:
            key = (p.get('url_key') or '').strip()
            name = _txt(p.get('name'))
            if not key or not name or p.get('sku') in seen:
                continue
            seen.add(p.get('sku'))
            fp = (((p.get('price_range') or {}).get('minimum_price') or {}).get('final_price') or {})
            v = fp.get('value')
            price = _price_str(v) if isinstance(v, (int, float)) and v > 0 else ''
            c = fp.get('currency') or 'GBP'
            cur = c or cur
            img = ((p.get('small_image') or {}).get('url') or '')
            st = (p.get('stock_status') or '').upper()
            stock = 'in' if st == 'IN_STOCK' else ('out' if st == 'OUT_OF_STOCK' else '')
            items.append([name[:110], '/' + key, 'p', '', img, '', price, c if price else '', stock])
        if page * 100 >= total:
            break
        page += 1
        _t.sleep(delay)
    if total and len(items) < total * 0.9:
        truncated = True
    log(f'wayland adapter: {len(items)} of {total} items priced={sum(1 for r_ in items if r_[6])}')
    return items, cur, 'wayland-graphql', truncated


ADAPTERS.update({h: waylandgames for h in WAYLAND_HOSTS})


# BL-80: generic rotating sitemap + JSON-LD adapter (zero AI). For shops with no platform API whose
# product pages carry schema.org Product JSON-LD (uhrzeit.org: 5,006 product URLs). Config per host in
# data/sitemap_ld_shops.json: {"hosts": {host: {"sitemaps": [...], "url_re": "...", "full_budget": s,
# "light_budget": s, "delay": s}}}. Each pass fetches unseen product pages first, then the oldest, within
# the budget, with our honest UA (plain requests) at >= 1 s per request and robots.txt respected.
# Per-URL results persist in data/sitemap_ld_state/<host>.json, so the whole catalog is returned every
# pass and each page is re-read on rotation (prices, stock). Rows older than MAX_AGE_DAYS are dropped
# rather than shown with an old price. URLs gone from the sitemap are dropped.
SITEMAP_LD_CFG = Path((_paths.ROOT_S + '/data/sitemap_ld_shops.json')) if 'Path' in globals() else None
SITEMAP_LD_STATE_DIR = (_paths.ROOT_S + '/data/sitemap_ld_state')
SITEMAP_LD_MAX_AGE_DAYS = 4


def _sld_cfg():
    import json as _j
    try:
        return _j.load(open((_paths.ROOT_S + '/data/sitemap_ld_shops.json'))).get('hosts') or {}
    except Exception:
        return {}


def _sld_stock(av):
    a = str(av or '').lower()
    if 'instock' in a or 'in_stock' in a or 'limitedavailability' in a:
        return 'in'
    if 'outofstock' in a or 'soldout' in a or 'discontinued' in a:
        return 'out'
    if 'preorder' in a or 'backorder' in a:
        return 'preorder'
    return ''


def _sld_typed(page, types):
    """JSON-LD items of the given @types (lower-case) that carry offers; same shape parse_jsonld_products returns."""
    import json as _j, re as _re
    want = {str(t).lower() for t in (types or [])}
    out = []
    for m in _re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page or '', _re.S | _re.I):
        try:
            j = _j.loads(m.group(1))
        except Exception:
            continue
        stack = j if isinstance(j, list) else (j.get('@graph', [j]) if isinstance(j, dict) else [])
        stack = list(stack) if isinstance(stack, list) else [stack]
        while stack:
            it = stack.pop()
            if isinstance(it, list):
                stack.extend(it); continue
            if not isinstance(it, dict):
                continue
            t = it.get('@type'); ts = t if isinstance(t, list) else [t]
            if any(str(x).lower() in want for x in ts if x) and it.get('offers') and it.get('name'):
                out.append(it)
    return out


def sitemap_ld(s, base, rules, polite, allowed, log=_log):
    import json as _j, os as _os, re as _re, time as _t, gzip as _gz
    import requests as _rq
    from urllib.parse import urlparse as _up
    import refresh_products as _rp
    host = _up(base).netloc.lower().split(':')[0]
    cfg = _sld_cfg().get(host) or _sld_cfg().get(host.removeprefix('www.')) or {}
    origin = f'https://{host}'
    light = bool(getattr(_rp, 'JSON_ONLY', False))
    budget = float(_os.environ.get('BLS_SLD_BUDGET') or cfg.get('light_budget' if light else 'full_budget') or (150 if light else 1500))
    # Never exceed the running pass's per-shop wall clock (or remaining time on it).
    shop_dl = float(getattr(getattr(_rp, '_tl', None), 'deadline', 0) or 0)
    if shop_dl:
        budget = min(budget, max(1.0, shop_dl - _t.time()))
    elif getattr(_rp, 'SHOP_BUDGET', 0):
        budget = min(budget, float(_rp.SHOP_BUDGET))
    delay = max(float(cfg.get('delay') or 1.0), float((rules or {}).get('delay') or 0), 1.0)
    url_re = _re.compile(cfg.get('url_re') or r'.')
    hs = _rq.Session(); hs.headers['User-Agent'] = _HONEST_UA
    def g(u, to=20):
        # Stop immediately when the shop or host cap is exhausted (do not bypass polite() caps).
        dl = float(getattr(getattr(_rp, '_tl', None), 'deadline', 0) or 0)
        if dl and _t.time() > dl:
            getattr(_rp, '_tl', None) and setattr(_rp._tl, 'budget_hit', True)
            return 'host-budget'
        cap = int(getattr(_rp, 'MAX_REQUESTS_PER_HOST', 0) or 0)
        if cap:
            host_k = _up(u).netloc.lower()
            with getattr(_rp, '_hit_lock'):
                if _rp._host_requests[host_k] >= cap:
                    return 'host-budget'
                _rp._host_requests[host_k] += 1
        try:
            return hs.get(u, timeout=(10, min(int(to), 20)))
        except Exception as e:
            return e
    # sitemap -> candidate URLs
    q, seen, urls = list(cfg.get('sitemaps') or [origin + '/sitemap.xml']), set(), []
    while q and len(seen) < 60:
        sm = q.pop(0)
        if sm in seen:
            continue
        seen.add(sm)
        r = g(sm, 60)
        if r == 'host-budget' or isinstance(r, Exception) or getattr(r, 'status_code', 0) != 200:
            continue
        b = r.content
        if b[:2] == b'\x1f\x8b':
            try: b = _gz.decompress(b)
            except Exception: pass
        t = b.decode('utf-8', 'replace')
        locs = [x.strip() for x in _re.findall(r'<loc>\s*([^<]+?)\s*</loc>', t)]
        if '<sitemapindex' in t[:4000]:
            q.extend(locs)
        else:
            urls.extend(u for u in locs if url_re.search(u) and (not rules or allowed(rules, u) or _rp.despite_robots(base)))
    urls = list(dict.fromkeys(urls))
    _os.makedirs(SITEMAP_LD_STATE_DIR, exist_ok=True)
    sp = _os.path.join(SITEMAP_LD_STATE_DIR, host + '.json')
    try:
        st = _j.load(open(sp))
    except Exception:
        st = {}
    live = set(urls)
    st = {u: v for u, v in st.items() if u in live}
    order = [u for u in urls if u not in st] + sorted((u for u in urls if u in st), key=lambda u: st[u].get('at', 0))
    t0, n_fetch, n_ok, n_fail = _t.time(), 0, 0, 0
    for u in order:
        if _t.time() - t0 > budget:
            break
        r = g(u)
        if r == 'host-budget':
            getattr(_rp, '_tl', None) and setattr(_rp._tl, 'budget_hit', True)
            log(f'sitemap_ld {host}: shop/host budget hit after {n_fetch} fetches, stopping')
            break
        n_fetch += 1
        if isinstance(r, Exception) or getattr(r, 'status_code', 0) != 200:
            n_fail += 1
            code = getattr(r, 'status_code', 0)
            if code in (403, 429) or (not isinstance(r, Exception) and r.headers.get('cf-mitigated')):
                log(f'sitemap_ld {host}: {code} challenge/rate limit, stopping this pass')
                break
            if code in (404, 410):
                st.pop(u, None)
            _t.sleep(delay)
            continue
        prods = _rp.parse_jsonld_products(r.text)
        if not prods and cfg.get('ld_types'):
            prods = _sld_typed(r.text, cfg.get('ld_types'))   # e.g. schema.org Service pages with offers (r241ln)
        item = None
        if prods:
            p = prods[0]
            item = _rp.jsonld_item(p, origin + '/')
            if item:
                offers = p.get('offers')
                o0 = offers[0] if isinstance(offers, list) and offers else offers
                stock = _sld_stock((o0 or {}).get('availability') if isinstance(o0, dict) else '')
                cat = p.get('category') if isinstance(p.get('category'), str) else ''
                br = p.get('brand')
                brand = (br.get('name') if isinstance(br, dict) else br) if br else ''
                cat_leaf = cat.split('>')[-1].strip() if cat else ''
                item = [item[0], item[1], 'p', ' '.join(x for x in (brand, cat_leaf) if x)[:80], item[4],
                        (cat_leaf[:60] + '|' + (brand or ''))[:200], item[6], item[7] if item[6] else '', stock]
        if item:
            st[u] = {'at': _t.time(), 'item': item}
            n_ok += 1
        else:
            st.pop(u, None)          # not a product page (no Product JSON-LD)
        _t.sleep(delay)
    tmp = sp + '.tmp'
    _j.dump(st, open(tmp, 'w'), ensure_ascii=False)
    _os.replace(tmp, sp)
    cutoff = _t.time() - float(cfg.get('max_age_days') or SITEMAP_LD_MAX_AGE_DAYS) * 86400
    items = [v['item'] for v in st.values() if v.get('at', 0) >= cutoff and v.get('item')]
    cur = next((it[7] for it in items if len(it) > 7 and it[7]), '')
    covered = sum(1 for u in urls if u in st)
    log(f'sitemap_ld {host}: {len(urls)} sitemap URLs, fetched {n_fetch} ({n_ok} products, {n_fail} failed) '
        f'in {int(_t.time() - t0)}s; catalog {len(items)}; covered {covered}/{len(urls)}')
    return items, cur, 'sitemap-ld', covered < len(urls)


for _h in _sld_cfg():
    for _h2 in (_h, _h + ':443'):
        ADAPTERS[_h2] = sitemap_ld
        LIGHT_JSON_HOSTS.add(_h2)


# BL-80: Square Online (editmysite) storefronts, e.g. Trails Coffee (trailscoffee.com -> shop.trailscoffee.com).
# The storefront's own public product API (cdn5.editmysite.com .../users/<user_id>/sites/<site_id>/products)
# returns name, link, price (shop currency, from the page's "currency"), images and sold-out badges.
# Stock: out_of_stock badge -> out; tracked inventory > 0 -> in; otherwise unknown ('').
SQUARE_HOSTS = {'trailscoffee.com': 'https://shop.trailscoffee.com', 'www.trailscoffee.com': 'https://shop.trailscoffee.com',
                'shop.trailscoffee.com': 'https://shop.trailscoffee.com'}


def squareonline(s, base, rules, polite, allowed, log=_log):
    import re as _re, requests as _rq
    from urllib.parse import urlparse as _up
    shop = SQUARE_HOSTS.get(_up(base).netloc.lower()) or base.rstrip('/')
    hs = _rq.Session(); hs.headers['User-Agent'] = _HONEST_UA
    try:
        page = hs.get(shop + '/', timeout=(15, 40)).text
    except Exception as e:
        log(f'squareonline {shop}: {e}'); return [], '', '', False
    uid = _re.search(r"user_id:\s*'(\d+)'", page); sid = _re.search(r"site_id:\s*'(\d+)'", page)
    cur = (_re.search(r'currency":"([A-Z]{3})', page) or [None, ''])[1]
    if not (uid and sid and cur):
        log(f'squareonline {shop}: ids/currency not found'); return [], '', '', False
    items, pg = [], 1
    while pg <= 50:
        u = (f'https://cdn5.editmysite.com/app/store/api/v28/editor/users/{uid[1]}/sites/{sid[1]}/products'
             f'?page={pg}&per_page=100&include=images')
        try:
            j = hs.get(u, timeout=(15, 60)).json()
        except Exception:
            break
        for p in j.get('data') or []:
            if p.get('visibility') != 'visible' or not p.get('name') or not p.get('absolute_site_link'):
                continue
            pr = p.get('price') or {}
            low = pr.get('low_subunits')
            price = f'{low / 100:.2f}' if isinstance(low, (int, float)) and low > 0 else ''
            imgs = ((p.get('images') or {}).get('data') or [])
            img = imgs[0].get('absolute_url') if imgs and isinstance(imgs[0], dict) else ''
            b = p.get('badges') or {}; inv = p.get('inventory') or {}
            stock = 'out' if b.get('out_of_stock') or inv.get('all_variations_sold_out') else ('in' if inv.get('enabled') and (inv.get('total') or 0) > 0 else '')
            path = '/' + p['absolute_site_link'].split('/', 3)[-1]
            items.append([_txt(p['name'])[:110], path, 'p', (p.get('product_type') or '')[:80], img, '|', price, cur if price else '', stock])
        tp = ((j.get('meta') or {}).get('pagination') or {}).get('total_pages') or 1
        if pg >= tp:
            break
        pg += 1
    log(f'squareonline {shop}: {len(items)} items')
    return items, cur, 'squareonline', False


ADAPTERS.update({h: squareonline for h in SQUARE_HOSTS})
LIGHT_JSON_HOSTS.update(SQUARE_HOSTS)
