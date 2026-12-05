#!/usr/bin/env python3
"""Rewrite outbound shop/product URLs through a confirmed affiliate link.

Canonical config: data/affiliate_links.json (copied to app/data/ at build).
Raw crawled catalogs, search-index website/base/paths, and gift-card offer
files are never mutated. Apply only when emitting a user-facing URL.

Zero AI tokens.
"""
from __future__ import annotations

import _paths  # noqa: E402
import json
import shutil
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qsl, quote, urlsplit, urlencode, urlunsplit

B = Path(_paths.ROOT_S)
CONFIG = B / 'data' / 'affiliate_links.json'
APP_CONFIG = B / 'app' / 'data' / 'affiliate_links.json'

MODES = ('param', 'template', 'shop_only')


def _norm_host(host: str) -> str:
    h = (host or '').strip().lower().rstrip('.')
    if h.startswith('www.'):
        h = h[4:]
    return h


def host_of(url: str) -> str:
    if not url:
        return ''
    raw = url.strip()
    if not raw:
        return ''
    if '://' not in raw:
        raw = 'https://' + raw
    try:
        return _norm_host(urlsplit(raw).hostname or '')
    except Exception:
        return ''


def load_config(path: Optional[Path] = None) -> dict[str, dict]:
    """Return {key: entry} skipping _-prefixed notes and invalid rows."""
    p = Path(path) if path else CONFIG
    if not p.is_file():
        return {}
    try:
        data = json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    # Allow {"links": {...}} or a flat map of id/host -> entry.
    if 'links' in data and isinstance(data['links'], dict) and not _looks_like_entry(data):
        data = data['links']
    out: dict[str, dict] = {}
    for key, entry in data.items():
        if not isinstance(key, str) or key.startswith('_'):
            continue
        parsed = _normalize_entry(entry)
        if parsed:
            out[key] = parsed
    return out


def _looks_like_entry(data: dict) -> bool:
    return isinstance(data.get('mode'), str) and data.get('mode') in MODES


def _normalize_entry(entry: Any) -> Optional[dict]:
    if not isinstance(entry, dict):
        return None
    mode = (entry.get('mode') or '').strip()
    if mode not in MODES:
        return None
    if mode == 'param':
        param = (entry.get('param') or '').strip()
        value = entry.get('value')
        if not param or value is None or str(value) == '':
            return None
        out = {'mode': 'param', 'param': param, 'value': str(value)}
        extra = entry.get('extra')
        if isinstance(extra, dict):
            cleaned = {}
            for k, v in extra.items():
                ks = str(k).strip()
                if not ks or v is None or str(v) == '':
                    continue
                if ks.lower() == param.lower():
                    continue
                cleaned[ks] = str(v)
            if cleaned:
                out['extra'] = cleaned
        return out
    if mode == 'template':
        template = (entry.get('template') or '').strip()
        if not template or '{url_encoded}' not in template and '{url}' not in template:
            return None
        return {'mode': 'template', 'template': template}
    url = (entry.get('url') or '').strip()
    if not url:
        return None
    return {'mode': 'shop_only', 'url': url}


def lookup(config: dict[str, dict], shop_id: str = '', url: str = '') -> Optional[tuple[str, dict]]:
    """Return (key, entry) preferring an exact shop id, then the URL host."""
    if shop_id and shop_id in config:
        return shop_id, config[shop_id]
    host = host_of(url)
    if not host:
        return None
    if host in config:
        return host, config[host]
    # also try the raw hostname key with www. stripped already; accept www. keys
    www = 'www.' + host
    if www in config:
        return www, config[www]
    return None


def lookup_shop(config: dict[str, dict], shop_id: str = '', website: str = '', base: str = '') -> Optional[tuple[str, dict]]:
    hit = lookup(config, shop_id, website or base)
    if hit:
        return hit
    if base and base != website:
        return lookup(config, '', base)
    return None


def _already_wrapped(url: str, template: str) -> bool:
    try:
        dest = urlsplit(url)
        # template may be "https://network.example/track?u={url_encoded}"
        prefix = template.split('{', 1)[0]
        src = urlsplit(prefix if '://' in prefix else url)
        if dest.hostname and src.hostname and _norm_host(dest.hostname) == _norm_host(src.hostname or ''):
            return True
    except Exception:
        return False
    return False


def _apply_param(url: str, param: str, value: str, extra: dict | None = None) -> str:
    parts = urlsplit(url)
    drop = {param.lower()}
    if extra:
        drop.update(str(k).lower() for k in extra if k)
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in drop]
    q.append((param, value))
    if extra:
        for k, v in extra.items():
            ks = str(k).strip()
            if not ks or v is None or str(v) == '':
                continue
            if ks.lower() == param.lower():
                continue
            q.append((ks, str(v)))
    return urlunsplit((parts.scheme, parts.netloc, parts.path or '/', urlencode(q, doseq=True), parts.fragment))


def _apply_template(url: str, template: str) -> str:
    if _already_wrapped(url, template):
        return url
    encoded = quote(url, safe='')
    return template.replace('{url_encoded}', encoded).replace('{url}', url)


def apply_affiliate(url: str, shop_id: str = '', kind: str = 'product', config: Optional[dict] = None, website: str = '', base: str = '') -> str:
    """Return the outbound URL. kind is 'product' or 'shop' (visit / homepage).

    shop_only replaces only the shop visit link (kind='shop'). param and
    template apply to every URL of that shop, including the visit link.
    Empty or non-http(s) URLs are returned unchanged.
    """
    raw = (url or '').strip()
    if not raw:
        return url or ''
    if raw.startswith('/') and not raw.startswith('//'):
        return raw  # on-site path, never wrap
    cfg = config if config is not None else load_config()
    if not cfg:
        return raw
    hit = lookup_shop(cfg, shop_id, raw if '://' in raw or raw.startswith('//') else (website or raw), base)
    if not hit:
        # last chance: host of the URL itself (for host-keyed rules)
        hit = lookup(cfg, shop_id, raw)
    if not hit:
        return raw
    _key, entry = hit
    mode = entry['mode']
    if mode == 'shop_only':
        if kind != 'shop':
            return raw
        return entry['url']
    # Need an absolute URL for param/template.
    abs_url = raw
    if not abs_url.startswith('http://') and not abs_url.startswith('https://'):
        if abs_url.startswith('//'):
            abs_url = 'https:' + abs_url
        else:
            root = (base or website or '').rstrip('/')
            if not root:
                return raw
            abs_url = root + (abs_url if abs_url.startswith('/') else '/' + abs_url)
    if mode == 'param':
        return _apply_param(abs_url, entry['param'], entry['value'], entry.get('extra'))
    return _apply_template(abs_url, entry['template'])


def is_affiliated(url: str = '', shop_id: str = '', kind: str = 'product', config: Optional[dict] = None, website: str = '', base: str = '') -> bool:
    cfg = config if config is not None else load_config()
    if not cfg:
        return False
    hit = lookup_shop(cfg, shop_id, url or website, base) or lookup(cfg, shop_id, url or website)
    if not hit:
        return False
    _key, entry = hit
    if entry['mode'] == 'shop_only' and kind != 'shop':
        return False
    return True


def expand_product_url(path: str, base: str, prefixes: list[str]) -> str:
    """Same expansion as app/lib/listings.ts productUrl() before affiliate wrap."""
    if not path:
        return ''
    p = path
    if len(path) >= 2 and path[0].isdigit() and prefixes:
        try:
            i = int(path[0])
            if 0 <= i < len(prefixes):
                p = prefixes[i] + path[1:]
        except ValueError:
            p = path
    if p.startswith('http://') or p.startswith('https://'):
        return p
    if not base:
        return ''
    return base.rstrip('/') + (p if p.startswith('/') else '/' + p)


def sync_app_copy() -> Path:
    """Copy the canonical config into app/data/ so the Next.js bundle can import it."""
    APP_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    if CONFIG.is_file():
        if CONFIG.resolve() != APP_CONFIG.resolve():
            shutil.copyfile(CONFIG, APP_CONFIG)
    else:
        APP_CONFIG.write_text('{}\n')
    return APP_CONFIG


__all__ = [
    'CONFIG', 'APP_CONFIG', 'apply_affiliate', 'expand_product_url',
    'host_of', 'is_affiliated', 'load_config', 'lookup', 'lookup_shop',
    'sync_app_copy',
]
