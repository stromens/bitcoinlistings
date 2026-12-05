#!/usr/bin/env python3
"""Redeploy a Vercel staging project (optional; the site also runs on a plain VPS, see deploy_vps.sh).

Auth: VERCEL_TOKEN in the environment or config/daily-refresh.env (never printed).
Project: VERCEL_PROJECT (the staging project name) and VERCEL_TEAM_ID, same places.
The script refuses to deploy any project other than VERCEL_PROJECT.

Usage:
  tools/deploy_test_site.py           # pack + deploy
  tools/deploy_test_site.py --dry-run # pack + resolve auth, do not POST
"""
from __future__ import annotations
import _paths  # noqa: E402
import argparse, hashlib, io, json, os, sys, tarfile
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

ROOT = Path(_paths.ROOT_S)
APP = ROOT / 'app'
DEFAULT_PROJECT = os.environ.get('VERCEL_PROJECT', '')
DEFAULT_TEAM = os.environ.get('VERCEL_TEAM_ID', '')

def load_env_file() -> None:
    envf = ROOT / 'config' / 'daily-refresh.env'
    if not envf.exists():
        return
    for line in envf.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, _, v = line.partition('=')
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k in ('VERCEL_TOKEN', 'VERCEL_TEAM_ID', 'VERCEL_PROJECT') and k not in os.environ:
            os.environ[k] = v

def _looks_like_token(s: str) -> bool:
    s = (s or '').strip()
    # Vercel tokens are long opaque strings; do not log them.
    return len(s) >= 16 and ' ' not in s

def resolve_auth() -> tuple[str, str]:
    """Return (token, source_label). source_label is safe to print."""
    env = (os.environ.get('VERCEL_TOKEN') or '').strip()
    if _looks_like_token(env):
        return env, 'VERCEL_TOKEN'
    return '', 'none'

def pack_tarball() -> Path:
    exclude = {'node_modules', '.next', 'scripts', '.git', 'tmp'}  # tmp: local dev build outputs (app/tmp/bls/dev*), never used by Vercel
    exclude_prefixes = ('.next-',)  # local preview builds (.next-homev3, .next-ipship, ...); Next/tsconfig tolerate missing type dirs
    tmp = Path('/tmp/bls')
    tmp.mkdir(parents=True, exist_ok=True)
    tgz = tmp / 'daily-src.tgz'
    if tgz.exists():
        tgz.unlink()
    overlay = load_overlay()
    with tarfile.open(tgz, 'w:gz') as tar:
        for p in sorted(APP.rglob('*')):
            if not p.is_file():
                continue
            rel = p.relative_to(APP)
            if any(part in exclude or part.startswith('.env') for part in rel.parts):
                continue
            if rel.parts[0].startswith(exclude_prefixes):
                continue
            if rel.name == 'check_db.js' or rel.suffix == '.xlsx':
                continue
            if overlay and str(rel) in overlay['targets']:
                data = overlay['patch'](str(rel), p.read_text()).encode()
                ti = tar.gettarinfo(str(p), arcname=str(rel)); ti.size = len(data)
                tar.addfile(ti, io.BytesIO(data))
                continue
            tar.add(p, arcname=str(rel))
        if overlay:  # test-only new files (never replace a file that exists in app/)
            for p in sorted(overlay['root'].rglob('*')):
                rel = p.relative_to(overlay['root'])
                if p.is_file() and not (APP / rel).exists():
                    tar.add(p, arcname=str(rel))
            print('test overlay: included', overlay['root'])
    return tgz

def load_overlay():
    """TEST SITE ONLY: test-overlay/ (agent API, not approved for production). Any problem -> pack without it."""
    root = ROOT / 'test-overlay'
    if not (root / 'app').is_dir() or not (root / 'patch.py').is_file():
        return None
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location('bls_test_overlay', root / 'patch.py')
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        for rel in mod.TARGETS:  # dry-run every patch first
            mod.patch_text(rel, (APP / rel).read_text())
        return {'root': root / 'app', 'targets': set(mod.TARGETS), 'patch': mod.patch_text}
    except Exception as e:
        print('test overlay skipped:', str(e)[:200])
        return None

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true', help='Pack and resolve auth; do not create a deployment')
    args = ap.parse_args()
    load_env_file()
    project = os.environ.get('VERCEL_PROJECT', '')
    team = os.environ.get('VERCEL_TEAM_ID', '')
    if not project:
        sys.exit('set VERCEL_PROJECT (and VERCEL_TEAM_ID, VERCEL_TOKEN) to deploy to Vercel')
    token, source = resolve_auth()
    print('target project:', project)
    print('target team set:', 'yes' if team else 'no')
    print('auth source:', source)
    print('auth present:', 'yes' if token else 'no')
    tgz = pack_tarball()
    try:
        size = tgz.stat().st_size
        print('tarball bytes:', size)
        if args.dry_run:
            if not token:
                print('dry-run: would skip deploy (no reusable auth)')
                sys.exit(2)
            print('dry-run: would POST to Vercel API for', project, 'only')
            return
        if not token:
            sys.exit(
                'no reusable deploy auth: set VERCEL_TOKEN or log in with the Vercel CLI '
                'on this box (vercel login) so ~/.local/share/com.vercel.cli holds a session. '
                'The Cursor Vercel MCP connection used for manual deploys is not available to this unattended script.'
            )
        raw = tgz.read_bytes()
        digest = hashlib.sha1(raw).hexdigest()
        # Upload the tarball as a raw file so the JSON deploy body stays under
        # Vercel's 10MB request limit (base64 of an 8MB tarball exceeds it).
        up = Request(
            f'https://api.vercel.com/v2/files?teamId={team}',
            data=raw,
            method='POST',
            headers={
                'Authorization': f'Bearer {token}',
                'Content-Type': 'application/octet-stream',
                'Content-Length': str(len(raw)),
                'x-vercel-digest': digest,
            },
        )
        try:
            with urlopen(up, timeout=600) as resp:
                resp.read()
        except HTTPError as e:
            err = e.read().decode()[:2000]
            sys.exit(f'file upload http {e.code}: {err}')
        print('uploaded src.tgz sha1', digest, 'bytes', len(raw))
        pkg = (APP / 'package.json').read_text()
        body = {
            'name': project,
            'project': project,
            'target': 'production',
            'projectSettings': {
                'framework': 'nextjs',
                'installCommand': 'tar -xzf src.tgz && rm src.tgz && npm install --legacy-peer-deps',
                'buildCommand': '(npx tsx search-build/build-search-snapshot.ts || echo search snapshot skipped) && npx prisma generate && npx next build',
            },
            'files': [
                {'file': 'src.tgz', 'sha': digest, 'size': len(raw)},
                {'file': 'package.json', 'data': pkg, 'encoding': 'utf-8'},
            ],
        }
        url = f'https://api.vercel.com/v13/deployments?teamId={team}&forceNew=1&skipAutoDetectionConfirmation=1'
        req = Request(url, data=json.dumps(body).encode(), method='POST', headers={
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
        })
        try:
            with urlopen(req, timeout=120) as resp:
                out = json.loads(resp.read().decode())
        except HTTPError as e:
            err = e.read().decode()[:2000]
            sys.exit(f'deploy http {e.code}: {err}')
        dpl = out.get('id') or out.get('deployment', {}).get('id')
        print('deployed', dpl, out.get('url') or '')
    finally:
        if tgz.exists():
            tgz.unlink()

if __name__ == '__main__':
    main()
