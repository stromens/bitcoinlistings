"""Product stock status from shop signals only. Never guess.

Values stored on a catalog row (index 8):
  'in'        — shop said the product is in stock
  'out'       — shop said it is sold out / not purchasable
  'preorder'  — shop said pre-order / pre-sale / back-order
  ''          — no signal (UI shows no label)
"""
from __future__ import annotations
import json
import re

IN = 'in'
OUT = 'out'
PRE = 'preorder'

# schema.org / Offer availability token, last path segment, case-insensitive
_OUT = {'outofstock', 'soldout', 'discontinued', 'outofstore'}
_IN = {'instock', 'instoreonly', 'limitedavailability', 'onlineonly', 'instore'}
_PRE = {'preorder', 'presale', 'backorder'}


def norm_avail(val) -> str:
    if val is None or val is False:
        return ''
    if val is True:
        return IN
    if isinstance(val, dict):
        val = val.get('@id') or val.get('url') or val.get('name') or val.get('value') or ''
    if isinstance(val, (list, tuple)):
        flags = [norm_avail(v) for v in val]
        flags = [f for f in flags if f]
        if IN in flags:
            return IN
        if PRE in flags:
            return PRE
        if flags and all(f == OUT for f in flags):
            return OUT
        return ''
    s = re.sub(r'[^a-z]', '', str(val).lower().rsplit('/', 1)[-1])
    if s in _OUT:
        return OUT
    if s in _IN:
        return IN
    if s in _PRE:
        return PRE
    return ''


def from_shopify(product: dict) -> str:
    if not isinstance(product, dict):
        return ''
    if isinstance(product.get('available'), bool):
        return IN if product['available'] else OUT
    flags = []
    for v in product.get('variants') or []:
        if not isinstance(v, dict) or 'available' not in v:
            continue
        a = v.get('available')
        if a is None:
            continue
        flags.append(a in (True, 'true', 'True', 1, '1'))
    if not flags:
        return ''
    return IN if any(flags) else OUT


def from_woo(p: dict) -> str:
    if not isinstance(p, dict):
        return ''
    has = False
    if 'is_in_stock' in p and p.get('is_in_stock') is not None:
        has = True
        if p.get('is_in_stock') is False or p.get('is_in_stock') in ('false', 'outofstock', 'out-of-stock', 0, '0'):
            return OUT
        if p.get('is_in_stock') is True or p.get('is_in_stock') in ('true', 'instock', 'in-stock', 1, '1'):
            # still honour is_purchasable when it is explicitly false
            if p.get('is_purchasable') is False:
                return OUT
            return IN
    avail = p.get('availability') or (p.get('stock_status') if 'stock_status' in p else None)
    if avail not in (None, ''):
        has = True
        st = norm_avail(avail)
        if st:
            return st
        s = re.sub(r'[^a-z]', '', str(avail).lower())
        if s in ('outofstock', 'outofstock'):
            return OUT
        if s in ('instock',):
            return IN
        if s in ('onbackorder', 'backorder'):
            return PRE
    if p.get('is_purchasable') is False:
        return OUT
    return ''


def from_offers(obj) -> str:
    """schema.org Product / Offer availability. Empty when the offer has no signal."""
    if not isinstance(obj, dict):
        return ''
    flags = []
    av = obj.get('availability')
    if av not in (None, ''):
        st = norm_avail(av)
        if st:
            flags.append(st)
    offers = obj.get('offers')
    if isinstance(offers, dict):
        offers = [offers]
    if isinstance(offers, list):
        for o in offers:
            if not isinstance(o, dict):
                continue
            st = norm_avail(o.get('availability') or o.get('availabilityStarts') and '')
            # only availability, never infer from price
            if st:
                flags.append(st)
    if IN in flags:
        return IN
    if PRE in flags:
        return PRE
    if flags and all(f == OUT for f in flags):
        return OUT
    return ''


def from_payload(p: dict) -> str:
    """Best-effort stock from a platform product payload. Empty when no known field is present."""
    if not isinstance(p, dict):
        return ''
    st = from_shopify(p)
    if st:
        return st
    st = from_woo(p)
    if st:
        return st
    st = from_offers(p)
    if st:
        return st
    av2 = p.get('availabilityV2')
    if isinstance(av2, dict) and av2.get('status') not in (None, ''):
        st = norm_avail(av2.get('status'))
        if st:
            return st
        s = str(av2.get('status')).upper().replace(' ', '_').replace('-', '_')
        if s in ('IN_STOCK', 'AVAILABLE', 'IN STOCK'):
            # inventory.isInStock, when present, is the more specific signal
            pass
        elif s in ('OUT_OF_STOCK', 'SOLD_OUT', 'UNAVAILABLE', 'NOT_AVAILABLE'):
            return OUT
        elif s in ('PREORDER', 'PRE_ORDER', 'BACKORDER', 'BACK_ORDER'):
            return PRE
    for key in ('stock_status', 'inventoryStatus', 'inventory_status', 'availability', 'availabilityStatus'):
        if p.get(key) not in (None, ''):
            st = norm_avail(p.get(key))
            if st:
                return st
            s = str(p.get(key)).upper().replace(' ', '_').replace('-', '_')
            if s in ('IN_STOCK', 'AVAILABLE', 'IN STOCK'):
                return IN
            if s in ('OUT_OF_STOCK', 'SOLD_OUT', 'UNAVAILABLE', 'NOT_AVAILABLE'):
                return OUT
            if s in ('PREORDER', 'PRE_ORDER', 'BACKORDER', 'BACK_ORDER'):
                return PRE
    inv = p.get('inventory') or p.get('inventoryItem') or {}
    if isinstance(inv, dict):
        if isinstance(inv.get('isInStock'), bool):
            return IN if inv['isInStock'] else OUT
        if isinstance(inv.get('isAvailable'), bool):
            return IN if inv['isAvailable'] else OUT
    if isinstance(av2, dict):
        s = str(av2.get('status') or '').upper().replace(' ', '_').replace('-', '_')
        if s in ('IN_STOCK', 'AVAILABLE', 'IN STOCK'):
            return IN
    return ''


def _iter_scripts(html: str, typ: str):
    typ = typ.lower()
    for m in re.finditer(r'<script([^>]*)>(.*?)</script>', html or '', re.I | re.S):
        attrs = m.group(1) or ''
        am = re.search(r'type\s*=\s*["\']?([^"\'\s>]+)', attrs, re.I)
        if not am:
            continue
        got = am.group(1).lower()
        # 'json' must not also match application/ld+json
        if typ in ('ld+json', 'application/ld+json'):
            if 'ld+json' not in got:
                continue
        elif typ in ('json', 'application/json'):
            if 'json' not in got or 'ld+json' in got:
                continue
        elif typ not in got:
            continue
        yield (m.group(2) or '').strip()


def _json_ld_blocks(html: str):
    blocks = []
    if not html:
        return blocks
    for raw in _iter_scripts(html, 'ld+json'):
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except Exception:
            continue
        stack = obj if isinstance(obj, list) else [obj]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                blocks.append(node)
                for k in ('@graph', 'mainEntity', 'itemListElement', 'item', 'offers'):
                    v = node.get(k)
                    if isinstance(v, list):
                        stack.extend(v)
                    elif isinstance(v, dict):
                        stack.append(v)
    return blocks


def coinsbee_visible_oos(html: str) -> str:
    """Only if the out-of-stock form is actually shown (not d-none / hidden).

    CoinsBee SSR always includes a hidden #out-of-stock-form template and often
    stale JSON-LD InStock; the live UI is filled by a robots-disallowed API.
    Hidden template text is not a signal. Visible form (no d-none) is.
    """
    if not html:
        return ''
    m = re.search(r'<div[^>]*\bid=["\']?out-of-stock-form\b[^>]*>', html, re.I)
    if not m:
        return ''
    tag = m.group(0)
    classes = ' '.join(re.findall(r'class=["\']([^"\']*)["\']', tag, re.I))
    classes += ' ' + ' '.join(re.findall(r'\bclass=([\w:-]+)', tag, re.I))
    cls = classes.lower()
    if re.search(r'\b(d-none|hidden|d-invisible|invisible|sr-only)\b', cls):
        return ''
    return OUT


def from_html(html: str, *, skip_jsonld: bool = False) -> str:
    """Stock from a public product page. Empty when the page has no signal."""
    if not html:
        return ''
    flags = []
    vis = coinsbee_visible_oos(html)
    if vis:
        flags.append(vis)
    if not skip_jsonld:
        for block in _json_ld_blocks(html):
            st = from_offers(block)
            if st:
                flags.append(st)
    meta = re.search(
        r'property=["\']product:availability["\'][^>]*content=["\']([^"\']+)',
        html, re.I,
    ) or re.search(
        r'content=["\']([^"\']+)["\'][^>]*property=["\']product:availability["\']',
        html, re.I,
    )
    if meta:
        st = norm_avail(meta.group(1))
        if st:
            flags.append(st)
    # Shopify / Woo product JSON inlined on the page (not a separate API host).
    # Do not re-walk JSON-LD here; that is handled above and can be skipped
    # for shops whose JSON-LD availability is known to be stale (CoinsBee).
    for raw in _iter_scripts(html, 'json'):
        if not raw or raw[:1] not in '{[':
            continue
        try:
            obj = json.loads(raw)
        except Exception:
            continue
        stack = obj if isinstance(obj, list) else [obj]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(n for n in node if isinstance(n, (dict, list)))
            elif isinstance(node, dict):
                st = from_payload(node)
                if st:
                    flags.append(st)
                    break
    if IN in flags:
        return IN
    if PRE in flags:
        return PRE
    if flags and all(f == OUT for f in flags):
        return OUT
    return ''
