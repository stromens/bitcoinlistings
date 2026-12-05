#!/usr/bin/env python3
"""Make compact per-listing review digests (for writing curated sells/tags) and auto product term lists."""
import _paths  # noqa: E402
import json, os, re, sys
B = _paths.ROOT_S
L = json.load(open(f'{B}/data/listings_snapshot.json'))['businesses']
GENERIC = re.compile(r'^(home|shop|shop all|all|all products|contact( us)?|about( us)?|faq|faqs|blog|news|cart|account|login|log in|sign in|register|search|menu|close|more|read more|learn more|view all|see all|add to cart|select options|sale|new|new arrivals|best sellers?|bestsellers|featured|gift cards?|frontpage|home page|privacy policy|terms.*|shipping.*|returns?.*|refund.*|my account|wishlist|checkout|skip to content|english|en|de|nl|fr|es|usd|eur|gbp|€|\$|follow us|instagram|facebook|twitter|x|youtube|tiktok|newsletter|subscribe|previous|next|back|open menu|toggle.*|main menu|footer|cookie.*|accept|decline|quick view|choose options|sold out|in stock|out of stock|regular price|sale price|unit price|price|from|item|items|products|collections|catalog|categories|store|webshop|winkel)$', re.I)

def clean_list(xs, n):
    out = []; seen = set()
    for x in xs:
        x = re.sub(r'\s+', ' ', str(x)).strip(' -|•·')
        if not x or len(x) < 2 or len(x) > 90 or GENERIC.match(x) or re.match(r'^[\d\W]+$', x): continue
        k = x.lower()
        if k in seen: continue
        seen.add(k); out.append(x)
        if len(out) >= n: break
    return out

def load(i):
    p = f'{B}/crawl/digests/{i}.json'
    return json.load(open(p)) if os.path.exists(p) else None

def auto_terms(c):
    """Product-ish phrases straight from the site (no invention)."""
    if not c or c.get('status') != 'ok': return []
    terms = []
    rd = c.get('reader') or {}
    if rd.get('ok'):
        for line in rd['text'].splitlines():
            line = line.strip()
            if line.startswith('#'): terms.append(line.lstrip('# '))
            elif line.startswith(('* [', '- [')) and len(line) < 70: terms.append(re.sub(r'[\[\]*-]', ' ', line))
    sp = c.get('shopify') or {}
    terms += sp.get('types', []) + sp.get('collections', []) + sp.get('products', [])[:250] + sp.get('vendors', [])[:30] + sp.get('tags', [])[:40]
    w = c.get('woo') or {}
    terms += w.get('categories', []) + w.get('products', [])[:200]
    h = c.get('home') or {}
    terms += [x.split(':', 1)[-1] for x in h.get('jsonld', [])]
    terms += h.get('h', []) + h.get('nav', [])
    for s in c.get('subpages', []): terms += s.get('h', [])[:20]
    sm = c.get('sitemap') or {}
    if sm.get('n_prod_like', 0) > 5: terms += sm.get('slugs', [])[:200]
    if h.get('keywords_meta'): terms += h['keywords_meta'].split(',')
    return clean_list(terms, 350)

def short(xs):
    out=[]
    for x in xs:
        x=x[:45]
        if x not in out and not re.search(r'[0-9a-f]{12,}|~mv2', x): out.append(x)
    return out

def digest(l, c):
    lines = [f"## {l['id']} | {l['name'].strip()} | {l['website']} | {l['category']} | {l['country']['name']} | LN={'Y' if l['lightningAccepted'] else 'N'}",
             f"desc: {(l.get('description') or '')[:250]}"]
    if not c: lines.append('CRAWL: missing'); return '\n'.join(lines)
    if c.get('status') != 'ok':
        lines.append(f"CRAWL: {c.get('status')} {c.get('error','')[:80]}"); return '\n'.join(lines)
    if c.get('manual'): lines.append(f"MANUAL(webfetch): {c['manual']}")
    rd = c.get('reader') or {}
    if rd.get('ok'):
        t = re.sub(r'\s+', ' ', rd['text'])
        lines.append(f"READER: {t[:600]}")
        if c.get('via'): return '\n'.join(lines)
    h = c.get('home') or {}
    fu = c.get('final_url', '')
    lines.append(f"site: {fu[:80]} plat={c.get('platform','')} lang={h.get('lang','')}{' BLOCKED' if c.get('blocked') else ''} | title: {h.get('title','')[:110]}")
    if h.get('meta'): lines.append(f"meta: {h['meta'][:200]}")
    sp = c.get('shopify') or {}; w = c.get('woo') or {}
    if sp:
        lines.append(f"shopify {sp.get('n_products')}p types: {'; '.join(short(clean_list(sp.get('types', []), 12)))}")
        lines.append(f"collections: {'; '.join(short(clean_list(sp.get('collections', []), 12)))}")
        lines.append(f"products: {'; '.join(short(clean_list(sp.get('products', []), 14)))}")
    if w:
        lines.append(f"woo cats: {'; '.join(short(clean_list(w.get('categories', []), 12)))}")
        lines.append(f"woo products: {'; '.join(short(clean_list(w.get('products', []), 12)))}")
    if not sp and not w:
        hs = clean_list(h.get('h', []) + [x for s in c.get('subpages', []) for x in s.get('h', [])], 12)
        lines.append(f"headings: {'; '.join(hs)}")
        lines.append(f"nav: {'; '.join(short(clean_list(h.get('nav', []), 12)))}")
        sm = c.get('sitemap') or {}
        if sm.get('slugs'): lines.append(f"sitemap({sm.get('n_urls')}/{sm.get('n_prod_like')}): {'; '.join(short(clean_list(sm.get('slugs', []), 12)))}")
        if len(' '.join(hs)) < 120: lines.append(f"text: {h.get('text','')[:350]}")
    return '\n'.join(lines)

if __name__ == '__main__':
    os.makedirs(f'{B}/crawl/review', exist_ok=True)
    out = []
    for l in L: out.append(digest(l, load(l['id'])))
    n = 40
    for k in range(0, len(out), n):
        open(f'{B}/crawl/review/batch_{k//n:02d}.txt', 'w').write('\n\n'.join(out[k:k+n]))
    print(len(out), 'digests in', (len(out)+n-1)//n, 'batches')
