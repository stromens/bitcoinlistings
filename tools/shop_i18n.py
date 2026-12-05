#!/usr/bin/env python3
"""One-off shop-text translation helper. NOT part of the pipeline; makes no network or AI calls.

The site shows shop `sells`, `description` and `shipsTo` in the visitor's language when
app/data/shop-i18n/<locale>.json holds a translation whose hash matches the CURRENT English
text (sha1(trimmed English)[:10], same as app/lib/i18n/shop-text.ts). Anything new or changed
falls back to English automatically, so hourly/full refreshes never need this tool.

Usage
  python3 tools/shop_i18n.py status
      coverage per locale (translated / total segments, stale entries).
  python3 tools/shop_i18n.py export sv [--fields sells,description] [--out FILE]
      write the segments that still need a Swedish translation as JSONL:
      {"id":..., "field":..., "en":...}
  python3 tools/shop_i18n.py import sv FILE
      merge a JSONL of {"id","field","text"} (text = translation of the CURRENT English).
      The hash is computed here from app/data/search-index.json.
  python3 tools/shop_i18n.py static sv FILE
      merge a JSON object {"categories": {en: tr}, "shipsTo": {en: tr}} (shared labels).
  python3 tools/shop_i18n.py prune
      drop entries for shops no longer in the index or whose English changed.

Translation itself is done by a person (or, if the maintainer explicitly approves spending, an
LLM run by hand) on the exported file. Rules: no added claims; keep names, numbers,
currencies, units and URLs exactly as in the English.
"""
import hashlib, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INDEX = os.path.join(ROOT, 'app', 'data', 'search-index.json')
OUT_DIR = os.path.join(ROOT, 'app', 'data', 'shop-i18n')
LOCALES = ['zh', 'hi', 'es', 'fr', 'ar', 'bn', 'pt', 'ru', 'ur', 'id', 'de', 'ja', 'pcm', 'sw',
           'mr', 'te', 'tr', 'ta', 'vi', 'ko', 'it', 'sv', 'nl', 'pl']
FIELDS = ('sells', 'description', 'shipsTo')


def h(s):
    return hashlib.sha1(s.strip().encode('utf-8')).hexdigest()[:10]


def docs():
    with open(INDEX) as f:
        return {d['id']: d for d in json.load(f)['docs']}


def path(loc):
    return os.path.join(OUT_DIR, f'{loc}.json')


def load(loc):
    try:
        with open(path(loc)) as f:
            return json.load(f)
    except FileNotFoundError:
        return {'shops': {}, 'shipsTo': {}, 'categories': {}}


def save(loc, data):
    os.makedirs(OUT_DIR, exist_ok=True)
    data.setdefault('shops', {}); data.setdefault('shipsTo', {}); data.setdefault('categories', {})
    data['shops'] = dict(sorted(data['shops'].items()))
    tmp = path(loc) + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, path(loc))


def segments(d, fields):
    for i, doc in d.items():
        for fl in fields:
            en = (doc.get(fl) or '').strip()
            if en:
                yield i, fl, en


def current(data, i, fl, en):
    row = data['shops'].get(i, {}).get(fl)
    if row and row[0] == h(en) and row[1]:
        return True
    return fl == 'shipsTo' and en in data.get('shipsTo', {})


def cmd_status():
    d = docs()
    for loc in LOCALES:
        data = load(loc)
        tot = done = 0
        for i, fl, en in segments(d, FIELDS):
            tot += 1; done += current(data, i, fl, en)
        shops = sum(1 for i in d if any(current(data, i, fl, (d[i].get(fl) or '').strip())
                                         for fl in ('sells', 'description') if d[i].get(fl)))
        print(f'{loc:4} segments {done}/{tot}  shops-with-text {shops}/{len(d)}  '
              f'categories {len(data.get("categories", {}))}  shipsTo-labels {len(data.get("shipsTo", {}))}')


def cmd_export(loc, fields, out):
    d, data = docs(), load(loc)
    n = 0
    with (open(out, 'w') if out else sys.stdout) as f:
        for i, fl, en in segments(d, fields):
            if not current(data, i, fl, en):
                f.write(json.dumps({'id': i, 'field': fl, 'en': en}, ensure_ascii=False) + '\n'); n += 1
    print(f'{n} segments to translate', file=sys.stderr)


def cmd_import(loc, fn):
    d, data = docs(), load(loc)
    n = skipped = 0
    for line in open(fn):
        if not line.strip():
            continue
        r = json.loads(line)
        doc = d.get(r['id'])
        en = ((doc or {}).get(r['field']) or '').strip()
        if not doc or not en or not (r.get('text') or '').strip():
            skipped += 1; continue
        if r.get('en') is not None and r['en'].strip() != en:
            skipped += 1; continue  # English changed since export
        data['shops'].setdefault(r['id'], {})[r['field']] = [h(en), r['text'].strip()]
        n += 1
    save(loc, data)
    print(f'{loc}: imported {n}, skipped {skipped}')


def cmd_static(loc, fn):
    data = load(loc)
    with open(fn) as f:
        s = json.load(f)
    for k in ('categories', 'shipsTo'):
        data.setdefault(k, {}).update(s.get(k, {}))
    save(loc, data)
    print(f'{loc}: categories {len(data["categories"])}, shipsTo {len(data["shipsTo"])}')


def cmd_prune():
    d = docs()
    for loc in LOCALES:
        data = load(loc)
        before = sum(len(v) for v in data['shops'].values())
        for i in list(data['shops']):
            for fl in list(data['shops'][i]):
                en = ((d.get(i) or {}).get(fl) or '').strip()
                if not en or data['shops'][i][fl][0] != h(en):
                    del data['shops'][i][fl]
            if not data['shops'][i]:
                del data['shops'][i]
        after = sum(len(v) for v in data['shops'].values())
        if os.path.exists(path(loc)):
            save(loc, data)
        print(f'{loc}: {before} -> {after}')


def ensure_all():
    # The site imports every locale file statically (app/lib/i18n/shop-i18n-data.ts),
    # so each must exist; an empty file just means English everywhere.
    for loc in LOCALES:
        if not os.path.exists(path(loc)):
            save(loc, {})


if __name__ == '__main__':
    ensure_all()
    a = sys.argv[1:]
    if not a or a[0] in ('-h', '--help'):
        print(__doc__); sys.exit(0)
    if a[0] == 'status':
        cmd_status()
    elif a[0] == 'export':
        fields = FIELDS
        out = None
        if '--fields' in a:
            fields = tuple(a[a.index('--fields') + 1].split(','))
        if '--out' in a:
            out = a[a.index('--out') + 1]
        cmd_export(a[1], fields, out)
    elif a[0] == 'import':
        cmd_import(a[1], a[2])
    elif a[0] == 'static':
        cmd_static(a[1], a[2])
    elif a[0] == 'prune':
        cmd_prune()
    else:
        print(__doc__); sys.exit(2)
