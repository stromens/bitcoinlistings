#!/usr/bin/env python3
"""Re-read small hand-built catalogs from the shop's own pages. Zero AI.

Some listed shops (software vendors with a plain purchase form) have no product feed,
so refresh_products.py finds 0 and their hand-built crawl/products/<id>.json would never be
reconfirmed and freshness_guard would hide it after 48 h. This step re-extracts every
item (name, URL, image, price, currency) from the shop's live pages with fixed per-shop
rules. Only when every price is read from the page is the catalog rewritten with a new
fetchedAt; otherwise the file is left alone (so a shop that changed is hidden by the
normal stale rule instead of showing an old price). Log: logs/manual_catalogs.json.
"""
from __future__ import annotations
import _paths  # noqa: E402
import datetime as dt, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(_paths.ROOT_S)
LIVE = ROOT / 'crawl' / 'products'
LOG = ROOT / 'logs' / 'manual_catalogs.json'
UA = 'Mozilla/5.0 (compatible; BitcoinListingsBot/1.0; +https://bitcoinlistings.org)'

def get(u: str) -> str:
    r = subprocess.run(['curl', '-sL', '-m', '25', '-A', UA, u], capture_output=True, text=True, errors='ignore')
    return r.stdout

def text(h: str) -> str:
    import html
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h)))

def excel_pratique():
    base = 'https://excel-pratique.com'
    apps = ['gestion-stock', 'gestion-projets', 'gestion-bom', 'gestion-contacts']
    items = []
    for a in apps:
        u = f'{base}/fr/logiciels/{a}'
        t = get(u)
        buy = sorted(set(re.findall(r'https://excel-pratique.com/fr/logiciels/achat-[a-z_-]+', t)))
        og = re.search(r'property="og:image" content="([^"]+)"', t)
        h1 = re.search(r'<h1[^>]*>(.*?)</h1>', t, re.S)
        if not (buy and og and h1):
            return None, f'{a}: page parts missing'
        bt = get(buy[0])
        m = re.search(r'name="nb_licences_0">\s*<option value="1">[^<(]*\(([\d.,]+)\s*€', bt)
        if not m:  # Contacts-Pratique: version radio, first = "sans accès au code VBA"
            m = re.search(r'id="version_0">\s*<label for="version_0">.*?<span class="vert_b">([\d.,]+)\s*€', bt, re.S)
        if not m:
            return None, f'{a}: no 1-licence price'
        name = re.sub(r'<[^>]+>|\s+', ' ', h1.group(1)).strip()
        items.append([name, u.replace(base, ''), 'p', '', og.group(1), '', m.group(1).replace(',', '.'), 'EUR'])
    return {'base': base + '/', 'src': 'manual_catalogs', 'items': items}, 'ok'

def code_sector():
    base = 'https://codesector.com'
    t = text(get(base + '/purchase'))
    # The bitcoin (CoinPayments: Bitcoin, Lightning) section of the purchase page.
    m = re.search(r'Bitcoin, Lightning[^$]{0,200}?(TeraCopy Pro for Windows \$(\d+(?:\.\d+)?)).{0,60}?(Direct Folders Pro for Windows \$(\d+(?:\.\d+)?))', t)
    if not m:
        return None, 'purchase page: Bitcoin/Lightning prices not found'
    imgs = {'/teracopy': 'https://codesector.com/img/teracopy/filelist.webp',
            '/directfolders': 'https://codesector.com/img/directfolders/main.webp'}
    for u in imgs.values():
        r = subprocess.run(['curl', '-sI', '-m', '20', '-A', UA, '-o', '/dev/null', '-w', '%{http_code}', u], capture_output=True, text=True)
        if r.stdout.strip() != '200':
            return None, f'image {u} {r.stdout.strip()}'
    items = [['TeraCopy Pro for Windows', '/teracopy', 'p', '', imgs['/teracopy'], '', m.group(2), 'USD'],
             ['Direct Folders Pro for Windows', '/directfolders', 'p', '', imgs['/directfolders'], '', m.group(4), 'USD']]
    return {'base': base + '/', 'src': 'manual_catalogs', 'items': items}, 'ok'


def weingut_baeder():
    """Estate wines on shop.weingutbaeder.de (custom PHP shop, no product feed)."""
    import html as htmlmod
    base = 'https://shop.weingutbaeder.de'
    home = get(base + '/')
    pids = {}
    for pid, slug in re.findall(r'/9/pid/(\d+)/([^"\s?#]+)', home):
        pids[pid] = f'/9/pid/{pid}/{slug}' if slug.endswith('.htm') else f'/9/pid/{pid}/{slug}.htm'
    if len(pids) < 10:
        return None, f'homepage: only {len(pids)} product urls'
    items = []
    for pid, path in sorted(pids.items(), key=lambda x: int(x[0])):
        body = get(base + path)
        title_m = re.search(r'<title>([^<]+)', body)
        title = htmlmod.unescape(title_m.group(1)).strip() if title_m else ''
        h1 = re.search(r'<div class="productdetails-content">[\s\S]*?<h1[^>]*>(.*?)</h1>', body)
        name = htmlmod.unescape(re.sub(r'<[^>]+>|\s+', ' ', h1.group(1))).strip() if h1 else ''
        jahr = re.search(r'<p class="jahrgang">\s*([^<]+?)\s*</p>', body)
        year = htmlmod.unescape(jahr.group(1)).strip() if jahr else ''
        if year and name and year not in name and name != 'Weinshop':
            full = f'{year} {name}'
        else:
            full = name if name != 'Weinshop' else title
        block = re.search(r'<div class="productdetails-content">(.*?)<div class="orderarea">', body, re.S)
        zone = block.group(1) if block else body
        pr = re.search(r'<p class="preis">\s*([\d.,]+)\s*€', zone) or re.search(r'<p class="preis">\s*([\d.,]+)\s*€', body)
        if not (full and pr):
            return None, f'{path}: name or price missing'
        raw = pr.group(1)
        price = raw.replace('.', '').replace(',', '.') if re.match(r'^\d+\.\d{3},\d{2}$', raw) else raw.replace(',', '.')
        img = re.search(r'<img class="productimage" src="([^"]+)"', body) or re.search(r'property="og:image" content="([^"]+)"', body)
        if not img:
            return None, f'{path}: image missing'
        image = img.group(1)
        if image.startswith('//'):
            image = 'https:' + image
        elif not image.startswith('http'):
            image = base + image
        avail = bool(re.search(r'class="lieferbarkeit available"', body)) or bool(re.search(r'sofort lieferbar', body, re.I))
        soldout = bool(re.search(r'nicht lieferbar|ausverkauft', body, re.I))
        stock = 'in' if avail and not soldout else ('' if not soldout else 'out')
        items.append([full, path, 'p', '', image, '|', price, 'EUR', stock])
    if not items:
        return None, 'no priced items'
    return {'base': base + '/', 'src': 'manual_catalogs', 'currency': 'EUR', 'items': items}, 'ok'



def sml_dual_market():
    """SML Dual Market: live USD prices from the shop's public /api/products; covers from /covers/<handle>."""
    import json as _json
    base = 'https://dual.scriptmasterlabs.com'
    raw = get(base + '/api/products')
    try:
        data = _json.loads(raw)
    except Exception:
        return None, 'api/products: not json'
    products = data.get('products') if isinstance(data, dict) else None
    if not isinstance(products, list) or not products:
        return None, 'api/products: no products'
    currency = (data.get('currency') or 'USD').upper()
    if currency != 'USD':
        return None, f'api/products: unexpected currency {currency}'
    items = []
    for p in products:
        handle = (p.get('handle') or '').strip()
        title = (p.get('title') or '').strip()
        price = p.get('price_usd')
        url = (p.get('url') or '').strip()
        if not handle or not title or price is None or not url:
            return None, f'missing fields for {handle or title or url}'
        try:
            price_f = float(price)
        except (TypeError, ValueError):
            return None, f'bad price for {handle}: {price!r}'
        if price_f < 0:
            return None, f'negative price for {handle}'
        path = url
        if path.startswith(base):
            path = path[len(base):] or '/'
        if not path.startswith('/'):
            path = '/product/' + handle
        image = f'{base}/covers/{handle}'
        cat = (p.get('category') or '').strip()
        fmt = (p.get('format') or '').strip()
        extra = '|'.join(x for x in (cat, fmt) if x)
        if len(title) > 110:
            title = title[:110].rstrip(' -|•·,;')
        items.append([title, path, 'p', '', image, extra, f'{price_f:.2f}', currency])
    return {'base': base + '/', 'src': 'manual_catalogs', 'currency': currency, 'items': items}, 'ok'


def ko_net():
    """Ko-Net VPS/hosting plans from the public Paymenter shop p.ko-net.ws (no feed)."""
    import html as htmlmod
    base = 'https://p.ko-net.ws'
    cats = ['vps', 'se2-vps', 'dedicated-servers', 'server-management', 'add-ons', 'colocation']
    items, seen = [], set()
    for c in cats:
        body = get(f'{base}/products/{c}')
        for card in re.split(r'<div class="flex flex-col bg-background-secondary', body)[1:]:
            nm = re.search(r'<h2[^>]*>(.*?)</h2>', card, re.S)
            pr = re.search(r'<h3[^>]*>\s*\$([\d,]+\.\d{2})', card)
            href = re.search(r'href="(https://p\.ko-net\.ws/products/[^"]+/[^"]+)"', card)
            img = re.search(r'<img src="([^"]+)"', card)
            if not (nm and href):
                continue
            name = htmlmod.unescape(re.sub(r'<[^>]+>|\s+', ' ', nm.group(1))).strip()
            url = href.group(1)
            if url in seen:
                continue
            if not pr:  # 'contact us' plans without a listed price are left out
                continue
            seen.add(url)
            image = ''
            if img:
                image = img.group(1) if img.group(1).startswith('http') else base + img.group(1)
            stock = 'out' if re.search(r'Out of Stock', card) else ''  # no badge: leave blank, never guess
            items.append([name, url, 'p', '', image, '', pr.group(1).replace(',', ''), 'USD', stock])
    if len(items) < 5:
        return None, f'only {len(items)} plans'
    return {'base': base, 'src': 'manual_catalogs', 'currency': 'USD', 'items': items}, ''

def zergrush():
    """Zergrush Hosting plans from the public WHMCS store whmcs.zergrush.org (no feed, no product images)."""
    import html as htmlmod
    base = 'https://whmcs.zergrush.org'
    items, seen = [], set()
    for c in ['cloud-vps', 'virtual-private-network']:
        body = get(f'{base}/index.php/store/{c}')
        for blk in re.split(r'<div class="product clearfix"', body)[1:]:
            nm = re.search(r'-name">(.*?)</span>', blk, re.S)
            pr = re.search(r'id="product\d+-price">(.*?)</div>', blk, re.S)
            href = re.search(r'href="(/index\.php/store/[^"#]+)"', blk)
            if not (nm and pr and href):
                continue
            m = re.search(r'€\s*([\d.]+(?:,\d{2})?)\s*EUR', text(pr.group(1)))
            if not m:
                continue
            url = base + href.group(1)
            if url in seen:
                continue
            seen.add(url)
            price = m.group(1).replace('.', '').replace(',', '.')
            name = htmlmod.unescape(re.sub(r'<[^>]+>|\s+', ' ', nm.group(1))).strip()
            items.append([name, url, 'p', '', '', '', price, 'EUR', ''])
    if len(items) < 5:
        return None, f'only {len(items)} plans'
    return {'base': base, 'src': 'manual_catalogs', 'currency': 'EUR', 'items': items}, ''

SHOPS = {
    'x87f85514a39c5ebd68527509': excel_pratique,
    'x26c8a307ca59ec894c5c9c89': code_sector,
    'x5df5bf3ca63563eb7fd1f7cb': weingut_baeder,
    'x9557761e121d98d7652399d3': sml_dual_market,
    'xdc25c7359f6370db826f3863': ko_net,
    'x963a84c97f4b1410cac077ff': zergrush,
}

def main() -> None:
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
    rep = {'at': now, 'shops': {}}
    for sid, fn in SHOPS.items():
        try:
            cat, why = fn()
        except Exception as e:  # never break the pipeline
            cat, why = None, f'error {e!r}'
        if cat and cat['items']:
            cat['fetchedAt'] = now
            p = LIVE / f'{sid}.json'
            tmp = p.with_suffix('.tmp')
            tmp.write_text(json.dumps(cat, ensure_ascii=False))
            tmp.replace(p)
            rep['shops'][sid] = {'ok': True, 'items': len(cat['items'])}
        else:
            rep['shops'][sid] = {'ok': False, 'why': why}
    LOG.write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: (v['items'] if v.get('ok') else v['why']) for k, v in rep['shops'].items()}))

if __name__ == '__main__':
    main()
