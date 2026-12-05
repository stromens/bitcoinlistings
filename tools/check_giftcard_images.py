#!/usr/bin/env python3
"""HEAD/GET unique gift-card image URLs and record which ones actually return an image."""
from __future__ import annotations

import _paths  # noqa: E402
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(_paths.ROOT_S)
sys.path.insert(0, str(ROOT / 'tools'))
import crawl_giftcards as cg  # noqa: E402

CACHE = ROOT / 'data' / 'giftcards-cache' / 'image-status.json'
INDEX = ROOT / 'app' / 'data' / 'giftcards' / 'index.json'
WORKERS = 8
TIMEOUT = 12


def now():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def load_cache():
    if CACHE.exists():
        try:
            return json.loads(CACHE.read_text())
        except Exception:
            pass
    return {}


def save_cache(c):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(c, ensure_ascii=False, separators=(',', ':')))
    tmp.replace(CACHE)


def is_fresh(rec, max_age=7 * 86400):
    ts = rec.get('checkedAt') or ''
    try:
        dt = datetime.strptime(ts, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - dt).total_seconds() < max_age
    except Exception:
        return False


def probe(url: str) -> dict:
    sess = cg.session()
    try:
        r = sess.get(
            url, timeout=TIMEOUT, allow_redirects=True,
            impersonate=os.environ.get('IMP', 'chrome'), max_redirects=5,
            headers={'Range': 'bytes=0-16383'},
        )
        code = getattr(r, 'status_code', 0)
        ctype = (r.headers.get('content-type') or '').split(';')[0].strip().lower()
        body = r.content or b''
        is_img = ctype.startswith('image/') or body.startswith(b'\x89PNG') or body.startswith(b'\xff\xd8\xff') or body.startswith(b"GIF8") or (len(body) >= 12 and body.startswith(b"RIFF") and body[8:12] == b"WEBP")
        ok = code in (200, 206) and is_img and not ctype.startswith('text/html')
        return {'ok': bool(ok), 'status': code, 'type': ctype, 'bytes': len(body), 'checkedAt': now()}
    except Exception as e:
        return {'ok': False, 'status': 0, 'type': '', 'bytes': 0, 'error': type(e).__name__, 'checkedAt': now()}


def index_urls():
    rows = json.loads(INDEX.read_text())
    urls = []
    seen = set()
    for r in rows:
        for u in (r.get('images') or ([r.get('image')] if r.get('image') else [])):
            if u and u not in seen and not u.startswith('/'):
                seen.add(u)
                urls.append(u)
    return rows, urls


def fallback_count(rows, status):
    """A tile falls back when it has no image URL that we have confirmed as ok."""
    n = 0
    unknown = 0
    for r in rows:
        cands = r.get('images') or ([r['image']] if r.get('image') else [])
        cands = [u for u in cands if u]
        if not cands:
            n += 1
            continue
        oks = [u for u in cands if status.get(u, {}).get('ok')]
        pending = [u for u in cands if u not in status]
        if oks:
            continue
        if pending:
            unknown += 1
        else:
            n += 1
    return n, unknown


def main():
    rows, urls = index_urls()
    cache = load_cache()
    todo = [u for u in urls if u not in cache or not is_fresh(cache[u])]
    print(f'image check: {len(urls)} unique index URLs, {len(todo)} to probe, {len(rows)} tiles', flush=True)
    done = ok = fail = 0
    def one(u):
        return u, probe(u)

    if todo:
        with ThreadPoolExecutor(max_workers=WORKERS) as ex:
            futs = [ex.submit(one, u) for u in todo]
            for fut in as_completed(futs):
                u, rec = fut.result()
                cache[u] = rec
                done += 1
                if rec.get('ok'):
                    ok += 1
                else:
                    fail += 1
                if done % 500 == 0 or done == len(todo):
                    save_cache(cache)
                    print(f'  probed {done}/{len(todo)} ok={ok} fail={fail}', flush=True)
        save_cache(cache)
    fb, unk = fallback_count(rows, cache)
    print(f'fallback tiles (confirmed dead or missing image): {fb}; still unchecked: {unk}; unique urls ok={sum(1 for v in cache.values() if v.get("ok"))} fail={sum(1 for v in cache.values() if not v.get("ok"))}', flush=True)
    summary = {
        'checkedAt': now(),
        'indexRows': len(rows),
        'uniqueUrls': len(urls),
        'fallbackTiles': fb,
        'unchecked': unk,
        'okUrls': sum(1 for u in urls if cache.get(u, {}).get('ok')),
        'failUrls': sum(1 for u in urls if u in cache and not cache[u].get('ok')),
    }
    (ROOT / 'logs' / 'giftcard-image-check.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
