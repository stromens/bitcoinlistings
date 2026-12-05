#!/usr/bin/env python3
"""Per-shop product catalog for the index: real product / collection titles with their real page paths.
catalog(id, has_giftcard_tag) -> (base, [[title, path_or_empty, image_or_empty], ...]). cap<=0 means every crawled product (+ up to 40 vendor/type terms, no link)."""
import _paths  # noqa: E402
import json, os, re
from urllib.parse import urlparse, unquote
from digest import GENERIC, load
from caputil import hit_cap, take, under_cap
B = _paths.ROOT_S
LINK_STATUS = f'{B}/data/link_status.json'
_ls = None
def link_status():
    global _ls
    if _ls is None: _ls = json.load(open(LINK_STATUS)) if os.path.exists(LINK_STATUS) else {}
    return _ls
SEG_GENERIC = re.compile(r'^(all|shop|store|products?|collections?|categor[a-z]*|product-category|kategorie|produkt[e]?|produits?|productos?|prodotti|prodotto|item|p|tienda|winkel|new-arrivals|hot-sellers|clearance|sale|page|\d+|[a-z]{2}(-[a-z]{2})?|index|default|uncategori[sz]ed|sin-categoria|questions|reviews|specs|feed|amp)$', re.I)
GIFT = re.compile(r'gift ?card|e-?gift|giftcard|gutschein|voucher|cadeaukaart|carte cadeau|tarjeta regalo', re.I)
EXTRA_GENERIC = re.compile(r'^(uncategori[sz]ed|sin categor[ií]a|non class[ée]|default|test|test product|sample product|hot sellers|clearance|home page|frontpage|coupons?|.*\\bcoupons?)$', re.I)
# Accessories (cases, screen protectors, chargers...) - demoted in the product grid unless the query asks for them.
ACC_WORDS = (r"case|cases|cover|covers|bumper|folio|wallet case|protector|protectors|screen ?guard|screenforce|tempered|glass|"
             r"film|privacy filter|lens protector|charger|chargers|charging|cable|cables|adapter|adaptor|hub|dock|docking|sleeve|"
             r"holder|cushions?|ear ?pads?|ear ?hooks?|ear ?tips|eartips|batter(?:y|ies)|warranty|mount|stand|kickstand|skin|skins|decal|pouch|grip|popsocket|stylus|pencil|keyboard|"
             r"power ?bank|battery pack|magsafe|wireless charg\w*|ear ?tips|cleaning kit|replacement|repair|spare parts?|lcd|digitizer|"
             r"accessor\w*|capa|capinha|funda|coque|housse|h[uü]lle|etui|custodia|pellicola|schutzglas|panzerglas|cargador|ladeger[aä]t|"
             r"ladekabel|cabo|carregador|pel[ií]cula")
ACC_BRANDS = (r"belkin|spigen|otterbox|otter box|esr|zagg|invisibleshield|mophie|anker|ugreen|kensington|pitaka|casetify|case-mate|case mate|"
              r"pelican|incipio|nillkin|baseus|satechi|twelve south|moft|peak design|nomad|torras|uag|urban armor|lifeproof|supcase|"
              r"ringke|tech21|dbrand|whitestone|paperlike|tomtoc|inateck|amazon basics|j5create|nimble|native union|speck|mous|"
              r"burga|caseology|totallee|thinborne|bellroy|elago|logitech|apple pencil")
ACC_RE = re.compile(r"\b(?:" + ACC_WORDS + r")\b", re.I)
ACC_BRAND_RE = re.compile(r"\b(?:" + ACC_BRANDS + r")\b", re.I)
ACC_FOR_RE = re.compile(r"\b(?:for|compatible with|fits|pour|para|f[uü]r|per)\s+(?:the\s+)?(?:apple\s+)?(?:iphone|ipad|macbook|airpods|samsung|galaxy|pixel|apple watch|trezor|ledger|coldcard|bitbox|jade)\b", re.I)
ACC_SHOP_TAGS = {'phone accessories', 'phone case', 'phone cases', 'iphone case', 'screen protector', 'ear pads', 'cases'}
def accessory_shop(tags, sells):
    """Shops that mainly sell accessories (Case-Mate, replacement ear pads...): all their items count as accessories."""
    head = (sells or '').split(',')[0].split(':')[0]
    return bool(set((tags or [])[:3]) & ACC_SHOP_TAGS) or bool(re.search(r'\b(cases?|accessor\w*|replacement|ear ?pads|screen protectors?|chargers?)\b', head, re.I))
def is_accessory(title, extra=''):
    """title + Shopify vendor/product type -> True for accessories (iPhone case, MacBook hub, Trezor cover...)."""
    # a mixed product type such as '3D Printer & Accessories' does not make the printer itself an accessory
    ex = re.sub(r'(&|\band\b|\+|/|,)\s*accessor\w*', ' ', extra or '', flags=re.I)
    return bool(ACC_RE.search(title) or ACC_FOR_RE.search(title) or ACC_BRAND_RE.search(title) or ACC_BRAND_RE.search(ex)
                or re.search(r'accessor|case|protector|cable|charger|adapter|cover', ex, re.I))

def first_srcset_url(value):
    """First URL from an img src or srcset, without splitting on commas inside a URL.

    HTML srcset candidates are separated by comma+whitespace (`url 800w, url 1600w`).
    Cloudflare image URLs keep commas in the path (`.../cdn-cgi/image/width=256,format=auto/.../file.jpg`)
    and must be kept whole.
    """
    s = (value or '').strip()
    if not s or s.startswith('data:'):
        return ''
    part = re.split(r',\s+', s, maxsplit=1)[0].strip()
    m = re.match(r'(\S+?)(?:\s+\d+[wx]|\s+[0-9.]+x)?$', part)
    return m.group(1) if m else part.split()[0]


def img_compact(u, base=''):
    """Shopify CDN: drop the ?v= cache-buster (the app adds ?width= for a small thumbnail). Others unchanged.
    A shop-relative URL ('/pub/media/...', 'images/x.jpg') is resolved against the shop's base when given."""
    if not u: return ''
    u = str(u).strip()
    if u.startswith('data:'): return ''
    if u.startswith('//'): u = 'https:' + u
    elif base and not u.startswith('http'):
        from urllib.parse import urljoin
        u = urljoin(base, u)
    if 'cdn.shopify.com' in u or '/cdn/shop/' in u: u = u.split('?')[0]
    u = u.replace(' ', '%20')
    # a srcset split that stopped at width=N has no image file and must not be stored
    if re.search(r'/cdn-cgi/image/width=\d+$', u):
        return ''
    return u if u.startswith('http') else ''
def seg_title(path):
    segs = [unquote(s) for s in urlparse(path).path.strip('/').split('/') if s]
    segs = [re.sub(r'\.(html?|php|aspx)$', '', s) for s in segs]
    good = [s for s in segs if not SEG_GENERIC.match(s)]
    if not good: return ''
    t = re.sub(r'[-_+]+', ' ', good[-1]); t = re.sub(r'\b(\d{5,}|[0-9a-f]{10,})\b', '', t)
    return re.sub(r'\s+', ' ', t).strip()
def ok_title(t):
    t = (t or '').strip(' -|•·')
    return bool(t) and 2 < len(t) <= 110 and not GENERIC.match(t) and not EXTRA_GENERIC.match(t) and not re.match(r'^[\d\W]+$', t)

GENERIC_PRODUCT_TITLE = re.compile(
    r'^(product([-\s]?\d+)?|item(\s*\d+)?|sample(\s*product)?|placeholder|demo(\s*product)?)$',
    re.I,
)

def recover_generic_title(title, path='', description=''):
    """Replace a placeholder name like 'Product' or 'product-73' with a real one.

    Prefers a descriptive URL slug, then the first phrase of a product description.
    Returns the original title when nothing better is available.
    """
    t = (title or '').strip()
    if t and not GENERIC_PRODUCT_TITLE.match(t):
        return t
    st = seg_title(path or '')
    if st and not GENERIC_PRODUCT_TITLE.match(st):
        return re.sub(r'\s+', ' ', st).strip().title()
    raw = re.sub(r'<[^>]+>', ' ', description or '')
    raw = re.sub(r'\s+', ' ', raw).strip()
    if raw:
        phrase = re.split(r'\s*[/|•]\s*|\.\s+', raw, maxsplit=1)[0].strip()
        phrase = phrase.strip(' -–,')
        if 3 < len(phrase) <= 80 and not GENERIC_PRODUCT_TITLE.match(phrase):
            return phrase
    return t

def real_price(price):
    """Keep the shop's stated price, but a literal 0 is not a listed selling price."""
    if not price: return ''
    try:
        if float(str(price).replace(',', '').replace(' ', '')) == 0:
            return ''
    except (TypeError, ValueError):
        pass
    return price


# ---- product vs. non-product (category / collection / listing / info pages) --------------------------------
NONPROD_PATH = re.compile(
    r'/(collections?|categor(?:y|ies|ie|ia|ias)|product-category|product_cat|produkt-kategorie|kategorie[n]?|kategori(?:er|a)?|'
    r'categorie[s]?|shop/category|blogs?|news|magazine?|magazin|tags?|brands?|marken|marques|pages?|questions|reviews|cart|basket|warenkorb|'
    r'checkout|kasse|account|login|register|search|suche|compliance|contact|kontakt|about|about-us|o-nas|faq|terms|agb|'
    r'privacy|datenschutz|impressum|policy|polic(?:ies|y)|shipping|returns|knowledge-base|wishlist|compare|sitemap|'
    r'disclosure|disclosures)(?:/|$|\?|\.html?$)', re.I)
# Legal / info pages that must never appear as a product row (title or link).
# Matches a full path segment or a numeric-prefix slug (/911-disclosure). Product slugs
# like /products/privacy-matters-tee or /legal-pad do not match.
JUNK_PRODUCT_PATH = re.compile(
    r'(?:^|/)(?:(?:\d{1,6}-)?'
    r'(?:disclosures?|privacy(?:-policy)?|terms(?:-and-conditions|-of-(?:service|use|sale|purchase))?'
    r'|legal(?:-notice|-disclaimer|-information)?|about(?:-us)?|contact(?:-us)?'
    r'|faqs?|blogs?|cart|account|login|sign-?in|sign-?up|policy|policies'
    r'|impressum|datenschutz|agb|o-nas|magazine?|magazin'
    r'|careers?|jobs?|hiring|newsroom|press(?:-releases?)?|newsletter'
    r'|articles?|posts?|news|nieuws|recepten|recipes?|recettes?|recetas?|recept)'
    r')(?:/|$|\?|\.html?$)',
    re.I)
# Report / whitepaper / event / podcast pages: drop only when unpriced and not
# a clear product URL. A paid PDF report or ticket with a shop-stated price stays.
SOFT_JUNK_PRODUCT_PATH = re.compile(
    r'(?:^|/)(?:(?:\d{1,6}-)?'
    r'(?:reports?|white-?papers?|events?|podcasts?(?:-episodes?)?|podcast-episode|guides?)'
    r')(?:/|$|\?|\.html?$)',
    re.I)
# Category / collection INDEX pages at any depth.
# Shopify /collections/<slug> (plural). Do not use singular /collection/<slug>
# — some shops (e.g. Karethic) serve real products there.
# Never match /collections/x/products/handle (handled in collection_index_path).
COLLECTION_INDEX_PATH = re.compile(
    r'/(?:collections|categor(?:y|ies)|product-category|product_cat|'
    r'produkt-kategorie|kategorien|kategori(?:er)?|categories|'
    r'categorie|shop/category)(?:/[^/]+)*/?$',
    re.I)
CMS_PAGE_PATH = re.compile(r'/(?:pages?)/', re.I)
# Tight product URLs only. Do not use PRESTA-style /123-slug (that is how
# /911-disclosure and /2026-report were mistaken for products).
TIGHT_PRODUCT_URL = re.compile(
    r'/(?:products?|produkt|produkte|produit|produits|producto|productos|'
    r'prodotto|prodotti|product-page|items?)/[^/]+',
    re.I)
TIGHT_P_URL = re.compile(r'(?:^|/)p/[^/]+', re.I)
# CCV-style /webshop/<id>-<section>, and generic /shop/<section> listing pages only.
# Product URLs under /shop/<slug> (hats, soaps, Woo shops, custom carts) stay products.
LISTING_PATH = re.compile(
    r'/webshop/\d+-[^/]+/?$'
    r'|/shop/(all|all-products|products|catalog|catalogue|collections?|categor(?:y|ies)|merch|merchandise|sale|new|new-arrivals)(?:/|$|\?)',
    re.I)

# checkout add-ons and placeholders a shop lists as "products" (no photo, nothing to buy on its own)
NONPROD_TITLE = re.compile(
    r'^(free returns?|(add )?(a )?tips?|'
    r'(expedited|express|priority|tracked|international|upgraded?|fast|insured|courier)?\s*'
    r'(re-?)?(shipping|shipment|delivery|collection)(\s*(upgrade|protection|insurance|fee|\(.*\)))?|'
    r'(courier|exchange|swop)(\s+re-?delivery)?(\s+(collection|delivery))?\s+fees?|'
    r'(regular|one[ -]?off)\s+donations?|'
    r'test(\s*\$?\d+|\s+(cart|order|item|product|shipping(\s+cart)?))?|'
    r'dummy|'
    r'.*\b(shipping (upgrade|protection|insurance)|tracked shipment|package protection|gift ?wrap(ping)?|'
    r'custom donation amount|donation amount|product limit credit purchase|payment link|custom payment|balance payment)\b.*|'
    r'r[ée]exp[ée]dition\b.*)$', re.I)

def nonproduct_path(path):
    p = urlparse(path or '').path or ''
    return bool(NONPROD_PATH.search(p) or LISTING_PATH.search(p))

def junk_product_path(path):
    """True for legal/info URLs that must not be indexed as products."""
    raw = path or ''
    p = urlparse(raw).path if '://' in raw else (urlparse(raw).path or raw)
    p = (p or '').split('?')[0]
    return bool(JUNK_PRODUCT_PATH.search(p))

def _path_only(path):
    raw = path or ''
    p = urlparse(raw).path if '://' in raw else (urlparse(raw).path or raw)
    return (p or '').split('?')[0]

# Blog / publication hosts. A shop's own store is never on these; the hole
# that let blog.bitvocation.com/p/... through is that /p/slug is also an
# Orderla (and similar) product URL, and path-only guards never saw "blog".
EDITORIAL_HOST = re.compile(
    r'^(?:www\.)?(?:blog|news|newsletter|journal|magazine|magazin|presse?|newsroom)\.'
    r'|(?:^|\.)(?:substack\.com|medium\.com|beehiiv\.com|ghost\.io|'
    r'hashnode\.dev|hashnode\.com)$',
    re.I)
# Homepage badges and social profile links that are not buyable products.
NONSHOP_OFFSITE_HOST = re.compile(
    r'(?:^|\.)(?:producthunt\.com|g2\.com|capterra\.com|trustpilot\.com|primal\.net)$',
    re.I)

def url_hostname(url):
    raw = url or ''
    if '://' in raw:
        return (urlparse(raw).hostname or '').lower()
    return ''

def editorial_product_url(url):
    """True for blog/news/newsletter/Substack/Medium hosts (full URL only)."""
    h = url_hostname(url)
    return bool(h and EDITORIAL_HOST.search(h))

def nonshop_offsite_url(url):
    """True for review-badge and social-profile hosts (full URL only)."""
    h = url_hostname(url)
    return bool(h and NONSHOP_OFFSITE_HOST.search(h))


def soft_junk_product_path(path):
    return bool(SOFT_JUNK_PRODUCT_PATH.search(_path_only(path)))

def collection_index_path(path):
    p = _path_only(path)
    # Shopify product URLs nested under a collection.
    if re.search(r'/collections/.*/products?/', p, re.I):
        return False
    return bool(COLLECTION_INDEX_PATH.search(p))

def tight_product_url(path):
    """True for /products/handle, /product/id, /product-page/x, /p/slug, or product_id= query."""
    raw = path or ''
    pu = urlparse(raw if '://' in raw else raw)
    p = pu.path or _path_only(raw)
    q = pu.query or ''
    if re.search(r'(?:^|&)(?:product_id=\d+|route=product/product(?:&|$))', q, re.I):
        return True
    if TIGHT_PRODUCT_URL.search(p):
        return True
    if TIGHT_P_URL.search(p) and not CMS_PAGE_PATH.search(p):
        return True
    return False

# Legal / account segments that stay dropped even under /products/handle.
LEGAL_INFO_SEGMENT = re.compile(
    r'(?:^|/)(?:(?:\d{1,6}-)?'
    r'(?:disclosures?|privacy(?:-policy)?|terms(?:-and-conditions|-of-(?:service|use|sale|purchase))?'
    r'|legal(?:-notice|-disclaimer|-information)?|about(?:-us)?|contact(?:-us)?'
    r'|faqs?|cart|account|login|sign-?in|sign-?up|policy|policies'
    r'|impressum|datenschutz|agb|o-nas|careers?|jobs?|hiring)'
    r')(?:/|$|\?|\.html?$)',
    re.I)

def drop_catalog_row(path, price='', kind=''):
    """True if this URL must not appear as a product row.

    Legal/info pages and category/collection index pages are dropped.
    A paid item at a product URL (e.g. /products/press-release, a paid PDF
    report) is kept, except legal/account handles like /products/privacy-policy.
    Report / whitepaper / event / podcast / guide / CMS /pages/ rows without a
    shop-stated price and without a clear product URL are dropped.
    Blog, news, newsletter and Substack hosts, and review-badge / social
    profile hosts, are always dropped (a /p/ slug on blog.example.com is a
    post, not an Orderla product). Collection rows (kind 'c') are not products.
    """
    raw = path or ''
    if editorial_product_url(raw) or nonshop_offsite_url(raw):
        return True
    p = _path_only(path)
    if kind == 'c' or collection_index_path(p):
        return True
    if junk_product_path(p):
        # /products/press-release is a product handle; /products/privacy-policy is not.
        if tight_product_url(path or p) and not LEGAL_INFO_SEGMENT.search(p):
            return False
        return True
    if real_price(price):
        return False
    if tight_product_url(path or p):
        return False
    if soft_junk_product_path(p) or CMS_PAGE_PATH.search(p):
        return True
    return False

# ---- shop-level non-product rows (BL: blog posts / free sessions crawled as products) ---------------------
# Rules only, zero AI. Every rule touches rows WITHOUT a shop-stated price only (price 0 counts as none);
# a priced row is never dropped here. Reviewed on 2026-12-04 at 100% precision (results/nonproduct-scan/).
#
# Rule "outside_product_pattern": on HTML / sitemap crawls (no shop product API), when >=95% of the shop's
# priced rows sit on tight product URLs (/product/x, /products/x, /p/x ...), an unpriced row whose URL does
# not use one of those same product URL patterns is a blog post, news item, nav link, add-to-cart button or
# marketing page (BitcoinVN /shop/<article>/, Prusa /p/case-studies/..., Idaho Tallow /shop/candles).
# Rows with a variant query (?design=..&colour=..) are kept.
# Rule "free_service": free consultations / sessions / calls / appointments / webinars, newsletter sign-ups
# and contact pages. Rule "donation": unpriced donation pages (custom amount).
_TIGHT_KIND = re.compile(
    r'/(products?|produkt|produkte|produit|produits|producto|productos|prodotto|prodotti|product-page|items?|p)/[^/]+', re.I)
_JUNK_QUERY = re.compile(r'(?:^|&)(?:add-to-cart|wpam_id|ref)=', re.I)
# Free consultation / session / call / demo, stated as free in the title or URL.
FREE_SERVICE_TITLE = re.compile(
    r'\b(?:free|complimentary|gratis|kostenlos|gratuit[ae]?s?)\b.*\b(?:consult\w*|session|call|webinar|appointment|meeting|demo)\b'
    r'|\b(?:consult\w*|session|call|webinar|appointment|meeting|demo)\b.*\b(?:free|complimentary|gratis|kostenlos)\b', re.I)
# Service / newsletter / contact rows: dropped only when the shop states a price of exactly 0, or the row is a
# newsletter sign-up / consent link. A paid "30 Min Consultation" whose price we could not read is kept.
SERVICE_TITLE = re.compile(
    r'^\s*(?:(?:free|book(?:\s+an?)?|schedule(?:\s+an?)?|online|intro(?:ductory)?|initial|discovery|strategy|posture|private'
    r'|1[:-]1|one[- ]on[- ]one|\d+\s*(?:min(?:ute)?s?|h(?:our)?s?)|video|phone|zoom)\s+)*'
    r'(?:consult(?:ation|ing)?s?|call|appointment|webinar|meeting|session)(?:\s+(?:session|call|booking))?\s*$'
    r'|\bnewsletters?\b'
    r'|^\s*(?:contact(?:\s+us)?|get\s+in\s+touch|kontakt|subscribe)\s*$', re.I)
SIGNUP_WORD = re.compile(r'\b(?:subscribe|sign[- ]?up|consent|receive|opt[- ]?in)\b|consent-to|free-newsletter', re.I)
DONATION_TITLE = re.compile(r'\b(?:donat(?:e|ion|ions)|spende)\b(?!\s+(?:box|jar|bin|bag|bucket|tin|chest))', re.I)


def _row_path_kind(path):
    m = _TIGHT_KIND.search(_path_only(path))
    if not m:
        return ''
    k = m.group(1).lower()
    # one family per word: product/products, produit/produits, item/items, prodotto/prodotti
    return {'products': 'product', 'produkte': 'produkt', 'produits': 'produit', 'productos': 'producto',
            'prodotti': 'prodotto', 'items': 'item'}.get(k, k)


def nonproduct_row_reasons(items, src=''):
    """Return a list (same length as items) of '' (keep) or the rule name that drops the row.

    items are crawl rows [title, path, kind, extra, img, _, price, currency, stock].
    """
    src0 = (src or '').split('+')[0]
    rows = [it if isinstance(it, list) else [] for it in items]
    def price_of(it):
        return real_price(it[6] if len(it) > 6 else '')
    pattern_shop = False
    kinds = set()
    if src0 in ('html', 'sitemap'):
        priced = [it for it in rows if len(it) > 1 and price_of(it)]
        pk = [_row_path_kind(it[1]) for it in priced]
        tight = sum(1 for k in pk if k)
        all_tight = sum(1 for it in rows if len(it) > 1 and _row_path_kind(it[1]))
        if priced and all_tight >= 5 and tight / len(priced) >= 0.95:
            pattern_shop = True
            kinds = {k for k in pk if k}
    out = []
    for it in rows:
        if len(it) < 2 or price_of(it):
            out.append(''); continue
        title, path = it[0] or '', it[1] or ''
        raw_price = str(it[6] if len(it) > 6 else '').strip()
        explicit_zero = bool(raw_price) and not real_price(raw_price)
        slug = _path_only(path).replace('-', ' ').replace('_', ' ')
        if (FREE_SERVICE_TITLE.search(title) or FREE_SERVICE_TITLE.search(slug)
                or ((SERVICE_TITLE.search(title) or SERVICE_TITLE.search(slug.strip(' /').rsplit('/', 1)[-1]))
                    and (explicit_zero or SIGNUP_WORD.search(title) or SIGNUP_WORD.search(path)))):
            out.append('free_service'); continue
        if DONATION_TITLE.search(title):
            out.append('donation'); continue
        if pattern_shop and path:
            q = urlparse(path).query or ''
            if (not q or _JUNK_QUERY.search(q)) and _row_path_kind(path) not in kinds:
                out.append('outside_product_pattern'); continue
        out.append('')
    return out


def drop_nonproduct_rows(items, src=''):
    """Filter crawl rows with nonproduct_row_reasons; returns (kept, Counter of dropped by rule)."""
    from collections import Counter
    reasons = nonproduct_row_reasons(items, src)
    c = Counter(r for r in reasons if r)
    return [it for it, r in zip(items, reasons) if not r], c


_STOP = {'the','and','for','with','von','und','der','die','das','les','des','pour','con','del','new','set','pack','size','kit','black','white','red','blue','green','grey','gray','violet','purple','pink','small','large','medium'}
def _toks(t):
    return {w for w in re.findall(r'[a-z0-9]{3,}', (t or '').lower()) if not w.isdigit() and w not in _STOP}

def same_line(titles):
    """True when items sharing one image are variants of one product line (wire colours, tyre sizes),
    i.e. >=80% of them share a significant title word. A logo/banner reused on unrelated products fails."""
    if len(titles) < 2: return True
    cnt = {}
    for t in titles:
        for w in _toks(t): cnt[w] = cnt.get(w, 0) + 1
    return bool(cnt) and max(cnt.values()) >= 0.8 * len(titles)

def page_probe():
    """image_fill.py results: {shop: {path: [img, epoch, kind]}}; kind 'product' | 'list' | ''."""
    if page_probe.cache is None:
        try: page_probe.cache = json.load(open(f'{B}/data/image-fill-cache.json'))
        except Exception: page_probe.cache = {}
    return page_probe.cache
page_probe.cache = None

def catalog(lid, giftcard_shop=False, cap=0):
    p = f'{B}/crawl/products/{lid}.json'
    data = json.load(open(p)) if os.path.exists(p) else {}
    catalog.last_fetched = data.get('fetchedAt') or ''
    catalog.last_src = data.get('src') or ''
    base = data.get('base') or ''
    st = link_status().get(lid, {})
    bad = set(st.get('bad', [])); drop_all = st.get('dropAll', False)
    cols, prods, extras = [], [], []
    seen = set()
    def add(lst, title, path, img='', price='', currency='', stock=''):
        k = re.sub(r'[^a-z0-9]+', ' ', title.lower()).strip()
        if not k or k in seen: return
        if GIFT.search(title) and not giftcard_shop: return   # a shop's own store gift card is not a product line
        seen.add(k)
        if drop_all or path in bad: path = ''
        lst.append([title, path, img if path else '', real_price(price) if path else '', currency if path else '', (stock if path else '')])
    raw = data.get('items', [])
    # Blog posts, nav links, free sessions, donation pages (rules only; unpriced rows only).
    raw, _np = drop_nonproduct_rows([it for it in raw if isinstance(it, list) and len(it) >= 2], data.get('src') or '')
    catalog.last_nonproduct = dict(_np)
    xinfo = {}   # normalised title -> vendor / product type (Shopify), used for accessory detection
    catalog.last_extra = xinfo
    cinfo = {}   # normalised title -> 'product_type|tags/categories' from the shop itself
    catalog.last_cats = cinfo
    # an image shared by many items is a site logo / placeholder, not a product photo
    cnt = {}
    for it in raw:
        im = it[4] if len(it) > 4 else ''
        if im: cnt[im] = cnt.get(im, 0) + 1
    shared = {im for im, n in cnt.items() if n >= 3 and n > 0.2 * len(raw)} | {im for im, n in cnt.items() if n >= 8}
    # a shared image is generic (logo/banner) unless the items sharing it are variants of one product line
    generic_img = {im for im in shared
                   if not same_line([(it[0] or seg_title(it[1] or '')) for it in raw if len(it) > 4 and it[4] == im])}
    probe = page_probe().get(lid, {})
    catalog.last_dropped = 0
    for it in raw:
        title, path, kind, extra = it[:4]
        title = recover_generic_title(title, path)
        img = it[4] if len(it) > 4 else ''
        price = it[6] if len(it) > 6 else ''
        currency = it[7] if len(it) > 7 else ''
        stock = it[8] if len(it) > 8 else ''
        if img in generic_img or re.search(r'placeholder|woocommerce-placeholder|no[-_]?image', img, re.I): img = ''
        # Bare / site logos (logo.png, site-logo.svg, header-logo.webp) are not product photos.
        # Keep brand art like digi-logo-300x300.webp; also keep the image when the
        # product itself is a logo item (Logo Pin, Logo Patch Hat).
        if img and re.search(r'logo', img, re.I) and not re.search(r'logo', (title or '') + ' ' + (path or ''), re.I):
            from os.path import basename
            fname = basename(urlparse(img).path or '')
            if re.fullmatch(r'(?:site|shop|store|header|footer|nav|main|brand)?[-_]?logo(?:[-_.].*)?', fname or '', re.I):
                img = ''
        if kind == 's': title = (title or '').strip() or seg_title(path)
        # Index guard: drop legal/info URLs, category/collection index pages, and
        # unpriced report/whitepaper/event/podcast/CMS pages entirely (do not keep
        # the slug as a searchable "product"). A blanket drop of every row without
        # a price would hide thousands of real products whose shops omit a price
        # in the feed, so unpriced rows are kept when they have a real name, are
        # not a junk path, and are not a soft-junk/CMS page without a product URL.
        if drop_catalog_row(path, price, kind):
            catalog.last_dropped += 1
            continue
        if not ok_title(title): continue
        # Non-products never get a product link (title kept as a search term only):
        #  - collections and category/listing/info URLs;
        #  - pages our page probe saw as a listing;
        #  - sitemap guesses with neither a price nor a photo from the shop (not shown to be a product page).
        pr = probe.get(path) or []
        pkind = pr[2] if len(pr) > 2 else ''
        # Title-based checkout add-ons (shipping fees, donations, test SKUs, gift wrap) are
        # unlinked even when the shop attached a photo; they are not browsable products.
        # Sitemap guesses with neither a price nor a photo are unlinked (not shown
        # to be a product page). Rows from a shop product API (kind 'p') keep their
        # permalink even when the amount is variable / blank and a logo-style
        # filename was stripped, so e.g. a prepaid top-up still has a working link.
        if path and (kind == 'c' or nonproduct_path(path) or pkind == 'list' or NONPROD_TITLE.match(title or '')
                     or (kind != 'p' and not price and not img and pkind != 'product')):
            path = ''; catalog.last_dropped += 1
        (cols if kind == 'c' else prods).append((title, path, img_compact(img, base), price, currency, stock))
        if extra: xinfo[re.sub(r'[^a-z0-9]+', ' ', title.lower()).strip()] = extra
        if len(it) > 5 and it[5] and it[5] != '|': cinfo[re.sub(r'[^a-z0-9]+', ' ', title.lower()).strip()] = it[5]
        if extra: extras.append(extra)
    out = []
    for t, pth, im, price, currency, stock in cols[:20]:
        add(out, t, pth, im, price, currency, stock)
    catalog.last_ncol = len(out)   # the first last_ncol items are collections/categories, the rest products
    for t, pth, im, price, currency, stock in prods:
        if hit_cap(len(out), cap): break
        add(out, t, pth, im, price, currency, stock)
    # fallback: product titles from the first crawl (no URL known) when the product pass found nothing
    if not data.get('items'):
        c = load(lid) or {}
        _fb = ((c.get('shopify') or {}).get('products', []) + (c.get('woo') or {}).get('products', []))
        for t in (take(_fb, cap) if cap else _fb):
            if ok_title(t): add(out, t, '', '')
    ex = []
    for e in dict.fromkeys(extras):
        if len(ex) >= 40: break
        if ok_title(e) and e.lower() not in seen: ex.append([e, '', '', '', '']); seen.add(e.lower())
    return base, out + ex
