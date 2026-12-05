#!/usr/bin/env python3
"""For sites our crawler couldn't read (dead/blocked/error/very thin JS pages), try a public reader proxy (r.jina.ai).
If the reader also fails or returns an error page, the site is marked dead."""
import _paths  # noqa: E402
import json, os, glob, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
B = (_paths.ROOT_S + '/crawl/digests')
DEADDIR = '/tmp/bls/dead1'

def jina(url):
    try:
        out = subprocess.run(['curl', '-s', '-m', '60', '-H', 'X-Return-Format: markdown', 'https://r.jina.ai/' + url], capture_output=True, text=True, timeout=70).stdout
    except Exception as e:
        return None, str(e)
    return out, None

def looks_dead(t):
    if not t or len(t) < 200: return True
    head = t[:1500].lower()
    return any(x in head for x in ['error 404', '404 not found', 'page not found', "this site can’t be reached", 'domain is for sale', 'account suspended', 'error 1016', 'error 522', 'error 521', 'origin is unreachable', 'target url returned error', 'just a moment...', 'attention required', 'access denied', 'parked', 'buy this domain', 'is for sale', 'website is under construction', 'coming soon', 'error 403', '403 forbidden', 'error 500', 'internal server error', 'web server is down', 'site not found', 'there is no site here', 'unable to connect', 'failed to fetch'])

def proc(path):
    c = json.load(open(path))
    url = c.get('final_url') or c['url']
    t, err = jina(url)
    if looks_dead(t):
        # try bare domain
        from urllib.parse import urlparse
        bare = 'https://' + urlparse(url).netloc + '/'
        if bare != url:
            t2, _ = jina(bare)
            if not looks_dead(t2): t = t2
    if looks_dead(t):
        c['reader'] = {'ok': False, 'sample': (t or err or '')[:300]}
        if c.get('status') != 'ok': c['status'] = 'dead'
    else:
        t = re.sub(r'!\[[^\]]*\]\([^)]*\)', '', t)       # drop images
        t = re.sub(r'\]\((https?://[^)]+)\)', ']', t)     # drop link urls
        t = re.sub(r'\n{2,}', '\n', t)
        c['reader'] = {'ok': True, 'text': t[:9000]}
        if c.get('status') != 'ok': c['status'] = 'ok'; c['via'] = 'reader'
    json.dump(c, open(path, 'w'), ensure_ascii=False)
    return c['url'], c['status'], c['reader']['ok']

if __name__ == '__main__':
    paths = []
    for f in glob.glob(B + '/*.json'):
        c = json.load(open(f))
        thin = c.get('status') == 'ok' and not c.get('shopify') and not c.get('woo') and len((c.get('home') or {}).get('text', '')) < 400
        if (c.get('status') != 'ok' or thin or c.get('blocked')) and 'reader' not in c: paths.append(f)
    print('todo', len(paths), flush=True)
    with ThreadPoolExecutor(4) as ex:
        for r in ex.map(proc, paths): print(*r, flush=True)
