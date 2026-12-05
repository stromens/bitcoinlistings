#!/usr/bin/env python3
"""Extract and normalise structured size option values from shop catalogs.

Optional catalog field (index 9): a list of size strings the product is sold in.
Older readers that only use indexes 0–8 keep working; the field is omitted when
there are no stated sizes. Values come from the shop's own options/variants or
attributes. Never guessed. When variant.available exists, only available sizes
are kept.
"""
from __future__ import annotations
import re

I = re.I

# Option / attribute names that mean a wearable size (not "packet size", "full-size", etc.)
SIZE_NAME = re.compile(
    r"(?:^|[\s(\-/])(?:size|sizes|gr(?:ö|oe|o|ø)[ßs]{0,2}e|taille|talla|maat|storlek|"
    r"taglia|tamanho|pointure|punto|konfektion|numeracja|velikost|rozmiar|waist|length|wijdte|lengte|longueur|tour\s+de\s+taille|weite|länge|laenge|"
    r"m[ăa]rime|koko|m[ée]ret|sizeu|サイズ|"
    r"(?:eu|eur|uk|usa|us|ita|it)\b|"
    r"(?:us|usa|eu|eur|uk)\s*(?:men|mens|women|womens|man|lady|ladies|male|female)|"
    r"(?:us|usa|eu|eur|uk)\s*(?:men|women)['’]?s|"
    r"(?:mens|womens)\s*(?:us|usa|eu|eur|uk|size)|"
    r"(?:men|women)['’]?s\s*(?:us|usa|eu|eur|uk|size))(?:$|[\s)\-/:]|\b)",
    I,
)
NOT_SIZE_NAME = re.compile(
    r'packet|file|screen|engine|portion|serving|family\s*size|travel\s*size|'
    r'full[-\s]?size|king[-\s]?size|queen[-\s]?size|plus\s*size\s*collection|'
    r'font|page|cache|batch|chunk',
    I,
)
SKIP_VAL = re.compile(
    r'^(?:default(?:\s+title)?|n/?a|none|select|choose|[-–—._])$',
    I,
)
# "OS" alone is too short to treat as One size unless the option clearly says so

LETTER_MAP = {
    'xxs': 'XXS', '2xs': 'XXS', 'xxx s': 'XXS', 'extra extra small': 'XXS',
    'xs': 'XS', 'extra small': 'XS', 'x-small': 'XS', 'xsmall': 'XS', 'x small': 'XS',
    's': 'S', 'small': 'S',
    'm': 'M', 'medium': 'M', 'med': 'M',
    'l': 'L', 'large': 'L',
    'xl': 'XL', 'x-large': 'XL', 'xlarge': 'XL', 'x large': 'XL', 'extra large': 'XL',
    'xxl': 'XXL', '2xl': 'XXL', 'xx-large': 'XXL', '2x': 'XXL', 'extra extra large': 'XXL',
    'xxxl': '3XL', '3xl': '3XL', '3x': '3XL', 'xxx-large': '3XL',
    '4xl': '4XL', '4x': '4XL', 'xxxxl': '4XL',
    '5xl': '5XL', '5x': '5XL',
    # spaced forms shops write as "2 XL" / "3 XL" (must beat LETTER_IN matching only "XL")
    '2 xl': 'XXL', '3 xl': '3XL', '4 xl': '4XL', '5 xl': '5XL', '6 xl': '6XL',
    '2 xs': 'XXS',
}
ONE_RX = re.compile(
    r'^(?:one\s*size(?:\s*fits\s*all)?|osfa|talla\s+[uú]nica|taille\s+unique|'
    r'einheitsgr[öo][ßs]e|taglia\s+unica|tamanho\s+[uú]nico|onesize|one-size|'
    r'universal\s*size|unica|one|os)$',
    I,
)
WAIST = re.compile(
    r'^(?:w\s*)?(\d{2})\s*(?:w)?\s*[/x×]\s*(?:l\s*)?(\d{2})\s*(?:l)?$',
    I,
)
WAIST2 = re.compile(r'^w\s*(\d{2})(?:\s*[/\s,]*l\s*(\d{2}))?$', I)
EU_PREF = re.compile(r'^(?:eu|eur|europe(?:an)?)\s*[:\-]?\s*(\d{2}(?:[.,]5)?)$', I)
US_PREF = re.compile(r'^(?:us|usa)\s*[:\-]?\s*(\d{1,2}(?:[.,]5)?)$', I)
UK_PREF = re.compile(r'^(?:uk)\s*[:\-]?\s*(\d{1,2}(?:[.,]5)?)$', I)
BARE_NUM = re.compile(r'^(\d{1,2}(?:[.,]5)?)$')
LETTER_IN = re.compile(
    r'\b(xxxxl|xxxl|xxl|xxs|5xl|4xl|3xl|2xl|2xs|5x|4x|3x|2x|xs|xl|s|m|l)\b|'
    r'\b(extra\s+extra\s+small|extra\s+small|extra\s+extra\s+large|extra\s+large|'
    r'xxx-large|xx-large|x-large|x-small|xsmall|xlarge|small|medium|large)\b',
    I,
)


def is_size_option(name: str) -> bool:
    n = (name or '').strip()
    if not n or NOT_SIZE_NAME.search(n):
        return False
    # taxonomy pa_size, pa_groesse, attribute_size
    n = re.sub(r'^(?:pa_|attribute_)', '', n, flags=I)
    return bool(SIZE_NAME.search(n))


def _region_from_name(name: str) -> str:
    n = (name or '').lower()
    if re.search(r'\buk\b', n):
        return 'UK'
    if re.search(r'\b(us|usa)\b', n):
        return 'US'
    if re.search(r'\b(eu|eur|europe)\b', n):
        return 'EU'
    return ''

def _axis_from_name(name: str) -> str:
    n = (name or '').lower()
    if re.search(r'waist|wijdte|tour\s+de\s+taille|weite', n) and not re.search(r'size', n) or re.search(r'\bwaist\b', n):
        return 'W'
    if re.search(r'\blength\b|lengte|longueur|länge|laenge|inseam', n):
        return 'L'
    return ''


def _clean_val(v) -> str:
    if v is None:
        return ''
    s = re.sub(r'\s+', ' ', str(v)).strip()
    if not s or SKIP_VAL.match(s):
        return ''
    return s


def _uniq(seq):
    out, seen = [], set()
    for x in seq:
        k = str(x).strip().lower()
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(x)
    return out


def _values_from_variants(variants, size_idxs, names):
    """size_idxs: 1-based option indexes. Keep a size if any available variant has it,
    or if no variant carries an `available` field."""
    any_avail = any(isinstance(v, dict) and 'available' in v for v in variants or [])
    found = []
    seen = set()
    for v in variants or []:
        if not isinstance(v, dict):
            continue
        if any_avail and v.get('available') is False:
            continue
        for i in size_idxs:
            raw = _clean_val(v.get(f'option{i}'))
            if not raw:
                continue
            region = _region_from_name(names.get(i, ''))
            if region and not re.match(rf'^{region}\b', raw, I):
                raw = f'{region} {raw}'
            axis = _axis_from_name(names.get(i, ''))
            if axis and re.fullmatch(r'\d{2}', raw):
                raw = f'{axis}{raw}'
            k = raw.lower()
            if k not in seen:
                seen.add(k)
                found.append(raw)
    return found


def shopify_sizes(product: dict) -> list:
    options = product.get('options') or []
    size_idxs, names = [], {}
    for i, opt in enumerate(options, 1):
        if not isinstance(opt, dict):
            continue
        name = opt.get('name') or ''
        if is_size_option(name):
            size_idxs.append(i)
            names[i] = name
    variants = product.get('variants') or []
    if size_idxs:
        found = _values_from_variants(variants, size_idxs, names)
        if found:
            return found
        # no usable variants: fall back to option.values (availability unknown)
        out = []
        for i in size_idxs:
            opt = options[i - 1] if i - 1 < len(options) else {}
            region = _region_from_name(names.get(i, ''))
            for val in (opt.get('values') or []):
                raw = _clean_val(val)
                if not raw:
                    continue
                if region and not re.match(rf'^{region}\b', raw, I):
                    raw = f'{region} {raw}'
                out.append(raw)
        return _uniq(out)
    return []


def _term_name(t) -> str:
    if isinstance(t, dict):
        return _clean_val(t.get('name') or t.get('label') or t.get('title') or t.get('option'))
    return _clean_val(t)


def woo_sizes(product: dict) -> list:
    out = []
    for a in product.get('attributes') or []:
        if not isinstance(a, dict):
            continue
        name = a.get('name') or a.get('taxonomy') or a.get('slug') or ''
        if not is_size_option(name):
            continue
        region = _region_from_name(name)
        terms = a.get('terms') or a.get('options') or a.get('values') or []
        for t in terms:
            raw = _term_name(t)
            if not raw:
                continue
            if region and not re.match(rf'^{region}\b', raw, I):
                raw = f'{region} {raw}'
            out.append(raw)
    # some payloads nest variations with attribute values + stock
    variations = product.get('variations') or []
    if variations and isinstance(variations, list) and variations and isinstance(variations[0], dict):
        any_avail = any('available' in v or 'is_in_stock' in v for v in variations if isinstance(v, dict))
        vout = []
        for v in variations:
            if not isinstance(v, dict):
                continue
            instock = v.get('available')
            if instock is None and 'is_in_stock' in v:
                instock = bool(v.get('is_in_stock'))
            if any_avail and instock is False:
                continue
            attrs = v.get('attributes') or v.get('options') or []
            if isinstance(attrs, dict):
                attrs = [{'name': k, 'option': val} for k, val in attrs.items()]
            for a in attrs:
                if not isinstance(a, dict):
                    continue
                name = a.get('name') or a.get('taxonomy') or a.get('slug') or a.get('attribute') or ''
                if not is_size_option(name):
                    continue
                raw = _clean_val(a.get('option') or a.get('value') or a.get('name'))
                if not raw:
                    continue
                region = _region_from_name(name)
                if region and not re.match(rf'^{region}\b', raw, I):
                    raw = f'{region} {raw}'
                vout.append(raw)
        if vout:
            return _uniq(vout)
    return _uniq(out)


def generic_sizes(product: dict) -> list:
    """Best-effort for other platforms' structured payloads (BigCommerce, etc.)."""
    if not isinstance(product, dict):
        return []
    # Shopify-shaped
    if product.get('options') and (product.get('variants') or product.get('handle')):
        s = shopify_sizes(product)
        if s:
            return s
    # Woo-shaped
    if product.get('attributes'):
        s = woo_sizes(product)
        if s:
            return s
    # BigCommerce storefront: variants[].option_values[].label + option.display_name
    out = []
    variants = product.get('variants') or product.get('variantsEdges') or []
    if isinstance(variants, dict):
        variants = variants.get('edges') or variants.get('data') or []
    any_avail = False
    rows = []
    for v in variants or []:
        if isinstance(v, dict) and 'node' in v:
            v = v['node']
        if not isinstance(v, dict):
            continue
        avail = v.get('available')
        if avail is None:
            avail = v.get('available_for_sale')
        if avail is not None:
            any_avail = True
        rows.append((v, avail))
    for v, avail in rows:
        if any_avail and avail is False:
            continue
        ovs = v.get('option_values') or v.get('optionValues') or v.get('selectedOptions') or []
        for ov in ovs:
            if not isinstance(ov, dict):
                continue
            name = (ov.get('option') or {}).get('display_name') if isinstance(ov.get('option'), dict) else (
                ov.get('option_display_name') or ov.get('name') or ov.get('display_name') or ''
            )
            if not is_size_option(name):
                continue
            raw = _clean_val(ov.get('label') or ov.get('value') or ov.get('name'))
            if not raw:
                continue
            region = _region_from_name(name)
            if region and not re.match(rf'^{region}\b', raw, I):
                raw = f'{region} {raw}'
            out.append(raw)
    if out:
        return _uniq(out)
    # Option.values only (GraphQL productOptions, REST options, no variant payload)
    for raw in _option_list_sizes(product):
        out.append(raw)
    return _uniq(out)


def _option_entries(product: dict):
    """Yield (name, values) from Shopify, REST, or BigCommerce GraphQL option lists."""
    opts = product.get('options') or product.get('productOptions') or []
    if isinstance(opts, dict):
        opts = opts.get('edges') or opts.get('data') or []
    for opt in opts or []:
        if isinstance(opt, dict) and 'node' in opt:
            opt = opt['node']
        if not isinstance(opt, dict):
            continue
        name = opt.get('name') or opt.get('display_name') or opt.get('displayName') or ''
        vals = opt.get('values') or opt.get('option_values') or opt.get('optionValues') or []
        if isinstance(vals, dict):
            raw_vals = []
            for ve in vals.get('edges') or vals.get('data') or []:
                vn = ve.get('node') if isinstance(ve, dict) else ve
                if isinstance(vn, dict):
                    raw_vals.append(vn.get('label') or vn.get('value') or vn.get('name') or '')
                elif isinstance(vn, str):
                    raw_vals.append(vn)
            vals = raw_vals
        elif isinstance(vals, list):
            norm = []
            for v in vals:
                if isinstance(v, dict):
                    norm.append(v.get('label') or v.get('value') or v.get('name') or '')
                else:
                    norm.append(v)
            vals = norm
        yield name, vals


def _option_list_sizes(product: dict) -> list:
    out = []
    for name, vals in _option_entries(product):
        if not is_size_option(name):
            continue
        region = _region_from_name(name)
        for val in vals or []:
            raw = _clean_val(val)
            if not raw:
                continue
            if region and not re.match(rf'^{region}\b', raw, I):
                raw = f'{region} {raw}'
            out.append(raw)
    return _uniq(out)


def bigcommerce_sizes(product: dict) -> list:
    """Sizes stated on a BigCommerce Storefront GraphQL or REST product."""
    if not isinstance(product, dict):
        return []
    found = generic_sizes(product)
    if found:
        return found
    return _option_list_sizes(product)


def attach_sizes(row, sizes):
    """Append optional field 9 when sizes were stated. Leave shorter rows alone."""
    sizes = _uniq(sizes or [])
    if not sizes:
        return row
    row = list(row)
    if len(row) < 9:
        row.extend([''] * (9 - len(row)))
    if len(row) == 9:
        row.append(sizes)
    else:
        row[9] = sizes
    return row


def item_sizes(item) -> list:
    if isinstance(item, list) and len(item) > 9 and isinstance(item[9], (list, tuple)):
        return [str(x) for x in item[9] if x]
    return []


def _letter(v: str):
    key = re.sub(r'\s+', ' ', (v or '').strip().lower().replace('_', ' ').replace('-', ' '))
    if key in LETTER_MAP:
        return LETTER_MAP[key]
    m = LETTER_IN.search(v or '')
    if m:
        g = (m.group(1) or m.group(2) or '').lower()
        g = re.sub(r'\s+', ' ', g.replace('-', ' '))
        return LETTER_MAP.get(g)
    return None



REGION_IN = re.compile(
    r'\b(ITALY|ITA|IT|EUROPEAN|EUROPE|EUR|EU|USA|US|UK)\s*[:\-]?\s*(\d{1,2}(?:[.,]\d{1,2})?)',
    I,
)
REGION_SUFFIX = re.compile(
    r'(?<![A-Za-z])(\d{1,2}(?:[.,]\d{1,2})?)\s*(ITALY|ITA|IT|EUROPEAN|EUROPE|EUR|EU|USA|US|UK)\b',
    I,
)


def _region_label(raw: str) -> str:
    n = (raw or '').strip().upper()
    if n in ('EU', 'EUR', 'EUROPE', 'EUROPEAN'):
        return 'EU'
    if n in ('IT', 'ITA', 'ITALY'):
        return 'IT'
    if n in ('US', 'USA'):
        return 'US'
    if n == 'UK':
        return 'UK'
    return n


def classify_size(raw: str, context: str = 'clothing') -> list:
    """Return a list of (facet_key, value) pairs stated by `raw`. Never guesses a region."""
    s = _clean_val(raw)
    if not s:
        return []
    if ONE_RX.match(s) or s.lower() in ('osfa',):
        return [('size', 'One size')]
    # waist/length first when the whole value is a waist (32/34, W32/L34)
    m = WAIST.match(s) or WAIST2.match(s)
    if m and context != 'shoes':
        w = m.group(1)
        ln = m.group(2)
        if 24 <= int(w) <= 50:
            lab = f'W{w}' + (f'/L{ln}' if ln else '')
            return [('waist', lab)]

    out, seen = [], set()

    def add(k, v):
        t = (k, v)
        if t not in seen:
            seen.add(t)
            out.append(t)

    def fmt_num(n: str) -> str:
        n = n.replace(',', '.')
        if n.endswith('.0') and n.count('.') == 1:
            n = n[:-2]
        return n

    def in_range(n: str, lo, hi) -> bool:
        try:
            return lo <= float(n.replace(',', '.')) <= hi
        except ValueError:
            return False

    # Labeled systems anywhere in the string ("US 7 - EU 40 - UK 6 (in the sole)",
    # "IT 42 - EU 42", "EU 50 - US 40 - M"). Never invent a system for a bare number here.
    jewelry_mm = bool(re.search(r'\d\s*mm\b', s, I))
    for m in REGION_IN.finditer(s):
        lab = _region_label(m.group(1))
        num = fmt_num(m.group(2))
        if jewelry_mm and lab in ('US', 'UK'):
            continue
        if context == 'shoes':
            if lab in ('EU', 'IT') and in_range(num, 34, 52):
                add('shoe_eu', num)
            elif lab == 'US' and in_range(num, 1, 16):
                add('shoe_us', num)
            elif lab == 'UK' and in_range(num, 1, 16):
                add('shoe_uk', num)
        else:
            if lab in ('EU', 'IT') and in_range(num, 24, 60):
                add('size_num', num)
            elif lab in ('US', 'UK') and in_range(num, 1, 60):
                add('size_num', f'{lab} {num}')

    # "42 EU" / "9 US" suffix (skip ring-size "9 US (19mm)")
    if not jewelry_mm:
        for m in REGION_SUFFIX.finditer(s):
            num, lab = fmt_num(m.group(1)), _region_label(m.group(2))
            if context == 'shoes':
                if lab in ('EU', 'IT') and in_range(num, 34, 52):
                    add('shoe_eu', num)
                elif lab == 'US' and in_range(num, 1, 16):
                    add('shoe_us', num)
                elif lab == 'UK' and in_range(num, 1, 16):
                    add('shoe_uk', num)
            else:
                if lab in ('EU', 'IT') and in_range(num, 24, 60):
                    add('size_num', num)
                elif lab in ('US', 'UK') and in_range(num, 1, 60):
                    add('size_num', f'{lab} {num}')

    # Clothing: when the shop states an EU/IT number, keep only that one; a US/UK number in the
    # same label is the same garment in another system and would split the facet.
    if context != 'shoes' and any(k == 'size_num' and not v.startswith(('US ', 'UK ')) for k, v in out):
        out = [(k, v) for k, v in out if not (k == 'size_num' and v.startswith(('US ', 'UK ')))]
        seen = set(out)

    lt = _letter(s)
    if lt:
        add('size', lt)

    if out:
        return out

    # Bare number with no system label: clothing 24–60 is a stated numeric size;
    # shoes 34–52 is unambiguously EU. 1–16 on shoes is left unassigned (never guess US vs UK).
    m = BARE_NUM.match(s)
    if m:
        n = fmt_num(m.group(1))
        num = float(n)
        if context == 'shoes':
            if 34 <= num <= 52:
                add('shoe_eu', n)
        else:
            if 24 <= num <= 60:
                add('size_num', n)
        return out
    return out


def bucket_sizes(raws, context: str = 'clothing') -> dict:
    """Group option size values into facet buckets."""
    bags = {'size': [], 'size_num': [], 'shoe_eu': [], 'shoe_uk': [], 'shoe_us': [], 'waist': []}
    for raw in raws or []:
        for k, v in classify_size(raw, context):
            bags.setdefault(k, []).append(v)
    return {k: _uniq(v) for k, v in bags.items() if v}


_GLUED_HALF_RX = re.compile(r'^\s*(uk|us|usa|eu|eur)\s*[-:]?\s*(\d{1,2})5\s*$', I)


def normalize_glued_half(raw, siblings=()):
    """'uk55' / 'uk105' written without the decimal point -> 'uk5.5' / 'uk10.5', only when the evidence is clear:
    the value as a whole number is outside the shoe range for that system (UK/US 1-16), or the same product also
    lists the whole size it halves ('uk5' next to 'uk55'). 'UK15' stays 15."""
    s = str(raw)
    m = _GLUED_HALF_RX.match(s)
    if not m:
        return raw
    sysk, whole = m.group(1).lower(), m.group(2)
    n = int(whole + '5')
    hi = 52 if sysk in ('eu', 'eur') else 16
    lo = 34 if sysk in ('eu', 'eur') else 1
    if n > hi or n < lo:
        return f'{sysk}{whole}.5'
    sib = {str(o).strip().lower().replace(' ', '') for o in (siblings or [])}
    if f'{sysk}{whole}' in sib and f'{sysk}{whole}.5' not in sib:
        return f'{sysk}{whole}.5'
    return raw
