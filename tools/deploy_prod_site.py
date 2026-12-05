#!/usr/bin/env python3
"""Deploy the same code + data as the staging project to the production Vercel project.
Plain HTTP, no AI. Token never printed.

Configure VERCEL_PROD_PROJECT (name), VERCEL_PROD_PROJECT_ID and VERCEL_TEAM_ID. Never touches DNS,
env vars or project settings. The tarball install step is set per deployment through a
vercel.json shipped inside the upload, not through projectSettings, so nothing is saved
on the project.

Usage:
  tools/deploy_prod_site.py --dry-run      # pack + resolve auth only
  tools/deploy_prod_site.py --preview      # build a preview deployment (no domains change)
  tools/deploy_prod_site.py --production   # build and promote to bitcoinlistings.org
Rollback: tools/deploy_prod_site.py --rollback dpl_xxx   (promote an earlier deployment)
Keep the id of the previous deployment so you can roll back.
"""
from __future__ import annotations
import argparse, hashlib, json, os, sys, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deploy_test_site as base  # reuse auth + packing (same file set as the test site)

PROJECT = os.environ.get('VERCEL_PROD_PROJECT', '')
PROJECT_ID = os.environ.get('VERCEL_PROD_PROJECT_ID', '')
TEAM = os.environ.get('VERCEL_TEAM_ID', '')
ROOT_DIR = os.environ.get('VERCEL_ROOT_DIRECTORY', 'app')   # project rootDirectory; files must sit under it
VERCEL_JSON = {
    'framework': 'nextjs',
    'installCommand': 'tar -xzf src.tgz && rm src.tgz && npm install --legacy-peer-deps',
    'buildCommand': '(npx tsx search-build/build-search-snapshot.ts || echo search snapshot skipped) && npx prisma generate && npx next build',
}

def api(method: str, path: str, token: str, body=None, raw: bytes | None = None, headers=None, timeout=120):
    h = {'Authorization': f'Bearer {token}'}
    h.update(headers or {})
    data = raw
    if body is not None:
        data = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
    sep = '&' if '?' in path else '?'
    req = Request(f'https://api.vercel.com{path}{sep}teamId={TEAM}', data=data, method=method, headers=h)
    try:
        with urlopen(req, timeout=timeout) as r:
            t = r.read().decode()
            return r.status, (json.loads(t) if t.strip() else {})
    except HTTPError as e:
        return e.code, {'error': e.read().decode()[:2000]}

def pack_tarball() -> Path:
    """Same file set as deploy_test_site.pack_tarball, own temp name (no clash with test deploys)."""
    import tarfile
    exclude = {'node_modules', '.next', 'scripts', '.git', 'tmp'}
    tmp = Path('/tmp/bls'); tmp.mkdir(parents=True, exist_ok=True)
    tgz = tmp / 'prod-src.tgz'
    if tgz.exists():
        tgz.unlink()
    with tarfile.open(tgz, 'w:gz') as tar:
        for p in sorted(base.APP.rglob('*')):
            if not p.is_file():
                continue
            rel = p.relative_to(base.APP)
            if any(part in exclude or part.startswith('.env') or part.startswith('.next-') for part in rel.parts):
                continue
            if rel.name == 'check_db.js' or rel.suffix == '.xlsx':
                continue
            tar.add(p, arcname=str(rel))
    return tgz

def wait_ready(token: str, dpl: str, limit_s: int = 1200) -> str:
    t0 = time.time(); state = ''
    while time.time() - t0 < limit_s:
        code, d = api('GET', f'/v13/deployments/{dpl}', token)
        state = d.get('readyState') or d.get('status') or f'http{code}'
        if state in ('READY', 'ERROR', 'CANCELED'):
            return state
        time.sleep(15)
    return state or 'TIMEOUT'

def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--dry-run', action='store_true')
    g.add_argument('--preview', action='store_true')
    g.add_argument('--production', action='store_true')
    g.add_argument('--rollback', metavar='DPL_ID')
    ap.add_argument('--no-wait', action='store_true')
    a = ap.parse_args()
    base.load_env_file()
    global PROJECT, PROJECT_ID, TEAM
    PROJECT = PROJECT or os.environ.get('VERCEL_PROD_PROJECT', '')
    PROJECT_ID = PROJECT_ID or os.environ.get('VERCEL_PROD_PROJECT_ID', '')
    TEAM = TEAM or os.environ.get('VERCEL_TEAM_ID', '')
    if not (PROJECT and PROJECT_ID and TEAM):
        sys.exit('set VERCEL_PROD_PROJECT, VERCEL_PROD_PROJECT_ID and VERCEL_TEAM_ID')
    token, src = base.resolve_auth()
    print('target project:', PROJECT, '| auth source:', src, '| auth present:', 'yes' if token else 'no')
    if not token:
        sys.exit('no deploy auth')
    code, proj = api('GET', f'/v9/projects/{PROJECT_ID}', token)
    if code != 200 or proj.get('name') != PROJECT:
        sys.exit(f'refusing: project lookup failed or name mismatch (http {code})')
    if a.rollback:
        code, d = api('POST', f'/v10/projects/{PROJECT_ID}/promote/{a.rollback}', token, body={})
        print('promote', a.rollback, 'http', code, json.dumps(d)[:300]); return
    tgz = pack_tarball()
    try:
        raw = tgz.read_bytes(); digest = hashlib.sha1(raw).hexdigest()
        print('tarball bytes:', len(raw))
        if a.dry_run:
            print('dry-run: would deploy', 'production' if a.production else 'preview', 'to', PROJECT); return
        code, d = api('POST', '/v2/files', token, raw=raw, timeout=900, headers={
            'Content-Type': 'application/octet-stream', 'Content-Length': str(len(raw)), 'x-vercel-digest': digest})
        if code != 200:
            sys.exit(f'file upload http {code}: {d}')
        pkg = (base.APP / 'package.json').read_text()
        body = {
            'name': PROJECT, 'project': PROJECT,
            'files': [
                {'file': f'{ROOT_DIR}/src.tgz', 'sha': digest, 'size': len(raw)},
                {'file': f'{ROOT_DIR}/package.json', 'data': pkg, 'encoding': 'utf-8'},
                {'file': f'{ROOT_DIR}/vercel.json', 'data': json.dumps(VERCEL_JSON), 'encoding': 'utf-8'},
            ],
        }
        if a.production:
            body['target'] = 'production'
        code, out = api('POST', '/v13/deployments?forceNew=1&skipAutoDetectionConfirmation=1', token, body=body)
        if code not in (200, 201):
            sys.exit(f'deploy http {code}: {out}')
        dpl = out.get('id'); print('deployed', dpl, out.get('url'), 'target', out.get('target'))
        if not a.no_wait:
            st = wait_ready(token, dpl); print('state', st)
            if st != 'READY':
                sys.exit(1)
        # settings must be untouched
        code, after = api('GET', f'/v9/projects/{PROJECT_ID}', token)
        for k in ('rootDirectory', 'framework', 'buildCommand', 'installCommand', 'nodeVersion'):
            if after.get(k) != proj.get(k):
                print('WARNING project setting changed:', k, proj.get(k), '->', after.get(k))
    finally:
        if tgz.exists():
            tgz.unlink()

if __name__ == '__main__':
    main()
