#!/usr/bin/env python3
"""Fetch each shop's own site icon and store a local 128px copy.

For every shop on the test site (snapshot + extra, minus exclusions), politely
fetch an icon in this order:
  1. homepage <link rel=icon / apple-touch-icon / mask-icon> and manifest icons,
     preferring the largest square PNG/SVG of at least 64px
  2. /favicon.ico, /apple-touch-icon.png, /android-chrome-*.png
  3. header/nav logo images, and og:image only when the URL looks like a logo
Each candidate is verified as a real image (Content-Type plus Pillow decode;
HTML and 1x1 images are rejected). A valid icon is converted to a 128px webp
at app/public/shop-icons/<shop-id>.webp (SVG is rasterized; if that fails the
SVG is kept as <shop-id>.svg).

If the shop's own icon cannot be fetched, a build-time fallback to Google's
s2 favicon service is tried and rejected when it is the generic globe. No
third-party favicon API is used at runtime.

Usage:
  tools/fetch_shop_icons.py            # skip icons newer than 30 days
  tools/fetch_shop_icons.py --refresh  # refetch every shop
  tools/fetch_shop_icons.py [ids...]   # only these shop ids (still skips fresh
                                       # unless --refresh is also passed)

Polite: 6 shops at a time, short timeouts, crawl.get + curl_cffi impersonation.
"""
from __future__ import annotations
import _paths  # noqa: E402
import hashlib, io, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
from curl_cffi import requests as cr
from bs4 import BeautifulSoup
from PIL import Image, ImageFile, IcoImagePlugin

ImageFile.LOAD_TRUNCATED_IMAGES = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crawl import get

B = _paths.ROOT_S
OUT_DIR = f'{B}/app/public/shop-icons'
MAP_PATH = f'{B}/data/shop-icons.json'
MAX_AGE_S = 30 * 24 * 3600
MAX_BYTES = 2_500_000
WORKERS = 6
ICON_TIMEOUT = 12
HOME_TIMEOUT = 15

try:
    import cairosvg
except Exception:  # pragma: no cover
    cairosvg = None


def iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')


def parse_ts(s: str | None) -> float | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()
    except Exception:
        return None


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        return json.load(open(path))
    except Exception:
        return default


def shop_list() -> list[dict]:
    snap = json.load(open(f'{B}/data/listings_snapshot.json'))
    shops = list(snap['businesses'])
    have = {s['id'] for s in shops}
    extra_path = f'{B}/data/extra_confirmed_listings.json'
    if os.path.exists(extra_path):
        extra = json.load(open(extra_path))
        for b in extra.get('businesses') or []:
            if b.get('id') and b['id'] not in have:
                shops.append(b)
                have.add(b['id'])
    excl: set[str] = set()
    for path in (f'{B}/data/excluded_ids.json', f'{B}/data/excluded_unconfirmed_ids.json'):
        if not os.path.exists(path):
            continue
        raw = json.load(open(path))
        if isinstance(raw, dict) and 'ids' in raw:
            excl |= set(raw['ids'])
        elif isinstance(raw, list):
            excl |= set(raw)
    return [s for s in shops if s.get('id') not in excl]


def origin(url: str) -> str:
    p = urlparse(url)
    if not p.scheme or not p.netloc:
        return ''
    return f'{p.scheme}://{p.netloc}'


# Multi-part public suffixes we care about when comparing shop hosts.
_MULTI = {('co', 'uk'), ('com', 'au'), ('co', 'za'), ('com', 'br'), ('co', 'jp'),
          ('co', 'nz'), ('com', 'mx'), ('co', 'in'), ('com', 'tw'), ('co', 'kr')}


def root_host(url_or_host: str) -> str:
    host = url_or_host
    if '://' in host:
        host = urlparse(host).netloc
    host = host.lower().split(':')[0]
    if host.startswith('www.'):
        host = host[4:]
    parts = [x for x in host.split('.') if x]
    if len(parts) >= 3 and tuple(parts[-2:]) in _MULTI:
        return '.'.join(parts[-3:])
    if len(parts) >= 2:
        return '.'.join(parts[-2:])
    return host


def same_site(shop_url: str, other_url: str) -> bool:
    """True if other_url is the shop's own host or a generic CDN, not another shop."""
    a, b = root_host(shop_url), root_host(other_url)
    if not a or not b:
        return False
    if a == b or b.endswith('.' + a) or a.endswith('.' + b):
        return True
    # Shared CDNs and image hosts, not another merchant's domain
    cdn = ('shopify.com', 'shopifycdn.net', 'shopifysvc.com', 'cloudfront.net',
           'googleusercontent.com', 'wp.com', 'assetcdn.net', 'ecommercedns.uk',
           'cloudinary.com', 'imgix.net', 'akamaihd.net', 'b-cdn.net',
           'googleapis.com', 'gstatic.com', 'wixstatic.com', 'squarespace.com',
           'squarespace-cdn.com', 'bigcommerce.com', 'shopifycdn.com')
    return any(b == d or b.endswith('.' + d) for d in cdn)


def is_blank_image(im: Image.Image) -> bool:
    """Reject a solid or nearly empty tile (no visible mark)."""
    try:
        small = im.convert('RGBA').resize((32, 32), Image.Resampling.LANCZOS)
    except Exception:
        return False
    pix = list(small.getdata())
    if not pix:
        return True
    if sum(p[3] < 8 for p in pix) >= 0.95 * len(pix):
        return True
    opaque = [p for p in pix if p[3] >= 16]
    if not opaque:
        return True
    # A full-canvas solid color (no mark) is not a logo. A monochrome
    # glyph on transparency has many transparent pixels and is kept.
    if len(opaque) >= 0.95 * len(pix):
        bins = {(p[0] // 16, p[1] // 16, p[2] // 16) for p in opaque}
        if len(bins) <= 1:
            return True
    return False


def abs_url(base: str, href: str) -> str | None:
    href = (href or '').strip()
    if not href or href.startswith('javascript:'):
        return None
    if href.startswith('data:'):
        return href
    return urljoin(base, href)


def parse_sizes(sizes: str | None) -> int:
    """Return the largest declared width, or 0 if unknown / any."""
    if not sizes or sizes.strip().lower() == 'any':
        return 0
    best = 0
    for part in re.findall(r'(\d+)\s*[x×]\s*(\d+)', sizes, re.I):
        best = max(best, int(part[0]), int(part[1]))
    if not best:
        m = re.search(r'(\d+)', sizes)
        if m:
            best = int(m.group(1))
    return best


def looks_like_html(body: bytes, ct: str) -> bool:
    if 'html' in ct and 'svg' not in ct:
        return True
    head = body[:400].lstrip().lower()
    if head.startswith(b'<!doctype html') or head.startswith(b'<html'):
        return True
    if b'<svg' in body[:800]:
        return False
    if b'<html' in head or b'<head' in head or b'<body' in head:
        return True
    return False


def is_svg(body: bytes, ct: str, url: str) -> bool:
    if (url or '').split('?', 1)[0].lower().endswith('.svg') or 'svg' in ct:
        if b'<svg' in body[:2000] or b'<?xml' in body[:200]:
            return True
    if b'<svg' in body[:800] or (b'<svg' in body[:4000] and b'<?xml' in body[:200]):
        return True
    return False


def open_raster(body: bytes) -> Image.Image | None:
    try:
        im = Image.open(io.BytesIO(body))
    except Exception:
        return None
    try:
        if isinstance(im, IcoImagePlugin.IcoImageFile) and getattr(im, 'ico', None):
            sizes = list(im.ico.sizes())
            if sizes:
                best = max(sizes, key=lambda s: s[0] * s[1])
                try:
                    im.size = best
                except Exception:
                    pass
        im.load()
    except Exception:
        return None
    w, h = im.size
    if w <= 1 or h <= 1:
        return None
    return im


def rasterize_svg(body: bytes) -> Image.Image | None:
    if not cairosvg:
        return None
    try:
        png = cairosvg.svg2png(bytestring=body, output_width=128, output_height=128)
        im = Image.open(io.BytesIO(png))
        im.load()
        if im.size[0] <= 1 or im.size[1] <= 1:
            return None
        return im
    except Exception:
        return None


def fetch_bytes(session, url: str, timeout: int = ICON_TIMEOUT, accept_error_image: bool = False):
    """Return (content, content_type, final_url) or None. Supports data: URLs.

    Google's s2 favicon service returns HTTP 404 with a generic globe PNG when
    it has no icon; pass accept_error_image=True so that body can be inspected
    and rejected as a globe rather than treated as a network miss.
    """
    if url.startswith('data:'):
        try:
            header, _, data = url.partition(',')
            ct = header[5:].split(';', 1)[0] or ''
            if ';base64' in header.lower():
                import base64
                body = base64.b64decode(data)
            else:
                from urllib.parse import unquote_to_bytes
                body = unquote_to_bytes(data)
            if not body or len(body) < 32 or len(body) > MAX_BYTES:
                return None
            return body, ct, url
        except Exception:
            return None
    r = get(session, url, timeout=timeout)
    if isinstance(r, Exception):
        return None
    code = getattr(r, 'status_code', 0)
    body = r.content or b''
    ct = (r.headers.get('content-type') or '').lower()
    if code != 200:
        if not (accept_error_image and code in (404, 403) and len(body) >= 32 and not looks_like_html(body, ct)):
            return None
    if len(body) < 32 or len(body) > MAX_BYTES:
        return None
    final = str(getattr(r, 'url', url) or url)
    return body, ct, final


def decode_icon(body: bytes, ct: str, url: str):
    """Return dict with kind, image (PIL or None), svg_bytes (or None), w, h — or None."""
    ct = (ct or '').split(';', 1)[0].strip().lower()
    if looks_like_html(body, ct):
        return None
    if is_svg(body, ct, url):
        im = rasterize_svg(body)
        if im is None and not cairosvg:
            # keep SVG even if we cannot measure it; treat as 128 so it ranks well
            return {'kind': 'svg', 'image': None, 'svg': body, 'w': 128, 'h': 128, 'square': True}
        if im is None:
            return None
        w, h = im.size
        return {'kind': 'svg', 'image': im, 'svg': body, 'w': w, 'h': h, 'square': abs(w - h) <= max(2, int(0.1 * max(w, h)))}
    # Content-Type should be image/*, or the magic must decode as an image
    if ct and not (ct.startswith('image/') or ct in ('application/octet-stream', 'binary/octet-stream', '')):
        # still try to decode; some servers send wrong types
        im = open_raster(body)
        if im is None:
            return None
    else:
        im = open_raster(body)
        if im is None:
            return None
    w, h = im.size
    if w <= 1 or h <= 1:
        return None
    return {'kind': 'raster', 'image': im, 'svg': None, 'w': w, 'h': h, 'square': abs(w - h) <= max(2, int(0.1 * max(w, h)))}


def score(decoded: dict, declared: int = 0) -> tuple:
    """Higher is better. Prefer square, >=64, larger, raster/png-quality."""
    w, h = decoded['w'], decoded['h']
    px = max(w, h)
    return (
        1 if decoded['square'] else 0,
        1 if px >= 64 else 0,
        px,
        1 if decoded['kind'] == 'svg' else 0,
        declared,
    )


def to_square_128(im: Image.Image) -> Image.Image:
    im = im.convert('RGBA')
    w, h = im.size
    side = max(w, h)
    canvas = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    canvas.paste(im, ((side - w) // 2, (side - h) // 2), im)
    if side != 128:
        canvas = canvas.resize((128, 128), Image.Resampling.LANCZOS)
    return canvas


def save_icon(shop_id: str, decoded: dict) -> str | None:
    os.makedirs(OUT_DIR, exist_ok=True)
    # clear previous extensions for this id
    for ext in ('.webp', '.svg', '.png'):
        prev = os.path.join(OUT_DIR, shop_id + ext)
        if os.path.exists(prev):
            try:
                os.remove(prev)
            except OSError:
                pass
    if decoded['kind'] == 'svg' and decoded.get('image') is None and decoded.get('svg'):
        path = os.path.join(OUT_DIR, shop_id + '.svg')
        open(path, 'wb').write(decoded['svg'])
        return f'/shop-icons/{shop_id}.svg'
    im = decoded.get('image')
    if im is None and decoded.get('svg'):
        im = rasterize_svg(decoded['svg'])
    if im is None:
        return None
    out = to_square_128(im)
    path = os.path.join(OUT_DIR, shop_id + '.webp')
    out.save(path, 'WEBP', quality=90, method=6)
    return f'/shop-icons/{shop_id}.webp'


def link_candidates(html: str, base: str) -> tuple[list[tuple[int, str, str]], list[str]]:
    """Return (icon candidates as (declared_px, href, src_tag), manifest hrefs)."""
    soup = BeautifulSoup(html, 'html.parser')
    icons: list[tuple[int, str, str]] = []
    manifests: list[str] = []
    seen = set()
    for tag in soup.find_all('link', href=True):
        rel = ' '.join(tag.get('rel') or []).lower()
        href = abs_url(base, tag['href'])
        if not href:
            continue
        if 'manifest' in rel:
            if href not in manifests:
                manifests.append(href)
            continue
        if 'icon' not in rel:
            continue
        if href in seen:
            continue
        seen.add(href)
        px = parse_sizes(tag.get('sizes') or '')
        if 'apple-touch-icon' in rel:
            src = 'apple'
            if not px:
                px = 180
        elif 'mask-icon' in rel:
            src = 'mask'
        else:
            src = 'link'
        icons.append((px, href, src))
    return icons, manifests


LOGO_HINT = re.compile(
    r'logo|wordmark|brandmark|site[-_]?icon|brand[-_]?logo|header[-_]?logo|logo[-_]?header|custom-logo',
    re.I,
)


def plausible_logo(decoded: dict, src: str) -> bool:
    """Reject obvious photos/banners used as header or og images."""
    if src not in ('header', 'og', 'logo'):
        return True
    w, h = decoded['w'], decoded['h']
    if max(w, h) > 2000:
        return False
    aspect = max(w, h) / max(1, min(w, h))
    if aspect > 6:
        return False
    return True


def page_logo_candidates(html: str, base: str) -> list[tuple[int, str, str]]:
    """Header/nav logos and logo-like og:image URLs. Conservative: never take a
    generic social-card or product photo."""
    soup = BeautifulSoup(html, 'html.parser')
    icons: list[tuple[int, str, str]] = []
    seen: set[str] = set()

    def add(href: str, src: str, px: int = 128) -> None:
        u = abs_url(base, href)
        if not u or u in seen:
            return
        seen.add(u)
        icons.append((px, u, src))

    for key, val in (
        ('property', 'og:image'),
        ('property', 'og:image:url'),
        ('name', 'twitter:image'),
        ('name', 'twitter:image:src'),
    ):
        for tag in soup.find_all('meta', attrs={key: val}):
            href = (tag.get('content') or '').strip()
            if href and LOGO_HINT.search(href):
                add(href, 'og', 128)

    roots = list(soup.find_all(['header', 'nav']))
    try:
        roots.extend(soup.select(
            '[class*="logo" i], [id*="logo" i], [class*="brand" i], [id*="brand" i], '
            'a.navbar-brand, .site-title, .custom-logo, .custom-logo-link'
        ))
    except Exception:
        pass
    seen_tags: set[int] = set()
    for root in roots:
        if root is None:
            continue
        for img in root.find_all('img'):
            if id(img) in seen_tags:
                continue
            seen_tags.add(id(img))
            blob = ' '.join([
                img.get('alt') or '',
                img.get('title') or '',
                img.get('id') or '',
                ' '.join(img.get('class') or []),
                img.get('src') or '',
                img.get('data-src') or '',
                img.get('aria-label') or '',
            ])
            parent = img.parent
            pblob = ''
            for _ in range(3):
                if parent is None:
                    break
                pblob += ' ' + (parent.get('id') or '') + ' ' + ' '.join(parent.get('class') or [])
                pblob += ' ' + (parent.get('aria-label') or '')
                parent = parent.parent
            if not (LOGO_HINT.search(blob) or LOGO_HINT.search(pblob)):
                continue
            src = img.get('src') or img.get('data-src') or img.get('data-lazy-src') or ''
            if not src:
                srcset = img.get('srcset') or img.get('data-srcset') or ''
                if srcset:
                    parts = [p.strip().split(' ')[0] for p in srcset.split(',') if p.strip()]
                    if parts:
                        src = parts[-1]
            if not src:
                continue
            px = 0
            try:
                px = int(re.sub(r'\D', '', str(img.get('width') or '')) or 0)
            except Exception:
                px = 0
            add(src, 'header', px or 96)

    return icons


def manifest_icons(session, urls: list[str], page_base: str) -> list[tuple[int, str, str]]:
    out: list[tuple[int, str, str]] = []
    for u in urls[:3]:
        got = fetch_bytes(session, u, timeout=ICON_TIMEOUT)
        if not got:
            continue
        body, ct, final = got
        if looks_like_html(body, ct) or 'json' not in ct and not (final.endswith('.json') or final.endswith('.webmanifest') or body[:1] in (b'{', b'[')):
            # still try json
            pass
        try:
            data = json.loads(body.decode('utf-8', 'replace'))
        except Exception:
            continue
        icons = data.get('icons') if isinstance(data, dict) else None
        if not isinstance(icons, list):
            continue
        man_base = final
        for ic in icons:
            if not isinstance(ic, dict) or not ic.get('src'):
                continue
            href = abs_url(man_base, ic['src'])
            if not href:
                continue
            px = parse_sizes(str(ic.get('sizes') or ''))
            out.append((px, href, 'manifest'))
    return out


def try_candidates(session, cands: list[tuple[int, str, str]]) -> list[tuple[tuple, dict, str, str]]:
    """Fetch and decode candidates. Return list of (score, decoded, url, src)."""
    found = []
    seen = set()
    # Prefer already-large declared sizes first so we can stop early when we have a great one
    ordered = sorted(cands, key=lambda x: (x[0] >= 64, x[0]), reverse=True)
    for declared, href, src in ordered:
        if href in seen:
            continue
        seen.add(href)
        got = fetch_bytes(session, href)
        if not got:
            continue
        body, ct, _final = got
        decoded = decode_icon(body, ct, href)
        if not decoded:
            continue
        if not plausible_logo(decoded, src):
            continue
        if decoded.get('image') is not None and is_blank_image(decoded['image']):
            continue
        found.append((score(decoded, declared), decoded, href, src))
        # a large square icon is enough; no need to download every size
        if decoded['square'] and max(decoded['w'], decoded['h']) >= 64 and len(found) >= 1 and declared >= 64:
            # keep going a little in case a larger one is later, but we already sorted
            break
    return found


_GLOBE_HASHES: set[str] | None = None


def globe_hashes() -> set[str]:
    """Pixel hashes of Google's generic globe at a few sizes, from a fake domain."""
    global _GLOBE_HASHES
    if _GLOBE_HASHES is not None:
        return _GLOBE_HASHES
    hashes: set[str] = set()
    s = cr.Session()
    fake = 'this-domain-does-not-exist-bls-icon-check.invalid'
    for sz in (16, 32, 64, 128, 256):
        url = f'https://www.google.com/s2/favicons?domain={fake}&sz={sz}'
        got = fetch_bytes(s, url, timeout=15, accept_error_image=True)
        if not got:
            continue
        body, ct, _ = got
        decoded = decode_icon(body, ct, url)
        if not decoded:
            hashes.add(hashlib.sha256(body).hexdigest())
            continue
        hashes.add(hashlib.sha256(body).hexdigest())
        im = decoded.get('image')
        if im is not None:
            hashes.add(pixel_hash(im))
            hashes.add(pixel_hash(to_square_128(im)))
    _GLOBE_HASHES = hashes
    return hashes


def pixel_hash(im: Image.Image) -> str:
    small = im.convert('RGBA').resize((16, 16), Image.Resampling.LANCZOS)
    return hashlib.sha256(small.tobytes()).hexdigest()


def is_generic_globe(body: bytes, decoded: dict | None) -> bool:
    known = globe_hashes()
    if hashlib.sha256(body).hexdigest() in known:
        return True
    if decoded and decoded.get('image') is not None:
        im = decoded['image']
        if pixel_hash(im) in known or pixel_hash(to_square_128(im)) in known:
            return True
        # tiny almost-empty images
        if max(decoded['w'], decoded['h']) <= 16 and decoded['w'] * decoded['h'] <= 256:
            # globe at 16px is common; already hashed. don't blanket-reject 16px shop icons here
            pass
    return False


def try_s2(session, website: str) -> tuple[dict, str] | None:
    host = urlparse(website).netloc.replace('www.', '')
    if not host:
        return None
    # prefer a large size; fall back if empty
    for sz in (128, 64):
        url = f'https://www.google.com/s2/favicons?domain={host}&sz={sz}'
        got = fetch_bytes(session, url, timeout=15, accept_error_image=True)
        if not got:
            continue
        body, ct, _ = got
        decoded = decode_icon(body, ct, url)
        if not decoded:
            continue
        if is_generic_globe(body, decoded):
            return None
        if max(decoded['w'], decoded['h']) <= 1:
            continue
        return decoded, url
    return None


def one(shop: dict) -> dict:
    lid = shop['id']
    website = (shop.get('website') or '').strip()
    rec = {'id': lid, 'name': shop.get('name') or '', 'status': 'none', 'src': None,
           'url': None, 'path': None, 'fetchedAt': iso_now()}
    if not website:
        rec['reason'] = 'no-website'
        return rec
    if not urlparse(website).scheme:
        website = 'https://' + website
    session = cr.Session()
    home = get(session, website, timeout=HOME_TIMEOUT)
    base = origin(website) + '/'
    found: list[tuple[tuple, dict, str, str]] = []
    if not isinstance(home, Exception) and getattr(home, 'status_code', 0) == 200 and home.content:
        page_base = str(home.url) if getattr(home, 'url', None) else website
        base = origin(page_base) + '/' or base
        html = home.text[:500000] if hasattr(home, 'text') else home.content[:500000].decode('utf-8', 'replace')
        # If the homepage redirected to a different merchant, do not scrape
        # that other site's header/og images (or its icons) as this shop's logo.
        foreign_home = not same_site(website, page_base)
        if not foreign_home:
            icons, manifests = link_candidates(html, page_base)
            icons.extend(manifest_icons(session, manifests, page_base))
            found.extend(try_candidates(session, icons))

    # If we don't yet have a solid >=64 square icon, try well-known paths
    def have_good():
        return any(sc[1] >= 1 and sc[0] == 1 for sc, *_ in found)  # square and >=64

    if not have_good():
        extra = [
            (32, urljoin(base, '/favicon.ico'), 'ico'),
            (180, urljoin(base, '/apple-touch-icon.png'), 'apple'),
            (180, urljoin(base, '/apple-touch-icon-precomposed.png'), 'apple'),
            (192, urljoin(base, '/android-chrome-192x192.png'), 'chrome'),
            (512, urljoin(base, '/android-chrome-512x512.png'), 'chrome'),
            (32, urljoin(base, '/favicon.png'), 'ico'),
        ]
        found.extend(try_candidates(session, extra))

    if not have_good() and not isinstance(home, Exception) and getattr(home, 'status_code', 0) == 200 and home.content:
        page_base = str(home.url) if getattr(home, 'url', None) else website
        if same_site(website, page_base):
            html = home.text[:500000] if hasattr(home, 'text') else home.content[:500000].decode('utf-8', 'replace')
            found.extend(try_candidates(session, page_logo_candidates(html, page_base)))
        if not have_good():
            found.extend(try_candidates(session, [
                (128, urljoin(base, '/logo.svg'), 'logo'),
                (128, urljoin(base, '/logo.png'), 'logo'),
                (128, urljoin(base, '/logo.webp'), 'logo'),
            ]))

    found = [row for row in found if same_site(website, row[2])]

    best = None
    if found:
        found.sort(key=lambda x: x[0], reverse=True)
        # prefer any shop-owned real icon over nothing; even <64 if that's all they have
        best = found[0]

    if best:
        _sc, decoded, url, src = best
        path = save_icon(lid, decoded)
        if path:
            rec.update(status='ok', src=src, url=url, path=path,
                       width=decoded['w'], height=decoded['h'])
            return rec

    s2 = try_s2(session, website)
    if s2:
        decoded, url = s2
        path = save_icon(lid, decoded)
        if path:
            rec.update(status='ok', src='s2', url=url, path=path,
                       width=decoded['w'], height=decoded['h'])
            return rec

    rec['reason'] = 'no-icon'
    return rec


def is_fresh(rec: dict) -> bool:
    if rec.get('status') != 'ok' or not rec.get('path'):
        return False
    local = f"{B}/app/public{rec['path']}"
    if not os.path.isfile(local):
        return False
    ts = parse_ts(rec.get('fetchedAt'))
    if ts is None:
        return False
    return (time.time() - ts) < MAX_AGE_S


def save_map(cur: dict) -> None:
    os.makedirs(os.path.dirname(MAP_PATH), exist_ok=True)
    tmp = MAP_PATH + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(cur, f, indent=0, ensure_ascii=False)
    os.replace(tmp, MAP_PATH)


def main() -> int:
    args = sys.argv[1:]
    refresh = '--refresh' in args
    only = [a for a in args if not a.startswith('--')]
    shops = shop_list()
    if only:
        want = set(only)
        shops = [s for s in shops if s['id'] in want]
        missing = want - {s['id'] for s in shops}
        if missing:
            print('unknown ids', len(missing), flush=True)
    cur = load_json(MAP_PATH, {})
    # drop map entries whose file vanished
    todo = []
    skipped = 0
    for s in shops:
        rec = cur.get(s['id']) or {}
        if not refresh and is_fresh(rec):
            skipped += 1
            continue
        todo.append(s)
    print(f'todo {len(todo)} skip_fresh {skipped} shops {len(shops)}', flush=True)
    if todo:
        # warm globe hashes once, before threads
        n = len(globe_hashes())
        print(f'globe-hashes {n}', flush=True)
        with ThreadPoolExecutor(WORKERS) as ex:
            futs = [ex.submit(one, s) for s in todo]
            for i, fut in enumerate(as_completed(futs), 1):
                rec = fut.result()
                cur[rec['id']] = rec
                if i % 25 == 0 or i == len(todo):
                    save_map(cur)
                    print(f'{i}/{len(todo)}', flush=True)
        save_map(cur)
    # summary over the shops we care about (the current 538, or the subset)
    ids = {s['id'] for s in shop_list()} if not only else {s['id'] for s in shops}
    from collections import Counter
    ok = fail = 0
    srcs = Counter()
    for lid in ids:
        rec = cur.get(lid) or {}
        if rec.get('status') == 'ok' and rec.get('path') and os.path.isfile(f"{B}/app/public{rec['path']}"):
            ok += 1
            srcs[rec.get('src') or 'unknown'] += 1
        else:
            fail += 1
    print('done', 'ok', ok, 'none', fail, 'src', dict(srcs), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
