#!/usr/bin/env python3
"""Zero-token dead product-link checker for crawl catalogs.

A link is dead on HTTP 404/410, a redirect to the shop home or a category
page, or a 'product not found' page. 403, 429, 5xx, timeouts and
Cloudflare challenges are never treated as dead.

Removes dead product rows only (never shop listings). If more than 30% of
a shop's rows look dead, nothing is removed and the shop is flagged.

When a product URL redirects to another product page on the same shop, the
row is updated to the new path instead of being removed.

Usage:
  dead_link_check.py --shop x259de1f59a1b67702e61c4ac [--apply]
  dead_link_check.py --rotate --budget 180 --apply    # light-pass subset
  dead_link_check.py --all --budget 7200 --apply      # long background scan
  dead_link_check.py --dry-run ...                    # default: no writes
"""
from __future__ import annotations

import _paths  # noqa: E402
import argparse, json, os, random, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from urllib.parse import urljoin, urlparse, urlunparse

from catalog import collection_index_path, nonproduct_path, tight_product_url

# rel() lives in refresh_products; keep a local copy to avoid the import cycle.
def rel(u, base):
    pu, pb = urlparse(u), urlparse(base)
    if pu.netloc.replace('www.', '').lower() == pb.netloc.replace('www.', '').lower():
        return pu.path + (('?' + pu.query) if pu.query else '')
    return u

# catalog.rel_if_needed may not exist — fall back below after import attempt.

B = Path(_paths.ROOT_S)
CATALOG = B / 'crawl' / 'products'
LOGS = B / 'logs'
STATE = LOGS / 'dead_link_state.json'
REPORT = B / 'results' if (B / 'results').is_dir() else Path(_paths.RESULTS_S)
REPORT_FILE = REPORT / 'dead-link-report.json'
FLAG_SHARE = 0.30
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
MAX_BODY = 220_000
DEFAULT_DELAY = 0.4
SHOP_TTL_S = 14 * 24 * 3600  # skip a fully checked shop for 14 days
ALIVE, DEAD, MOVED, BLOCKED, UNKNOWN = 'ok', 'dead', 'moved', 'blocked', 'unknown'

# Primary-page "this product is gone" titles and headings. Do not use a bare
# "nothing found" substring — many live Woo pages put that in a related-products
# widget (Ettaboho /product/product-34/ is a live example).
MISSING_PAGE = re.compile(
    r'^\s*(?:'
    r'404|404 not found|'
    r'page not found|product not found|'
    r'this (?:product|page) (?:is )?(?:not found|no longer (?:available|exists)|doesn.?t exist|could not be found)|'
    r'(?:the )?(?:product|page) you (?:were|are) looking for (?:is )?(?:not found|doesn.?t exist|no longer exists)|'
    r'we couldn.?t find (?:this )?(?:product|page)|'
    r'sorry,?\s+(?:this )?(?:product|page) (?:could not be found|is (?:unavailable|gone)|no longer exists)|'
    r'oops!?\s+(?:this )?(?:page|product) (?:can.?t be found|doesn.?t exist)|'
    r'product (?:does not exist|is no longer available)|'
    r'nichts gefunden|seite (?:wurde )?nicht gefunden|produkt nicht gefunden|'
    r'pagina non (?:trovata|esistente)|producto no encontrado|'
    r'page introuvable|produit introuvable|'
    r'strona nie została odnaleziona|produkt nie znaleziony'
    r')\s*(?:[\-–—|:].*)?$',
    re.I,
)
HOME_PATHS = frozenset({'', '/', '/index.html', '/index.php', '/index.htm',
                        '/home', '/home/', '/homepage', '/homepage/'})
# Shop index pages a missing product is often redirected to (not a product URL).
SHOP_INDEX = re.compile(
    r'^/(?:shop|store|webshop|tienda|winkel|boutique|magazin)?/?$',
    re.I,
)
CF_BODY = re.compile(
    r'just a moment|cf-browser-verification|challenge-platform|'
    r'cdn-cgi/challenge|attention required|enable javascript and cookies',
    re.I,
)
HAS_PRODUCT_SIGNAL = re.compile(
    r'id=["\']product(?:form|-|_)|name=["\']add-to-cart|single_add_to_cart|'
    r'woocommerce-product-gallery|product_title|ProductJson|product-single|'
    r'"@type"\s*:\s*"Product"|og:type"\s+content="product"',
    re.I,
)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec='seconds')


def origin(url: str) -> str:
    p = urlparse(url)
    return f'{p.scheme}://{p.netloc}' if p.scheme and p.netloc else ''


def bare_host(host: str) -> str:
    h = (host or '').lower()
    return h[4:] if h.startswith('www.') else h


def same_shop(a: str, b: str) -> bool:
    return bare_host(urlparse(a).hostname or '') == bare_host(urlparse(b).hostname or '') and bool(bare_host(urlparse(a).hostname or ''))


def norm_path(path: str) -> str:
    p = urlparse(path if '://' not in (path or '') else path).path or path
    if not p:
        return '/'
    if not p.startswith('/'):
        p = '/' + p
    if len(p) > 1:
        p = p.rstrip('/') or '/'
    return p


def is_home_path(path: str) -> bool:
    return norm_path(path) in HOME_PATHS or bool(SHOP_INDEX.match(norm_path(path) + ('/' if not path.endswith('/') else '')))


def is_category_path(path: str) -> bool:
    """True for a collection/category index, not a product URL."""
    if tight_product_url(path):
        return False
    return bool(collection_index_path(path) or nonproduct_path(path) or is_home_path(path))


def page_identity(html: str) -> tuple[str, list[str], str]:
    """Return (title, h1 texts, body class) without requiring BeautifulSoup."""
    title = ''
    m = re.search(r'<title[^>]*>(.*?)</title>', html or '', re.I | re.S)
    if m:
        title = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', m.group(1))).strip()
    h1s = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', h)).strip()
           for h in re.findall(r'<h1[^>]*>(.*?)</h1>', html or '', re.I | re.S)]
    body_cls = ''
    bm = re.search(r'<body\b[^>]*class=["\']([^"\']+)["\']', html or '', re.I)
    if bm:
        body_cls = bm.group(1)
    return title, h1s, body_cls


def primary_heading(title: str, h1s: list[str]) -> str:
    # Prefer the first real h1; fall back to the document title without the shop suffix.
    if h1s:
        return h1s[0]
    if not title:
        return ''
    return re.split(r'\s+[\-–—|•]\s+', title, maxsplit=1)[0].strip()


def looks_missing(text: str) -> bool:
    t = re.sub(r'\s+', ' ', text or '').strip()
    if not t:
        return False
    if MISSING_PAGE.match(t):
        return True
    # Title like "Page not found – Shop Name"
    head = re.split(r'\s+[\-–—|•]\s+', t, maxsplit=1)[0].strip()
    return bool(head and MISSING_PAGE.match(head))


def is_challenge(status: int, headers: dict, html: str) -> bool:
    h = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    cf = ('cf-ray' in h or 'cf-mitigated' in h or h.get('server', '').lower() == 'cloudflare')
    body = html or ''
    if status in (403, 429, 503, 520, 521, 522, 523, 524, 525, 526, 530) and cf:
        return True
    if status == 429:
        return True
    if CF_BODY.search(body) and (cf or status in (403, 429, 503) or 'cloudflare' in body.lower()):
        return True
    return False


def has_live_product_signals(html: str, body_cls: str) -> bool:
    if re.search(r'\bsingle-product\b|\bproduct-template\b|\btemplate-product\b', body_cls or '', re.I):
        if re.search(r'add.to.cart|single_add_to_cart|product_title|woocommerce-product-gallery', html or '', re.I):
            return True
    return bool(HAS_PRODUCT_SIGNAL.search(html or ''))


def classify_redirect(original: str, final: str, base: str) -> str | None:
    """Return DEAD, MOVED, or None (same resource / not a classified redirect)."""
    if not final:
        return None
    if not same_shop(base or original, final):
        # Off-site redirect (tracking, login, CDN hop that ended elsewhere): not proof it's gone.
        return None
    op, fp = urlparse(original), urlparse(final)
    if norm_path(op.path) == norm_path(fp.path) and (op.query == fp.query or not fp.query):
        return None  # https/www/slash only
    if tight_product_url(final) and norm_path(op.path) != norm_path(fp.path):
        return MOVED
    if is_home_path(fp.path) or is_category_path(final):
        return DEAD
    return None


def classify_body(original: str, final: str, status: int, html: str, headers: dict, base: str) -> tuple[str, str]:
    """Return (status_tag, detail)."""
    if is_challenge(status, headers, html):
        return BLOCKED, f'challenge/{status}'
    if status in (403, 401):
        return BLOCKED, f'http-{status}'
    if status == 429:
        return BLOCKED, 'http-429'
    if status in (404, 410):
        return DEAD, f'http-{status}'
    if status >= 500:
        return UNKNOWN, f'http-{status}'
    if status and status != 200 and status not in range(200, 400):
        # Other 4xx (405 etc. after GET) are inconclusive.
        return UNKNOWN, f'http-{status}'

    redir = classify_redirect(original, final, base)
    if redir == DEAD:
        return DEAD, 'redirect-home-or-category'
    if redir == MOVED:
        return MOVED, rel(final, base)

    # Soft 404 on a 200 (or 200 after a same-page redirect).
    title, h1s, body_cls = page_identity(html or '')
    if re.search(r'\berror404\b|\bpage-not-found\b|\btemplate-404\b|\bhttp-status-404\b', body_cls or '', re.I):
        if not has_live_product_signals(html or '', body_cls):
            return DEAD, 'body-class-404'
    primary = primary_heading(title, h1s)
    if looks_missing(primary) or looks_missing(title):
        # A related-products "Nothing Found" is not the primary heading of a
        # live product page. Only flag when the page identity itself is missing
        # and there is no add-to-cart / Product schema.
        if not has_live_product_signals(html or '', body_cls):
            return DEAD, 'product-not-found-page'
    return ALIVE, f'http-{status or 200}'


def _headers(resp) -> dict:
    try:
        return dict(resp.headers or {})
    except Exception:
        return {}


def _read_body(resp, limit=MAX_BODY) -> str:
    try:
        raw = getattr(resp, 'content', b'') or b''
        if isinstance(raw, str):
            return raw[:limit]
        return raw[:limit].decode('utf-8', errors='replace')
    except Exception:
        return ''


def probe(session, url: str, base: str) -> dict:
    """HEAD first; GET to confirm a failure, to follow a bad HEAD, or to inspect a 200 body."""
    out = {'url': url, 'status': 0, 'final': url, 'verdict': UNKNOWN, 'detail': '', 'method': ''}
    try:
        from curl_cffi import requests as cr
    except Exception as e:
        out['detail'] = f'import:{type(e).__name__}'
        return out

    def send(method: str, stream_get: bool = False):
        kw = dict(timeout=20, allow_redirects=True, impersonate='chrome', max_redirects=8,
                  headers={'User-Agent': UA, 'Accept-Language': 'en-US,en;q=0.9',
                           'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'})
        if method == 'GET' and stream_get:
            kw['stream'] = True
        return session.request(method, url, **kw)

    head = None
    try:
        head = send('HEAD')
    except Exception as e:
        head = e

    def from_resp(resp, method: str, body: str = '') -> dict:
        status = int(getattr(resp, 'status_code', 0) or 0)
        final = str(getattr(resp, 'url', url) or url)
        headers = _headers(resp)
        verdict, detail = classify_body(url, final, status, body, headers, base)
        return {'url': url, 'status': status, 'final': final, 'verdict': verdict,
                'detail': detail, 'method': method}

    # HEAD failed or is inconclusive → GET.
    need_get = True
    if head is not None and not isinstance(head, Exception):
        hs = int(getattr(head, 'status_code', 0) or 0)
        hf = str(getattr(head, 'url', url) or url)
        if is_challenge(hs, _headers(head), ''):
            return from_resp(head, 'HEAD')
        if hs in (403, 401, 429):
            return from_resp(head, 'HEAD')
        if hs >= 500:
            return from_resp(head, 'HEAD')  # 5xx is not dead; no need to GET
        if hs in (404, 410):
            need_get = True  # confirm; some servers lie on HEAD
        elif hs in (405, 501, 400, 0) or hs is None:
            need_get = True
        elif hs and 200 <= hs < 400:
            # Inspect the body for soft 404 / confirm a home redirect.
            need_get = True
        else:
            need_get = True

    try:
        resp = send('GET')
    except Exception as e:
        # If HEAD already gave a clear 404, do not treat a later GET timeout as dead.
        if head is not None and not isinstance(head, Exception):
            hs = int(getattr(head, 'status_code', 0) or 0)
            if hs >= 500 or hs in (403, 401, 429):
                return from_resp(head, 'HEAD')
        out['detail'] = f'timeout:{type(e).__name__}' if 'time' in type(e).__name__.lower() or 'Timeout' in type(e).__name__ else f'error:{type(e).__name__}'
        out['verdict'] = UNKNOWN
        out['method'] = 'GET'
        return out

    body = _read_body(resp)
    return from_resp(resp, 'GET', body)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
    tmp.replace(path)


def shop_names() -> dict[str, str]:
    names = {}
    extra = load_json(B / 'data' / 'extra_confirmed_listings.json', {})
    for b in extra.get('businesses') or []:
        if isinstance(b, dict) and b.get('id'):
            names[b['id']] = b.get('name') or ''
    slugs = load_json(B / 'data' / 'shop_slugs.json', {})
    # shop_slugs may be {id: slug} or a richer object
    if isinstance(slugs, dict):
        meta = slugs.get('shops') if 'shops' in slugs else slugs
        if isinstance(meta, dict):
            for k, v in meta.items():
                if k in names:
                    continue
                if isinstance(v, str):
                    names.setdefault(k, v)
                elif isinstance(v, dict):
                    names.setdefault(k, v.get('name') or v.get('slug') or '')
    return names


def catalog_ids() -> list[str]:
    ids = []
    for p in sorted(CATALOG.glob('*.json')):
        try:
            d = json.loads(p.read_text())
        except Exception:
            continue
        if d.get('base') and d.get('items'):
            ids.append(p.stem)
    return ids


def item_path(it) -> str:
    if isinstance(it, list) and len(it) > 1 and it[1]:
        return it[1]
    return ''


def check_shop(session, lid: str, delay: float, max_urls: int = 0, offset: int = 0, deadline: float = 0) -> dict:
    path = CATALOG / f'{lid}.json'
    data = load_json(path, {})
    base = data.get('base') or ''
    items = data.get('items') or []
    rows = []
    seen = set()
    for it in items:
        pth = item_path(it)
        if not pth or pth in seen:
            continue
        seen.add(pth)
        rows.append(pth)
    if not base or not rows:
        return {'id': lid, 'n': len(items), 'checked': 0, 'dead': [], 'moved': [],
                'blocked': 0, 'unknown': 0, 'ok': 0, 'offset': 0, 'done': True, 'base': base}

    start = offset % len(rows) if rows else 0
    window = rows[start:] + rows[:start]
    if max_urls and max_urls > 0:
        window = window[:max_urls]

    dead, moved = [], []
    blocked = unknown = ok = 0
    n_done = 0
    for i, pth in enumerate(window):
        if deadline and time.time() >= deadline:
            break   # stop inside a big shop so the run ends within --budget and saves its offset
        url = pth if pth.startswith('http') else urljoin(base, pth)
        rec = probe(session, url, base)
        n_done += 1
        v = rec['verdict']
        if v == DEAD:
            dead.append({'path': pth, 'url': url, 'detail': rec['detail'], 'status': rec['status'], 'final': rec['final']})
        elif v == MOVED:
            new = rec['detail'] if rec['detail'] and rec['detail'].startswith('/') or rec['detail'].startswith('http') else rel(rec['final'], base)
            moved.append({'path': pth, 'url': url, 'new': new, 'final': rec['final']})
        elif v == BLOCKED:
            blocked += 1
        elif v == UNKNOWN:
            unknown += 1
        else:
            ok += 1
        if delay:
            time.sleep(delay)
    window = window[:n_done]
    next_off = (start + len(window)) % len(rows) if rows else 0
    done = len(window) >= len(rows)
    return {'id': lid, 'n': len(items), 'linked': len(rows), 'checked': len(window),
            'dead': dead, 'moved': moved, 'blocked': blocked, 'unknown': unknown, 'ok': ok,
            'offset': next_off, 'done': done, 'base': base, 'at': now_iso()}


def apply_shop(lid: str, result: dict, _retry: int = 3) -> dict:
    """Re-read the catalog and drop/move rows. Never deletes the shop file.

    If more than 30% of *current* rows look dead, flag and write nothing.
    """
    path = CATALOG / f'{lid}.json'
    data = load_json(path, {})
    items = data.get('items') or []
    if not items:
        return {'applied': 0, 'moved': 0, 'flagged': False, 'remaining': 0}

    dead_paths = {}
    for d in result.get('dead') or []:
        dead_paths[d['path']] = d
        dead_paths[norm_path(d['path'])] = d
    moves = {}
    for m in result.get('moved') or []:
        if m.get('new') and m['new'] != m['path']:
            moves[m['path']] = m['new']
            moves[norm_path(m['path'])] = m['new']

    # Only count dead among rows that still exist.
    present = [it for it in items if item_path(it)]
    dead_now = [it for it in present if item_path(it) in dead_paths or norm_path(item_path(it)) in dead_paths]
    n = len(present) or len(items)
    flagged = bool(n and (len(dead_now) / n) > FLAG_SHARE)
    if flagged:
        return {'applied': 0, 'moved': 0, 'flagged': True, 'remaining': len(items),
                'deadShare': round(len(dead_now) / n, 4), 'dead': len(dead_now), 'n': n}

    new_items = []
    n_drop = n_move = 0
    for it in items:
        if not isinstance(it, list) or len(it) < 2:
            new_items.append(it)
            continue
        pth = it[1] or ''
        key = pth if pth in dead_paths or pth in moves else norm_path(pth)
        if pth in dead_paths or key in dead_paths:
            n_drop += 1
            continue
        if pth in moves or key in moves:
            it = list(it)
            it[1] = moves.get(pth) or moves[key]
            n_move += 1
            new_items.append(it)
        else:
            new_items.append(it)

    # Re-read once more just before the replace, in case another worker wrote.
    latest = load_json(path, {})
    if json.dumps(latest.get('items') or [], sort_keys=True) != json.dumps(items, sort_keys=True):
        if _retry > 0:
            return apply_shop(lid, result, _retry=_retry - 1)
        return {'applied': 0, 'moved': 0, 'flagged': False, 'remaining': len(latest.get('items') or items),
                'error': 'catalog-changed'}

    data['items'] = new_items
    tmp = path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
    tmp.replace(path)
    return {'applied': n_drop, 'moved': n_move, 'flagged': False, 'remaining': len(new_items),
            'deadShare': round(len(dead_now) / n, 4) if n else 0, 'dead': len(dead_now), 'n': n}


def load_state() -> dict:
    st = load_json(STATE, {})
    if not isinstance(st, dict):
        st = {}
    st.setdefault('cursor', 0)
    st.setdefault('shops', {})
    st.setdefault('flagged', [])
    st.setdefault('totals', {'deadRemoved': 0, 'urlsMoved': 0, 'shopsFlagged': 0, 'shopsChecked': 0})
    return st


def shop_is_fresh(st: dict, lid: str, force: bool) -> bool:
    if force:
        return False
    rec = (st.get('shops') or {}).get(lid) or {}
    if not rec.get('done'):
        return False
    at = rec.get('at') or ''
    try:
        ts = datetime.fromisoformat(at).timestamp()
    except Exception:
        return False
    return (time.time() - ts) < SHOP_TTL_S


def _handle_one(lid, args, st, names, ids, apply, delay, budget, t0, report, state_lock):
    """Check one shop and update report/state. Returns True if the shop was checked."""
    if budget and (time.time() - t0) >= budget:
        return False
    if shop_is_fresh(st, lid, args.force):
        return 'skip'
    leftover = (budget - (time.time() - t0)) if budget else 0
    max_urls = args.max_urls
    if budget and leftover > 0 and delay:
        cap = max(1, int(leftover / max(delay, 0.2)) - 1)
        max_urls = cap if not max_urls else min(max_urls, cap)
    prev_off = int(((st.get('shops') or {}).get(lid) or {}).get('offset') or 0)
    from curl_cffi import requests as cr
    session = cr.Session()
    rec = check_shop(session, lid, delay, max_urls=max_urls or 0, offset=prev_off,
                     deadline=(t0 + budget) if budget else 0)
    action = {'applied': 0, 'moved': 0, 'flagged': False}
    if apply and (rec['dead'] or rec['moved']):
        action = apply_shop(lid, rec)
    elif rec['dead'] and rec['n'] and (len(rec['dead']) / max(rec['n'], 1)) > FLAG_SHARE:
        action = {'applied': 0, 'moved': 0, 'flagged': True,
                  'deadShare': round(len(rec['dead']) / rec['n'], 4),
                  'dead': len(rec['dead']), 'n': rec['n']}
    name = names.get(lid) or lid
    entry = {
        'id': lid, 'name': name, 'checked': rec['checked'], 'n': rec['n'],
        'ok': rec['ok'], 'dead': len(rec['dead']), 'moved': len(rec['moved']),
        'blocked': rec['blocked'], 'unknown': rec['unknown'],
        'applied': action.get('applied', 0), 'urlsUpdated': action.get('moved', 0),
        'flagged': bool(action.get('flagged')), 'done': rec['done'],
    }
    if rec['dead']:
        entry['deadRows'] = rec['dead'][:20]
    if rec['moved']:
        entry['movedRows'] = rec['moved'][:20]
    with state_lock:
        report['shops'].append(entry)
        report['shopsChecked'] += 1
        report['urlsChecked'] += rec['checked']
        report['urlsDead'] += len(rec['dead'])
        report['deadRemoved'] += int(action.get('applied') or 0)
        report['urlsMoved'] += int(action.get('moved') or 0)
        if action.get('flagged'):
            report['shopsFlagged'] += 1
            report['flagged'].append({
                'id': lid, 'name': name, 'dead': len(rec['dead']), 'n': rec['n'],
                'share': action.get('deadShare'),
                'samples': [d['url'] for d in rec['dead'][:8]],
            })
        st['shops'][lid] = {
            'at': rec['at'], 'checked': rec['checked'], 'dead': len(rec['dead']),
            'moved': len(rec['moved']), 'applied': action.get('applied', 0),
            'flagged': bool(action.get('flagged')), 'done': bool(rec['done']),
            'offset': rec['offset'], 'ok': rec['ok'], 'blocked': rec['blocked'],
            'unknown': rec['unknown'],
        }
        st['lastFlushAt'] = now_iso()
        # Incremental persist so a long --all run can be resumed if it is killed.
        try:
            save_json(STATE, st)
        except Exception:
            pass
    print(
        f"{lid} {name}: checked {rec['checked']}/{rec['n']} ok {rec['ok']} "
        f"dead {len(rec['dead'])} moved {len(rec['moved'])} blocked {rec['blocked']} "
        f"unknown {rec['unknown']}"
        + (f" removed {action.get('applied')}" if apply else '')
        + (' FLAGGED' if action.get('flagged') else ''),
        flush=True,
    )
    return True



def run(args) -> dict:
    st = load_state()
    names = shop_names()
    ids = catalog_ids()
    if args.shop:
        want = [s.strip() for s in args.shop.split(',') if s.strip()]
        ids = [i for i in ids if i in want]
        missing = [w for w in want if w not in ids]
        if missing:
            print(f'warning: no catalog for {missing}', flush=True)
    if not ids:
        print('no catalogs to check', flush=True)
        return {'checked': 0}

    apply = bool(args.apply) and not args.dry_run
    delay = args.delay if args.delay is not None else DEFAULT_DELAY
    budget = args.budget  # seconds; 0 = no limit
    t0 = time.time()

    # Rotation order.
    if args.rotate and not args.shop:
        cur = int(st.get('cursor') or 0) % len(ids)
        order = ids[cur:] + ids[:cur]
    else:
        order = list(ids)

    report = {'startedAt': now_iso(), 'apply': apply, 'shops': [], 'flagged': [],
              'deadRemoved': 0, 'urlsMoved': 0, 'urlsDead': 0, 'urlsChecked': 0,
              'shopsChecked': 0, 'shopsFlagged': 0}
    next_cursor = int(st.get('cursor') or 0)
    state_lock = Lock()
    workers = max(1, int(getattr(args, 'workers', 1) or 1))

    def _should_stop():
        return bool(budget and (time.time() - t0) >= budget)

    last_checked = None
    if workers <= 1:
        for lid in order:
            if _should_stop():
                print(f'budget {budget}s reached after {report["shopsChecked"]} shops', flush=True)
                break
            if shop_is_fresh(st, lid, args.force):
                if args.rotate:
                    next_cursor = (ids.index(lid) + 1) % len(ids)
                continue
            _handle_one(lid, args, st, names, ids, apply, delay, budget, t0, report, state_lock)
            last_checked = lid
            if args.rotate:
                next_cursor = (ids.index(lid) + 1) % len(ids)
    else:
        # Submit in order; stop queueing once the budget is gone. Per-shop
        # checking stays serial inside _handle_one (own session + delay).
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = []
            for lid in order:
                if _should_stop():
                    break
                if shop_is_fresh(st, lid, args.force):
                    if args.rotate:
                        next_cursor = (ids.index(lid) + 1) % len(ids)
                    continue
                futs.append(ex.submit(_handle_one, lid, args, st, names, ids, apply, delay, budget, t0, report, state_lock))
                last_checked = lid
                if args.rotate:
                    next_cursor = (ids.index(lid) + 1) % len(ids)
            for f in as_completed(futs):
                try:
                    f.result()
                except Exception as e:
                    print(f'worker error: {type(e).__name__}: {e}', flush=True)
        if budget and (time.time() - t0) >= budget:
            print(f'budget {budget}s reached after {report["shopsChecked"]} shops', flush=True)

        st['cursor'] = next_cursor
    st['totals']['deadRemoved'] = int(st['totals'].get('deadRemoved') or 0) + report['deadRemoved']
    st['totals']['urlsMoved'] = int(st['totals'].get('urlsMoved') or 0) + report['urlsMoved']
    st['totals']['shopsChecked'] = int(st['totals'].get('shopsChecked') or 0) + report['shopsChecked']
    # Keep a unique flagged list.
    flagged_map = {f['id']: f for f in (st.get('flagged') or []) if isinstance(f, dict) and f.get('id')}
    for f in report['flagged']:
        flagged_map[f['id']] = f
    # Drop shops no longer flagged this time if they were fully rechecked and cleared.
    for entry in report['shops']:
        if not entry['flagged'] and entry['id'] in flagged_map and entry.get('done'):
            flagged_map.pop(entry['id'], None)
    st['flagged'] = list(flagged_map.values())
    st['totals']['shopsFlagged'] = len(st['flagged'])
    st['lastRunAt'] = now_iso()
    st['lastRun'] = {k: report[k] for k in ('shopsChecked', 'urlsChecked', 'urlsDead', 'deadRemoved', 'urlsMoved', 'shopsFlagged', 'startedAt')}
    save_json(STATE, st)
    report['finishedAt'] = now_iso()
    report['seconds'] = round(time.time() - t0, 1)
    save_json(REPORT_FILE, report)
    print(
        f"DONE shops {report['shopsChecked']} urls {report['urlsChecked']} "
        f"dead {report['urlsDead']} removed {report['deadRemoved']} "
        f"moved {report['urlsMoved']} flagged {report['shopsFlagged']} "
        f"in {report['seconds']}s",
        flush=True,
    )
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--shop', help='Shop id (or comma-separated ids) to check')
    ap.add_argument('--rotate', action='store_true', help='Continue from the saved cursor across catalogs')
    ap.add_argument('--all', action='store_true', help='Walk every catalog (still stops at --budget)')
    ap.add_argument('--apply', action='store_true', help='Remove dead rows and rewrite moved URLs')
    ap.add_argument('--dry-run', action='store_true', help='Never write catalogs (overrides --apply)')
    ap.add_argument('--budget', type=int, default=0, help='Stop after this many seconds (0 = no limit)')
    ap.add_argument('--delay', type=float, default=None, help=f'Per-shop delay between URLs (default {DEFAULT_DELAY}s)')
    ap.add_argument('--max-urls', type=int, default=0, help='Max URLs to check per shop in this run')
    ap.add_argument('--force', action='store_true', help='Recheck shops already completed in the last 14 days')
    ap.add_argument('--workers', type=int, default=1, help='Check this many shops in parallel (each shop stays serial)')
    args = ap.parse_args()
    if not (args.shop or args.rotate or args.all):
        ap.error('pass --shop, --rotate or --all')
    # Make "from catalog import ..." work when invoked as python3 tools/dead_link_check.py
    sys.path.insert(0, str(B / 'tools'))
    run(args)
    return 0


# Fix the premature catalog import: we imported rel_if_needed which may not exist.
# The import is rewritten below in a try/except at module top if needed.

if __name__ == '__main__':
    # Ensure tools/ is on the path before catalog import... it's already imported
    # at top-level. If that failed the process would already have exited.
    raise SystemExit(main())
