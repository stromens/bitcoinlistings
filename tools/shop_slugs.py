#!/usr/bin/env python3
"""Assign a stable, unique, lowercase ASCII slug to every shop.

Run with no AI and no paid APIs. Once a shop is given a slug it is kept,
even if the shop is later renamed, unless a policy fix is applied (a '+'
that was stripped, a single generic word, or an empty/very short slug).
In that case the old slug is reserved and 301s to the new one forever.
New shops are assigned on each run (the pipeline calls this after build_index.py).

  tools/shop_slugs.py              write slug map + redirect map
  tools/shop_slugs.py --dry-run    print what would change, write nothing
  tools/shop_slugs.py --self-test  run slug-algorithm checks and exit

Slug rules: from the display name, transliterated to ASCII, '+' → 'plus',
'&' → 'and'. On a name collision, or if the name slug is generic or too
short, fall back to the registrable domain (lexir-com). If that is also
taken, append a short stable suffix from the shop id.
"""
from __future__ import annotations
import _paths  # noqa: E402
import argparse, json, re, sys, unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import dedupe_guard
except Exception:  # guard missing: behave as before
    dedupe_guard = None

ROOT = Path(_paths.ROOT_S)
DATA = ROOT / 'data'
APP_DATA = ROOT / 'app' / 'data'
STORE = DATA / 'shop_slugs.json'          # operator copy (slugs + redirects + collision log)
APP_STORE = APP_DATA / 'shop-slugs.json'  # id → slug map shipped with the site
APP_REDIRECTS = APP_DATA / 'shop-slug-redirects.json'  # old slug → current slug

RESERVED = {
    '', 'shop', 'shops', 'all', 'new', 'www', 'api', 'admin', 'search',
    'index', 'feed', 'sitemap', 'robots', 'favicon', 'assets',
}

# Exact slugs that are too generic to be a shop URL on their own.
GENERIC_SLUGS = {
    'bitcoin', 'shop', 'store', 'coffee', 'merch', 'hat', 'hats', 'crypto',
    'official', 'home', 'buy', 'market', 'boutique', 'apparel', 'clothing',
    'goods', 'products', 'item', 'items', 'plus', 'cafe', 'gift', 'gifts',
    'food', 'drink', 'wine', 'beer', 'tea', 'art', 'book', 'books', 'card',
    'cards', 'roastery',
}
MIN_SLUG_LEN = 3

# Multi-label public suffixes and shop platforms so "foo.myshopify.com"
# becomes foo-myshopify-com, not myshopify-com.
MULTI_SUFFIX = (
    'co.uk', 'org.uk', 'me.uk', 'ac.uk', 'gov.uk',
    'com.au', 'net.au', 'org.au', 'co.nz', 'co.za', 'co.jp', 'co.in',
    'co.kr', 'com.br', 'com.mx', 'com.ar', 'com.tr', 'com.tw', 'com.sg',
    'com.hk', 'com.cn', 'co.id', 'co.il', 'co.th',
    'myshopify.com', 'github.io', 'netlify.app', 'webflow.io',
    'wixsite.com', 'wordpress.com', 'blogspot.com', 'herokuapp.com',
    'vercel.app', 'azurewebsites.net',
)

# Letters that NFKD does not fold to ASCII on its own.
LATIN_MAP = str.maketrans({
    'ø': 'o', 'Ø': 'o', 'æ': 'ae', 'Æ': 'ae', 'œ': 'oe', 'Œ': 'oe',
    'ß': 'ss', 'ł': 'l', 'Ł': 'l', 'đ': 'd', 'Đ': 'd', 'ð': 'd', 'Ð': 'd',
    'þ': 'th', 'Þ': 'th', 'ı': 'i', 'İ': 'i', 'ø': 'o',
})


def fold_ascii(s: str) -> str:
    s = s.translate(LATIN_MAP)
    s = unicodedata.normalize('NFKD', s)
    return ''.join(c for c in s if not unicodedata.combining(c))


def slugify(text: str, max_len: int = 80) -> str:
    """Lowercase ASCII slug from a display name or domain label.

    '+' becomes 'plus' (bitcoin++ → bitcoin-plus-plus, Park+Finch → park-plus-finch).
    '&' becomes 'and' (Heart & Soil → heart-and-soil).
    """
    s = fold_ascii((text or '').strip())
    s = re.sub(r'&', ' and ', s)
    s = s.replace('+', ' plus ')
    s = s.lower()
    s = re.sub(r"['’`]", '', s)
    s = re.sub(r'[^a-z0-9]+', '-', s)
    s = re.sub(r'-{2,}', '-', s).strip('-')
    if len(s) > max_len:
        s = s[:max_len].rstrip('-')
    return s


def slug_is_weak(s: str) -> bool:
    """True if the slug is empty, reserved, a single generic word, or very short."""
    if not s or s in RESERVED or s in GENERIC_SLUGS:
        return True
    return len(s) < MIN_SLUG_LEN


def name_slug(name: str) -> str:
    return slugify(name)


def hostname(url: str) -> str:
    if not url:
        return ''
    raw = url.strip()
    if not re.match(r'^[a-z][a-z0-9+.-]*://', raw, re.I):
        raw = 'https://' + raw
    try:
        host = (urlparse(raw).hostname or '').lower()
    except Exception:
        return ''
    if host.startswith('www.'):
        host = host[4:]
    return host


def registrable_slug(url: str) -> str:
    """lexir.com → lexir-com; shop.lexir.de → lexir-de; foo.myshopify.com → foo-myshopify-com."""
    host = hostname(url)
    if not host:
        return ''
    for suf in MULTI_SUFFIX:
        if host == suf:
            return slugify(suf.replace('.', '-'))
        if host.endswith('.' + suf):
            label = host[: -(len(suf) + 1)].rsplit('.', 1)[-1]
            return slugify(f'{label}-{suf.replace(".", "-")}')
    parts = host.split('.')
    if len(parts) >= 2:
        return slugify(f'{parts[-2]}-{parts[-1]}')
    return slugify(host)


def domain_label(url: str) -> str:
    """Registrable name without the TLD, e.g. shop.lexir.com → lexir."""
    host = hostname(url)
    if not host:
        return ''
    for suf in MULTI_SUFFIX:
        if host.endswith('.' + suf) and host != suf:
            return slugify(host[: -(len(suf) + 1)].rsplit('.', 1)[-1])
    parts = host.split('.')
    if len(parts) >= 2:
        return slugify(parts[-2])
    return slugify(host)


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def load_existing() -> dict[str, str]:
    """id → slug, preferring the operator store, falling back to the app copy."""
    slugs: dict[str, str] = {}
    for path, key in ((STORE, 'slugs'), (APP_STORE, None)):
        data = load_json(path, {})
        if not isinstance(data, dict):
            continue
        src = data.get(key) if key and isinstance(data.get(key), dict) else data
        if isinstance(src, dict):
            for i, s in src.items():
                if isinstance(i, str) and isinstance(s, str) and i and s and i not in slugs:
                    slugs[i] = s
    return slugs


def load_redirects() -> dict[str, str]:
    """old slug → current slug. Prefer the operator store, then the app copy."""
    redirects: dict[str, str] = {}
    for path, key in ((STORE, 'redirects'), (APP_REDIRECTS, None)):
        data = load_json(path, {})
        if not isinstance(data, dict):
            continue
        src = data.get(key) if key and isinstance(data.get(key), dict) else data
        if isinstance(src, dict):
            for old, new in src.items():
                if isinstance(old, str) and isinstance(new, str) and old and new and old not in redirects:
                    redirects[old] = new
    return redirects


def flatten_redirects(redirects: dict[str, str], slugs: dict[str, str]) -> dict[str, str]:
    """Point every old slug at the shop's current slug, and drop no-op / cyclic entries."""
    current = {s for s in slugs.values() if s}
    out: dict[str, str] = {}
    for old in list(redirects):
        cur = old
        seen = set()
        while cur in redirects and cur not in seen:
            seen.add(cur)
            cur = redirects[cur]
        # If the chain lands on a live slug, keep it. Also map through id→slug if needed.
        if cur in current and cur != old:
            out[old] = cur
    return {k: out[k] for k in sorted(out)}


def excluded_ids() -> set[str]:
    out: set[str] = set()
    for name in ('excluded_ids.json', 'excluded_unconfirmed_ids.json'):
        data = load_json(DATA / name, [])
        if isinstance(data, list):
            out.update(str(x) for x in data)
        elif isinstance(data, dict):
            for v in data.values():
                if isinstance(v, list):
                    out.update(str(x) for x in v)
    return out


def _biz_list(data) -> list[dict]:
    if isinstance(data, dict):
        for k in ('businesses', 'docs', 'listings', 'shops'):
            if isinstance(data.get(k), list):
                return data[k]
    if isinstance(data, list):
        return data
    return []


def collect_shops() -> list[dict]:
    """Live shops from the search index, plus approved listings not yet indexed."""
    by_id: dict[str, dict] = {}
    hidden = excluded_ids()
    if dedupe_guard is not None:
        try:
            hidden |= set(dedupe_guard.blocked(dedupe_guard.live_rows()))  # merged duplicates are not shops
        except Exception:
            pass

    def add(row: dict, source: str, allow_hidden: bool = False) -> None:
        if not isinstance(row, dict):
            return
        i = str(row.get('id') or '').strip()
        name = (row.get('name') or '').strip()
        if not i or not name:
            return
        if i in hidden and not allow_hidden:
            return
        status = (row.get('status') or 'approved').lower()
        if status and status != 'approved':
            return
        website = row.get('website') or row.get('base') or ''
        rec = {
            'id': i,
            'name': name,
            'website': website,
            'createdAt': row.get('createdAt') or '',
            'source': source,
        }
        # Prefer the search-index row (what's actually on the site).
        if i not in by_id or source == 'index':
            by_id[i] = rec

    idx = load_json(APP_DATA / 'search-index.json', {})
    for row in _biz_list(idx if not isinstance(idx, dict) else idx):
        add(row, 'index')
    # dict with docs
    if isinstance(idx, dict):
        for row in idx.get('docs') or []:
            add(row, 'index')

    extra = load_json(DATA / 'extra_confirmed_listings.json', {})
    for row in _biz_list(extra):
        add(row, 'extra')

    snap = load_json(DATA / 'listings_snapshot.json', {})
    for row in _biz_list(snap):
        add(row, 'snapshot')

    return list(by_id.values())


def name_priority(shop: dict, nslug: str) -> tuple:
    """Higher score first, then older createdAt, then id. .com matching the name wins."""
    url = shop.get('website') or ''
    label = domain_label(url)
    host = hostname(url)
    score = 0
    compact = lambda s: (s or '').replace('-', '')
    if label and (label == nslug or compact(label) == compact(nslug)):
        score += 100
        if host == f'{label}.com' or host.endswith(f'.{label}.com') and host.count('.') == 2:
            # apex or www already stripped; shop.lexir.com has 2 dots after? shop.lexir.com → host shop.lexir.com, 2 dots
            pass
        if host.endswith('.com'):
            score += 20
        # Prefer the apex (lexir.com) over shop.lexir.com? Both are fine; fewer labels wins.
        score += max(0, 5 - host.count('.'))
    created = shop.get('createdAt') or '9999-99-99'
    return (-score, created, shop['id'])


def unique_fallback(base: str, shop_id: str, taken: set[str]) -> str:
    tail = re.sub(r'[^a-z0-9]', '', shop_id.lower())[-6:] or 'shop'
    stem = base if base and not slug_is_weak(base) else 'shop'
    cand = f'{stem}-{tail}'
    n = 2
    while cand in taken or slug_is_weak(cand):
        cand = f'{stem}-{tail}{n}'
        n += 1
    return cand


def assign(shops: list[dict], existing: dict[str, str], reserved: set[str] | None = None) -> tuple[dict[str, str], list[dict], list[dict]]:
    """Return (id→slug, newly assigned rows, collision rows for this run)."""
    slugs = dict(existing)
    taken = set(slugs.values())
    # Never let a slug equal any shop id (old or new), or a retired slug.
    taken.update(s['id'] for s in shops)
    taken.update(existing.keys())
    taken.update(RESERVED)
    taken.update(GENERIC_SLUGS)
    taken.update(reserved or ())  # retired / merged slugs that redirect elsewhere
    new_rows: list[dict] = []
    collisions: list[dict] = []

    pending = [s for s in shops if s['id'] not in slugs]
    groups: dict[str, list[dict]] = defaultdict(list)
    no_name: list[dict] = []
    for s in pending:
        ns = name_slug(s['name'])
        if ns and not slug_is_weak(ns):
            groups[ns].append(s)
        else:
            no_name.append(s)

    leftovers: list[dict] = []
    for ns, group in groups.items():
        group.sort(key=lambda s: name_priority(s, ns))
        if ns not in taken and not slug_is_weak(ns):
            winner = group[0]
            slugs[winner['id']] = ns
            taken.add(ns)
            new_rows.append({'id': winner['id'], 'name': winner['name'], 'slug': ns, 'via': 'name'})
            leftovers.extend(group[1:])
            for other in group[1:]:
                collisions.append({
                    'id': other['id'],
                    'name': other['name'],
                    'wanted': ns,
                    'takenBy': winner['id'],
                    'website': other.get('website') or '',
                })
        else:
            leftovers.extend(group)

    leftovers.extend(no_name)
    leftovers.sort(key=lambda s: (s.get('createdAt') or '9999', s['id']))
    for s in leftovers:
        if s['id'] in slugs:
            continue
        dslug = registrable_slug(s.get('website') or '')
        if dslug and dslug not in taken and not slug_is_weak(dslug):
            slugs[s['id']] = dslug
            taken.add(dslug)
            new_rows.append({'id': s['id'], 'name': s['name'], 'slug': dslug, 'via': 'domain'})
        else:
            base = dslug or name_slug(s['name']) or 'shop'
            cand = unique_fallback(base, s['id'], taken)
            slugs[s['id']] = cand
            taken.add(cand)
            new_rows.append({'id': s['id'], 'name': s['name'], 'slug': cand, 'via': 'suffix'})
    return slugs, new_rows, collisions


def preferred_slug(shop: dict, taken: set[str], current: str | None = None) -> tuple[str, str]:
    """Pick a better slug for a shop that needs a policy fix. Returns (slug, via)."""
    ns = name_slug(shop.get('name') or '')
    if ns and not slug_is_weak(ns) and (ns not in taken or ns == current):
        return ns, 'name'
    dslug = registrable_slug(shop.get('website') or '')
    if dslug and not slug_is_weak(dslug) and (dslug not in taken or dslug == current):
        return dslug, 'domain'
    base = dslug or ns or 'shop'
    return unique_fallback(base, shop['id'], taken | ({current} if current else set())), 'suffix'


def needs_policy_fix(shop: dict, current: str) -> str | None:
    """Reason to retarget an existing slug, or None if it should stay."""
    name = shop.get('name') or ''
    if not current or slug_is_weak(current):
        return 'weak'
    if '+' in name and 'plus' not in current.split('-'):
        return 'plus'
    return None


def recheck_existing(
    shops: list[dict],
    slugs: dict[str, str],
    redirects: dict[str, str],
    taken: set[str],
) -> list[dict]:
    """Retarget weak or meaning-stripped slugs. Old slugs stay reserved and redirect."""
    by_id = {s['id']: s for s in shops}
    changes: list[dict] = []
    for sid, current in list(slugs.items()):
        shop = by_id.get(sid)
        if not shop:
            continue
        reason = needs_policy_fix(shop, current)
        if not reason:
            continue
        # Free the current slug for this shop only so preferred_slug can reuse it
        # if the new algorithm happens to keep it (shouldn't, given needs_policy_fix).
        taken_wo = set(taken)
        taken_wo.discard(current)
        new, via = preferred_slug(shop, taken_wo, current=None)
        if not new or new == current:
            continue
        if new in taken and new != current:
            new, via = unique_fallback(new, sid, taken)
        slugs[sid] = new
        taken.discard(current)
        taken.add(new)
        redirects[current] = new
        # Flatten: anything that already pointed at the old slug now points at the new one.
        for old, dest in list(redirects.items()):
            if dest == current:
                redirects[old] = new
        changes.append({
            'id': sid,
            'name': shop['name'],
            'from': current,
            'to': new,
            'via': via,
            'reason': reason,
        })
    return changes


def atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(text)
    tmp.replace(path)


def write_stores(slugs: dict[str, str], collisions: list[dict], new_rows: list[dict], redirects: dict[str, str], changes: list[dict]) -> None:
    ordered = {k: slugs[k] for k in sorted(slugs)}
    redirects = flatten_redirects(redirects, ordered)
    atomic_write(APP_STORE, json.dumps(ordered, ensure_ascii=False, indent=2) + '\n')
    atomic_write(APP_REDIRECTS, json.dumps(redirects, ensure_ascii=False, indent=2) + '\n')
    payload = {
        'rule': 'Stable shop URL slugs. Kept once assigned, except policy fixes (stripped +, generic or very short slugs), which 301 from the old slug forever. Assigned from the display name; collisions and weak names fall back to the domain.',
        'count': len(ordered),
        'slugs': ordered,
        'redirects': redirects,
        'collisions': [
            {**c, 'slug': slugs.get(c['id'], '')}
            for c in collisions
        ],
        'assignedThisRun': new_rows,
        'retargetedThisRun': changes,
    }
    atomic_write(STORE, json.dumps(payload, ensure_ascii=False, indent=2) + '\n')


def self_test() -> int:
    cases = {
        'Lexir': 'lexir',
        'Heart & Soil': 'heart-and-soil',
        'Heart & soil': 'heart-and-soil',
        'bitcoin++': 'bitcoin-plus-plus',
        'Cheval Doré': 'cheval-dore',
        'Øvre Lier Gård': 'ovre-lier-gard',
        'Cécile Hubené': 'cecile-hubene',
        'Park+Finch': 'park-plus-finch',
        'Ali+Oli': 'ali-plus-oli',
        'Metanoia&Co.': 'metanoia-and-co',
        'Yough!': 'yough',
        'Sovereign Filing Solutions (Make Freedom)': 'sovereign-filing-solutions-make-freedom',
        'Hájek Kaktusy': 'hajek-kaktusy',
        'Gîte de Montarouet': 'gite-de-montarouet',
        'Corner Ékszeráruház': 'corner-ekszeraruhaz',
        'Katova Včelnica': 'katova-vcelnica',
        'Mc Büro': 'mc-buro',
    }
    failed = 0
    for name, want in cases.items():
        got = name_slug(name)
        if got != want:
            print(f'FAIL name_slug({name!r}) = {got!r}, want {want!r}')
            failed += 1
    domain_cases = {
        'https://shop.lexir.com/': 'lexir-com',
        'https://shop.lexir.de/': 'lexir-de',
        'https://shop.lexir.be': 'lexir-be',
        'https://heartandsoil.co/': 'heartandsoil-co',
        'https://heartandsoilsupplements.com/': 'heartandsoilsupplements-com',
        'https://egmcigar.myshopify.com/': 'egmcigar-myshopify-com',
        'https://us.egmcigars.com/': 'egmcigars-com',
        'https://btcpp.dev/shop': 'btcpp-dev',
        'https://www.bitgild.com/': 'bitgild-com',
    }
    for url, want in domain_cases.items():
        got = registrable_slug(url)
        if got != want:
            print(f'FAIL registrable_slug({url!r}) = {got!r}, want {want!r}')
            failed += 1
    # Collision: three Lexirs, .com should get the name slug.
    shops = [
        {'id': 'id-be', 'name': 'Lexir', 'website': 'https://shop.lexir.be', 'createdAt': '2026-11-23T14:43:31.949Z'},
        {'id': 'id-de', 'name': 'Lexir', 'website': 'https://shop.lexir.de/', 'createdAt': '2026-11-23T14:43:32.255Z'},
        {'id': 'id-com', 'name': 'Lexir', 'website': 'https://shop.lexir.com/', 'createdAt': '2026-11-26T16:52:36.000Z'},
    ]
    slugs, new_rows, cols = assign(shops, {})
    if slugs.get('id-com') != 'lexir':
        print('FAIL lexir.com should get /shop/lexir, got', slugs)
        failed += 1
    if slugs.get('id-be') != 'lexir-be' or slugs.get('id-de') != 'lexir-de':
        print('FAIL lexir domain fallbacks, got', slugs)
        failed += 1
    # Stability: existing slug is never changed, even if a "better" shop appears later.
    slugs2, _, _ = assign(shops, {'id-be': 'lexir'})
    if slugs2.get('id-be') != 'lexir' or slugs2.get('id-com') == 'lexir':
        print('FAIL existing slug was changed', slugs2)
        failed += 1
    # Policy fix: bitcoin++ retargets from the generic "bitcoin" slug; old slug redirects.
    shops3 = [
        {'id': 'id-btcpp', 'name': 'bitcoin++', 'website': 'https://btcpp.dev/shop', 'createdAt': '2026-11-26T14:20:00.000Z'},
        {'id': 'id-park', 'name': 'Park+Finch', 'website': 'https://www.parkandfinch.com/', 'createdAt': '2025-01-01T00:00:00.000Z'},
        {'id': 'id-du', 'name': 'Du', 'website': 'https://www.getdu.ae/', 'createdAt': '2025-01-01T00:00:00.000Z'},
        {'id': 'id-coffee', 'name': 'Coffee', 'website': 'https://coffeeshop.example.com/', 'createdAt': '2025-01-01T00:00:00.000Z'},
    ]
    slugs3, new3, _ = assign(shops3, {})
    if slugs3.get('id-btcpp') != 'bitcoin-plus-plus':
        print('FAIL new bitcoin++ should be bitcoin-plus-plus, got', slugs3.get('id-btcpp'))
        failed += 1
    if slugs3.get('id-coffee') == 'coffee' or slug_is_weak(slugs3.get('id-coffee') or ''):
        print('FAIL a shop named Coffee should not get the generic slug, got', slugs3.get('id-coffee'))
        failed += 1
    existing = {'id-btcpp': 'bitcoin', 'id-park': 'park-finch', 'id-du': 'du'}
    taken = set(existing.values()) | {s['id'] for s in shops3}
    slugs4 = dict(existing)
    redirs: dict[str, str] = {}
    changes = recheck_existing(shops3, slugs4, redirs, taken)
    if slugs4.get('id-btcpp') != 'bitcoin-plus-plus' or redirs.get('bitcoin') != 'bitcoin-plus-plus':
        print('FAIL bitcoin++ retarget', slugs4, redirs, changes)
        failed += 1
    if slugs4.get('id-park') != 'park-plus-finch' or redirs.get('park-finch') != 'park-plus-finch':
        print('FAIL Park+Finch retarget', slugs4, redirs)
        failed += 1
    if slugs4.get('id-du') != 'getdu-ae' or redirs.get('du') != 'getdu-ae':
        print('FAIL Du short-slug retarget', slugs4, redirs)
        failed += 1
    # A fine slug is left alone.
    shops5 = [{'id': 'id-lex', 'name': 'Lexir', 'website': 'https://shop.lexir.com/', 'createdAt': '2026-01-01T00:00:00.000Z'}]
    slugs5 = {'id-lex': 'lexir'}
    ch5 = recheck_existing(shops5, slugs5, {}, set(slugs5.values()) | {'id-lex'})
    if slugs5.get('id-lex') != 'lexir' or ch5:
        print('FAIL lexir should stay', slugs5, ch5)
        failed += 1
    if failed:
        print(f'{failed} self-test failure(s)')
        return 1
    print('self-test ok')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--self-test', action='store_true')
    args = ap.parse_args()
    if args.self_test:
        return self_test()

    existing = load_existing()
    redirects = load_redirects()
    shops = collect_shops()
    taken = set(existing.values()) | set(existing) | set(redirects) | set(redirects.values())
    taken.update(s['id'] for s in shops)
    taken.update(RESERVED)
    taken.update(GENERIC_SLUGS)
    slugs = dict(existing)
    changes = recheck_existing(shops, slugs, redirects, taken)
    # Assign any shop that still has no slug (new listings).
    slugs, new_rows, collisions = assign(shops, slugs, set(redirects))
    # Merged duplicate shops: drop the duplicate's slug and 301 its old /shop/<slug> and /shop/<id> to the primary.
    merged = []
    if dedupe_guard is not None:
        try:
            for dup, prim in dedupe_guard.blocked(dedupe_guard.live_rows()).items():
                pslug = slugs.get(prim)
                dslug = existing.get(dup) or slugs.get(dup)
                if not pslug:
                    continue
                if dslug and dslug != pslug:
                    redirects[dslug] = pslug
                redirects[dup] = pslug
                slugs.pop(dup, None)
                merged.append((dup, dslug, prim, pslug))
        except Exception as e:  # noqa: BLE001
            print('dedupe redirects skipped:', e)
    for dup, dslug, prim, pslug in merged:
        print(f'  = merged duplicate {dslug} ({dup}) -> /shop/{pslug} ({prim})')
    # Keep slugs for shops no longer in the live set, so old URLs stay reserved.
    fallbacks = []
    for s in shops:
        ns = name_slug(s['name'])
        got = slugs.get(s['id'])
        if got and got != ns:
            fallbacks.append({'id': s['id'], 'name': s['name'], 'wanted': ns, 'slug': got, 'website': s.get('website') or ''})

    print(f'shops={len(shops)} slugs={len(slugs)} existing={len(existing)} new={len(new_rows)} retargeted={len(changes)} name_collisions={len(fallbacks)} redirects={len(redirects)}')
    for c in changes:
        print(f"  * {c['from']} → {c['to']}  {c['name']}  ({c['reason']}/{c['via']})  {c['id']}")
    for r in new_rows:
        print(f"  + {r['slug']}  {r['name']}  ({r['via']})  {r['id']}")
    if fallbacks:
        print('name collisions / fallback slugs:')
        for f in fallbacks:
            print(f"  {f['wanted']} → {f['slug']}  {f['name']}  {f['website']}  {f['id']}")

    if args.dry_run:
        return 0
    write_stores(slugs, fallbacks, new_rows, redirects, changes)
    print(f'wrote {STORE}, {APP_STORE} and {APP_REDIRECTS}')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:
        # Pipeline should still be able to deploy if slug assignment has a bug;
        # print the error and exit 1 so the operator log shows it.
        print(f'shop_slugs error: {type(e).__name__}: {e}', file=sys.stderr)
        sys.exit(1)
