#!/usr/bin/env python3
"""Deterministic eSIM classifier (zero AI). Used by write_product_search.py on every index build,
so hourly/full refreshes and newly added shops keep eSIM data plans in their own section
(app/public/es/, /esims) instead of the main product search (app/public/ps/).

Product rule (any of):
  * the shop's own product type / category says eSIM ("esim", "eSIMs", "eSIM data plan")
  * the title has the word eSIM / e-SIM / eSIMs, and is not a device or accessory
    (iPhone "eSIM only", eSIM routers, cases, SIM holders/trays/ejectors ...)
  * the title says "data plan / data package / data bundle" together with a GB/MB/unlimited/days size
  * the shop is an eSIM shop by its own name (eSIM4Bitcoin, eSimWay, esim21, ...) or listed in
    data/esim_overrides.json "shops", and the title is not a clear non-eSIM line (VPN, phone number, gift card)
Never matched: shops in data/esim_overrides.json "excludeShops"; titles in "excludeTitles" (regex list).

Shop rule (for the "Shops that sell eSIMs" list on /esims): its own name or description mentions eSIM,
or it has at least one eSIM product. Shops are never hidden: they stay on /shops and /shop/<slug>.
"""
from __future__ import annotations
import _paths  # noqa: E402
import json, os, re

B = _paths.ROOT_S
OVERRIDES = f'{B}/data/esim_overrides.json'

DASH = r'[\s\-\u2010\u2011\u2012\u2013\u2014_]?'
ESIM_WORD = re.compile(r'\be' + DASH + r'sims?\b', re.I)
# shop names: 'eSIM4Bitcoin', 'eSimWay', 'esim21', 'CryptoeSIM', 'eSIM.eco'
ESIM_NAME = re.compile(r'e' + DASH + r'sims?(?![a-rt-z])|\besim', re.I)
DATA_PLAN = re.compile(r'\b(?:mobile )?data' + DASH + r'(?:plans?|packages?|bundles?|packs?)\b', re.I)
SIZE = re.compile(r'\b\d+(?:[.,]\d+)?' + r'\s?(?:gb|mb)\b|\bunlimited\b|\b\d+\s?(?:days?|tage|d[ií]as|jours|dagar|dagen|giorni)\b', re.I)
# devices and accessories that merely mention eSIM support
DEVICE = re.compile(
    r'\b(?:i?phones?|iphone\w*|ipad\w*|galaxy|pixel|smartphones?|handys?|tablets?|watch(?:es)?|routers?|modems?|mifi|'
    r'laptops?|macbook\w*|notebooks?|ssd|nvme|ram|unlocked|refurbished|condition|cases?|covers?|holders?|adapters?|adaptors?|'
    r'trays?|ejector\w*|readers?|cutters?|stickers?|chargers?|cables?|antennas?|teltonika|rut\d+|sim ?card ?holder|'
    r'storage)\b', re.I)
NON_ESIM = re.compile(r'\b(?:vpn|phone ?numbers?|virtual numbers?|numbers?|sms|gift ?cards?|vouchers?|top' + DASH + r'ups?|t-?shirts?|hoodies?|merch|stickers?|donation)\b', re.I)

_OV = None
def overrides() -> dict:
    global _OV
    if _OV is None:
        try:
            _OV = json.load(open(OVERRIDES))
        except Exception:
            _OV = {}
        _OV['_xt'] = [re.compile(x, re.I) for x in (_OV.get('excludeTitles') or [])]
    return _OV


def shop_named_esim(name: str, website: str = '') -> bool:
    host = re.sub(r'^https?://(www\.)?', '', (website or '').lower()).split('/')[0]
    return bool(ESIM_NAME.search(name or '') or ESIM_NAME.search(host))


def dedicated_shop(sid: str, name: str, website: str = '') -> bool:
    ov = overrides()
    if sid in set(ov.get('excludeShops') or []):
        return False
    return sid in set(ov.get('shops') or []) or shop_named_esim(name, website)


def shop_mentions_esim(name: str, description: str, website: str = '') -> bool:
    return shop_named_esim(name, website) or bool(ESIM_WORD.search(description or ''))


def is_esim_type(ptype: str) -> bool:
    t = (ptype or '').split('|')[0].strip()
    return bool(t) and (bool(ESIM_WORD.search(t)) or t.lower() in ('esim', 'esims', 'e-sim', 'data plan', 'data plans', 'esim data plan'))


def is_esim_title(title: str) -> bool:
    t = title or ''
    if ESIM_WORD.search(t):
        return not DEVICE.search(t)
    if DATA_PLAN.search(t) and SIZE.search(t):
        return not DEVICE.search(t)
    return False


def is_esim_product(sid: str, title: str, ptype: str = '', dedicated: bool = False) -> bool:
    ov = overrides()
    if sid in set(ov.get('excludeShops') or []):
        return False
    if any(rx.search(title or '') for rx in ov['_xt']):
        return False
    if is_esim_type(ptype):
        return True
    if is_esim_title(title):
        return True
    if dedicated and title and not NON_ESIM.search(title):
        return True
    return False


def norm_title(t: str) -> str:
    return re.sub(r'[^a-z0-9]+', ' ', (t or '').lower()).strip()


def shop_types(sid: str) -> dict:
    """normalised title -> shop's own product type ('type|tags') from crawl/products/<id>.json."""
    p = f'{B}/crawl/products/{sid}.json'
    out = {}
    try:
        data = json.load(open(p))
    except Exception:
        return out
    for x in data.get('items') or []:
        if isinstance(x, list) and x and len(x) > 5 and x[5]:
            out.setdefault(norm_title(x[0]), str(x[5]))
    return out


def needs_types(titles, name: str, description: str, website: str) -> bool:
    """Only read crawl files for shops that could have eSIM items (cheap pre-check)."""
    if shop_mentions_esim(name, description, website):
        return True
    return any(t and (ESIM_WORD.search(t) or DATA_PLAN.search(t)) for t in titles)
