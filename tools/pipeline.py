#!/usr/bin/env python3
"""Autonomous refresh orchestrator for the bitcoinlistings staging site. No AI, no paid APIs.

  pipeline.py light   Shopify + WooCommerce shops only (cheap JSON endpoints):
                      price, stock, removed products and new products.
  pipeline.py full    every shop (incl. sitemap/HTML fallbacks) + gift cards.

Steps: lock -> restore quarantined catalogs -> refresh_products.py (per-shop
isolated; counted requests) -> backfill_currency.py -> [full] crawl_giftcards.py
-> freshness_guard.py (hide catalogs not reconfirmed in time) -> dead_link_check.py
(rotating subset; drops 404/410/not-found rows, never shop listings) -> fetch_shop_icons.py (skips fresh icons)
-> ship_countries.py (ships-to countries: light = new shops, full = new + >14 days old) -> build_index.py
-> shop_slugs.py -> shop_freshness.py (per-shop flags; informational)
-> sanity gate (no deploy on a >30% product drop) -> normalized data hash ->
test deploy if data changed or deployed data is >20h old -> wait for READY ->
verify 200s -> prod_mirror (a failed or skipped test deploy does not block this)
-> write logs/pipeline_state.json -> health_check.py.

This script only calls the crawler/index/deploy scripts; it never edits them.
Deploys go through tools/deploy_test_site.py (test only) and, when logs/PROD_DEPLOY_ENABLED exists, tools/deploy_prod_site.py (bitcoinlistings.org).
The test site is the preferred canary, but a failed or skipped test-site deploy
must not block the prod mirror of a successful index build. The prod deploy
still waits for READY and runs the same four health checks.
"""
from __future__ import annotations
import _paths  # noqa: E402
import argparse, datetime as dt, fcntl, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(_paths.ROOT_S)
TOOLS = ROOT / 'tools'
LOGS = ROOT / 'logs'
STATE = LOGS / 'pipeline_state.json'
RUNLOG = LOGS / 'pipeline.log'
LOCK = LOGS / '.pipeline.lock'
SITE = os.environ.get('BLS_TEST_SITE_URL', 'http://localhost:3000')   # staging site the pipeline smoke-tests
VERIFY_PATHS = ['/', '/api/search?q=coffee', '/gift-cards', '/api/giftcards', '/esims', '/esim/sweden', '/api/search?mode=products&store=esim&q=&page=1&limit=1']
TS_KEYS = {'builtAt', 'snapshotAt', 'generatedAt', 'generatedAtStockholm', 'priceCheckedAt',
           'fetchedAt', 'checkedAt', 'stockCheckedAt', 'updatedAt', 'finishedAt'}
MAX_AUTO_DEPLOYS_PER_DAY = 30      # Hobby allows 100/day shared with manual deploys
PROD_SITE = 'https://bitcoinlistings.org'
PROD_FLAG = Path((_paths.ROOT_S + '/logs/PROD_DEPLOY_ENABLED'))  # absent = production mirroring off
VPS_FLAG = Path((_paths.ROOT_S + '/logs/VPS_DEPLOY_ENABLED'))   # present = prod mirroring deploys to the VPS (tools/deploy_vps.sh) instead of Vercel
MAX_PROD_DEPLOYS_PER_DAY = 24      # separate from the 30 test deploys: 54/day max of Hobby's 100
REDEPLOY_IF_OLDER_H = 20           # refresh "price as of" dates at least daily
# Vercel production builds are billed per CPU-minute (Standard 4 vCPU = $0.014/build-minute).
# Keep this even while logs/PROD_DEPLOY_ENABLED is paused.
MIN_VERCEL_PROD_DEPLOY_INTERVAL_H = float(os.environ.get('BLS_MIN_PROD_DEPLOY_INTERVAL_H', '6'))
# VPS builds run on the box and cost nothing.
MIN_VPS_DEPLOY_INTERVAL_H = float(os.environ.get('BLS_MIN_VPS_DEPLOY_INTERVAL_H', '2'))
TEST_FLAG = LOGS / 'TEST_DEPLOY_ENABLED'  # absent = the hourly test-site canary deploy is off (saves one Vercel build per pass); --force-deploy still deploys it
MIN_TEST_DEPLOY_INTERVAL_H = float(os.environ.get('BLS_MIN_TEST_DEPLOY_INTERVAL_H', '6'))  # same for the test-site canary
DROP_LIMIT = 0.30
TIMEOUTS = {'light': 60 * 60, 'full': 6 * 3600, 'gift': 2 * 3600, 'index': 45 * 60, 'small': 20 * 60}
PY = sys.executable or 'python3'

def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)

def iso(t: dt.datetime | None = None) -> str:
    return (t or now()).astimezone().isoformat(timespec='seconds')

def log(msg: str) -> None:
    line = f'{iso()} {msg}'
    print(line, flush=True)
    with RUNLOG.open('a') as f:
        f.write(line + '\n')

def load_state() -> dict:
    try:
        return json.loads(STATE.read_text())
    except Exception:
        return {}

def save_state(st: dict) -> None:
    tmp = STATE.with_suffix('.tmp')
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False))
    tmp.replace(STATE)

def run(cmd: list[str], timeout: int, logfile: Path) -> tuple[int, str]:
    """Run a step, tee output to logfile, return (rc, captured tail). Never raises."""
    log('step: ' + ' '.join(Path(c).name if c.startswith('/') else c for c in cmd[:6]) + (' ...' if len(cmd) > 6 else ''))
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=timeout,
                           env={**os.environ, 'TZ': 'Europe/Stockholm', 'PYTHONUNBUFFERED': '1'})
        out = (p.stdout or '') + (p.stderr or '')
        rc = p.returncode
    except subprocess.TimeoutExpired as e:
        out = ((e.stdout or b'').decode(errors='replace') if isinstance(e.stdout, bytes) else (e.stdout or '')) + '\nTIMEOUT'
        rc = 124
    except Exception as e:  # pragma: no cover
        out, rc = f'{type(e).__name__}: {e}', 1
    with logfile.open('a') as f:
        f.write(out if out.endswith('\n') else out + '\n')
    return rc, out[-4000:]

def _light_adapter_host(base: str) -> bool:
    try:
        import sys as _s
        if str(TOOLS) not in _s.path:
            _s.path.insert(0, str(TOOLS))
        from shop_adapters import light_json_adapter_for
        return light_json_adapter_for(base) is not None
    except Exception:
        return False

def light_ids() -> list[str]:
    ids = []
    for f in (ROOT / 'crawl' / 'products').glob('*.json'):
        try:
            d = json.loads(f.read_text())
        except Exception:
            continue
        # 'shopify+shopify-sitemap' = a Shopify shop whose catalog was extended from sitemaps
        # (>25k products, or a capped run). Its /products.json is still the cheap JSON source,
        # so it belongs in the hourly pass too (truncated fetches merge, never shrink).
        src = d.get('src') or ''
        if (src in ('shopify', 'woo', 'firsthand') or src.startswith('shopify+')) and d.get('items'):
            ids.append(f.stem)
        elif _light_adapter_host(d.get('base') or ''):
            ids.append(f.stem)   # BL-80: cheap shop adapters (JSON feeds, rotating sitemap_ld) run hourly too
    for f in (ROOT / 'crawl' / 'products-stale').glob('*.json'):
        ids.append(f.stem)  # stale shops get retried on every light pass
    return sorted(set(ids))

def _strip(o):
    if isinstance(o, dict):
        return {k: _strip(v) for k, v in o.items() if k not in TS_KEYS}
    if isinstance(o, list):
        return [_strip(v) for v in o]
    return o

def data_hash() -> str:
    h = hashlib.sha256()
    base = ROOT / 'app' / 'data'
    for p in sorted(base.rglob('*')):
        if not p.is_file():
            continue
        h.update(str(p.relative_to(base)).encode())
        raw = p.read_bytes()
        if p.suffix == '.json':
            try:
                raw = json.dumps(_strip(json.loads(raw)), sort_keys=True, separators=(',', ':')).encode()
            except Exception:
                pass
        h.update(hashlib.sha256(raw).digest())
    return h.hexdigest()[:20]

def index_counts() -> dict:
    """Full product counts for the sanity gate.

    Since product search moved to app/public/ps (2026-11-26), each doc's `catp` in
    search-index.json is only a per-shop sample, so summing it undercounts (~3.4k vs ~429k).
    Canonical source is app/public/ps/meta.json (written by build_index.export_product_search):
    `productCount` and the per-shop `count`. search-index.json `productCount` is a copy of it.
    """
    d = json.loads((ROOT / 'app' / 'data' / 'search-index.json').read_text())
    docs = d.get('docs') or next((v for v in d.values() if isinstance(v, list) and v and isinstance(v[0], dict) and 'catp' in v[0]), [])
    ps = {}
    try:
        ps = json.loads((ROOT / 'app' / 'public' / 'ps' / 'meta.json').read_text())
    except Exception:
        pass
    ps_shops = ps.get('shops') or []
    if ps.get('productCount') is not None:
        prods = int(ps['productCount'])
        shops_with = sum(1 for x in ps_shops if (x.get('count') or 0) > 0)
    elif d.get('productCount') is not None:
        prods = int(d['productCount'])
        shops_with = sum(1 for x in docs if x.get('catCount'))
    else:  # pre-split index: catp held the whole catalog
        prods = sum(len(x.get('catp') or []) for x in docs)
        shops_with = sum(1 for x in docs if x.get('catp'))
    # eSIM data plans live in their own store (app/public/es, tools/esim.py); the gate counts both stores
    esim_products = 0
    try:
        esim_products = int(json.loads((ROOT / 'app' / 'public' / 'es' / 'meta.json').read_text()).get('productCount') or 0)
    except Exception:
        pass
    prods += esim_products
    gc = {}
    try:
        gc = json.loads((ROOT / 'app' / 'data' / 'giftcards' / 'meta.json').read_text())
    except Exception:
        pass
    return {'shops': len(docs), 'shopsWithProducts': shops_with, 'products': prods, 'esimProducts': esim_products,
            'productsIndexField': d.get('productCount'),
            'giftcards': gc.get('cardCount', 0),
            'giftcardListings': gc.get('brandCount', 0),
            'giftcardsGeneratedAt': gc.get('generatedAt', '')}

def http_status(url: str, timeout: int = 30) -> int:
    try:
        with urlopen(Request(url, headers={'User-Agent': 'bls-healthcheck/1.0'}), timeout=timeout) as r:
            return r.status
    except Exception as e:
        return getattr(e, 'code', 0) or 0

def verify_site() -> dict:
    return {p: http_status(SITE + p) for p in VERIFY_PATHS}

def wait_ready(dpl: str, max_s: int = 1500) -> tuple[str, str]:
    """Poll the deployment state with the same auth deploy_test_site.py uses.

    Returns (readyState, errorCode). errorCode is '' unless the deploy ended in
    ERROR. Token and response bodies are never printed.
    """
    sys.path.insert(0, str(TOOLS))
    import deploy_test_site as d  # noqa
    d.load_env_file()
    token, _ = d.resolve_auth()
    team = os.environ.get('VERCEL_TEAM_ID', d.DEFAULT_TEAM)
    t0 = time.time()
    state, err = 'UNKNOWN', ''
    while time.time() - t0 < max_s:
        try:
            req = Request(f'https://api.vercel.com/v13/deployments/{dpl}?teamId={team}',
                          headers={'Authorization': f'Bearer {token}'})
            with urlopen(req, timeout=30) as r:
                data = json.loads(r.read())
            state = data.get('readyState') or state
            err = data.get('errorCode') or err
        except Exception:
            pass
        if state in ('READY', 'ERROR', 'CANCELED'):
            return state, err
        time.sleep(20)
    return state, err

TEST_FUNCTION_CAP = 'exceeded_serverless_functions_per_deployment'
CAP_MARKER = LOGS / 'TEST_SITE_FUNCTION_CAP'

def mark_test_site_blocked(st: dict, dpl: str, code: str) -> None:
    """Record a Hobby function-cap (or similar) block so later passes can skip the test deploy."""
    st['testSiteBlocked'] = {'at': iso(), 'reason': code, 'id': dpl}
    CAP_MARKER.write_text(f"{iso()} {code} {dpl}\n")

def clear_test_site_blocked(st: dict) -> None:
    st.pop('testSiteBlocked', None)
    if CAP_MARKER.exists():
        CAP_MARKER.unlink()

def test_site_blocked(st: dict) -> bool:
    reason = (st.get('testSiteBlocked') or {}).get('reason')
    return reason == TEST_FUNCTION_CAP or CAP_MARKER.exists()

def deploy(st: dict, script: str = 'deploy_test_site.py', extra: list | None = None) -> tuple[bool, str]:
    for attempt in (1, 2):
        rc, out = run([PY, str(TOOLS / script)] + (extra or []), TIMEOUTS['small'] + 1500, LOGS / 'deploy.log')
        m = re.search(r'deployed (dpl_\w+)', out)
        if rc == 0 and m:
            state, err = wait_ready(m.group(1))
            log(f'deploy {m.group(1)} -> {state}' + (f' ({err})' if err else ''))
            if state == 'READY':
                if script == 'deploy_test_site.py':
                    clear_test_site_blocked(st)
                return True, m.group(1)
            if state == 'ERROR':
                # build / platform error: retrying the same tree will not help
                if script == 'deploy_test_site.py' and err == TEST_FUNCTION_CAP:
                    mark_test_site_blocked(st, m.group(1), err)
                return False, m.group(1)
        log(f'deploy attempt {attempt} failed rc={rc}')
        if attempt == 1:
            time.sleep(300)  # backoff, then one retry
    return False, ''

# Exit code for "skipped, nothing ran" (lock held / manual refresh running). scheduler.py retries a
# skipped FULL pass every 10 min. Before 2026-12-01 a skip returned 0 and counted as the day's full
# pass: the 04:10 passes of Nov 29 and Nov 30 were both skipped, so full-pass-only shops (sitemap,
# HTML, Shopware and custom adapters) went 48 h+ without a refresh and were hidden as stale.
SKIPPED_RC = 75


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('mode', choices=['light', 'full'])
    ap.add_argument('--no-deploy', action='store_true')
    ap.add_argument('--force-deploy', action='store_true')
    args = ap.parse_args()
    LOGS.mkdir(parents=True, exist_ok=True)
    lockf = LOCK.open('w')
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log(f'{args.mode}: another pipeline run holds the lock; skipping')
        return SKIPPED_RC
    if subprocess.run(['pgrep', '-f', 'tools/refresh_products.py'], capture_output=True).returncode == 0:
        log(f'{args.mode}: a manual refresh_products.py is running; skipping this cycle')
        return SKIPPED_RC

    t0 = time.time()
    st = load_state()
    run_rec = {'mode': args.mode, 'startedAt': iso()}
    log(f'=== {args.mode} pass start ===')
    stepslog = LOGS / 'daily-refresh.log'

    run([PY, str(TOOLS / 'freshness_guard.py'), 'restore'], TIMEOUTS['small'], stepslog)

    stats = LOGS / f'.stats-{args.mode}.json'
    # Byte offset of the crawler's per-shop JSONL log, so shop_freshness.py reads only this pass.
    try:
        rlog_off = Path('/tmp/bls/product_refresh.jsonl').stat().st_size
    except OSError:
        rlog_off = 0
    cmd = [PY, str(TOOLS / 'run_counted.py'), str(stats), str(TOOLS / 'refresh_products.py'), '--cap', '0']
    if args.mode == 'light':
        ids = light_ids()
        # JSON endpoints only. Sitemap/HTML fallbacks belong on the daily full
        # pass; one shop (alphastore.cz) otherwise burned 218 requests in an
        # hourly light pass when Woo briefly returned nothing. 12 is a safety
        # net (typical Shopify/Woo light is ~7 including robots.txt).
        # --deadline: stop starting shops before the step timeout so the run still prints DONE and
        # writes its report (a killed run used to count as a failed refresh). --shop-budget: one slow
        # shop cannot eat the pass; its fetch is truncated and merged (nothing dropped).
        cmd += ['--json-only', '--max-requests-per-host', '12', '--concurrency', '4',
                '--shop-budget', '240', '--deadline', str(TIMEOUTS['light'] - 15 * 60)] + ids
        run_rec['shopsTargeted'] = len(ids)
    else:
        # 704 listed shops took >4 h at concurrency 3 (2026-12-01), past the old 4 h step timeout, so the
        # last shops in the order were never refreshed. Each worker is a different shop (per-host
        # politeness and Crawl-delay are unchanged), and the least recently refreshed shops go first, so a
        # timeout can only leave the freshest catalogs for the next pass.
        # Per-shop budget 30 min (same as the Woo budget); stop starting shops 30 min before the step
        # timeout. refresh_product_report 'slowest' lists the 15 slowest shops of each pass.
        cmd += ['--confirmed-first', '--oldest-first', '--concurrency', '6',
                '--shop-budget', '1800', '--deadline', str(TIMEOUTS['full'] - 30 * 60)]
    rc, out = run(cmd, TIMEOUTS[args.mode], stepslog)
    m = re.search(r'DONE shopsWithProducts (\d+) products (\d+) priced (\d+) empty (\d+) fail (\d+)', out)
    try:
        run_rec['refresh'] = json.loads(stats.read_text())
    except Exception:
        run_rec['refresh'] = {}
    run_rec['refresh'].update({'rc': rc, 'done': m.groups() if m else None})
    try:  # slowest shops + shops not started before the deadline (refresh_products.py report)
        _rep = json.loads((ROOT / 'crawl' / 'product_refresh_report.json').read_text())
        run_rec['refresh']['slowest'] = (_rep.get('slowest') or [])[:8]
        run_rec['refresh']['skippedDeadline'] = len(_rep.get('skippedDeadline') or [])
    except Exception:
        pass
    refresh_ok = rc == 0 and m is not None and int(m.group(1)) > 0
    log(f'refresh rc={rc} ok={refresh_ok} ' + (f'shopsWithProducts={m.group(1)} products={m.group(2)} fail={m.group(5)}' if m else '')
        + f" requests={run_rec['refresh'].get('requests')} secs={run_rec['refresh'].get('seconds')}")

    run([PY, str(TOOLS / 'backfill_currency.py')], TIMEOUTS['small'], stepslog)
    # Product photos: re-apply cached og:image/JSON-LD photos (API rewrites drop them) and read a few more
    # product pages for items still without one. No per-shop cap (cached pages are never refetched, so this is
    # only new products); time budget light 7 min, full 45 min. WAF shops go through the browser fallback.
    ifa = ['--per-shop', '0', '--budget', '420', '--workers', '24'] if args.mode == 'light' else ['--per-shop', '0', '--budget', '2700', '--workers', '24']
    run([PY, str(TOOLS / 'image_fill.py')] + ifa, TIMEOUTS['small'] if args.mode == 'light' else 3600, stepslog)

    # 2026-12-04: bulk photos from category listing pages (tools/listing_image_fill.py, zero AI, 1.5 s pacing,
    # honest UA) for shops whose product pages are the only photo source and too many to read one by one
    # (TECH24). Writes data/image-fill-cache.json (tag 'listing'); progress in data/listing-fill-state.json.
    # Then re-apply the cache so the photos land in crawl/products before build_index. Never blocks.
    try:
        lfa = ['--shop', 'xc6f7cb7580521a09bb9ee751', '--delay', '1.5', '--first', 'periferija',
               '--budget', '240' if args.mode == 'light' else '1200']
        lrc, _ = run([PY, str(TOOLS / 'listing_image_fill.py')] + lfa, 360 if args.mode == 'light' else 1320, stepslog)
        arc, _ = run([PY, str(TOOLS / 'image_fill.py'), '--apply-only'], TIMEOUTS['small'], stepslog)
        run_rec['listingImageFill'] = {'rc': lrc, 'applyRc': arc}
    except Exception as e:  # noqa: BLE001
        run_rec['listingImageFill'] = {'err': str(e)[:120]}

    # BL-83: stock for rows whose listing crawl had no availability (HTML/sitemap/Magento/... shops publish it on the
    # product page). Reads the shop's own page (JSON-LD availability), caches it (data/stock-fill-cache.json) and
    # re-applies it after every re-crawl. Unknown stays unknown; zero AI tokens. light 6 min / full 30 min.
    sfa = ['--budget', '360'] if args.mode == 'light' else ['--budget', '1800']
    run([PY, str(TOOLS / 'stock_fill.py')] + sfa, 480 if args.mode == 'light' else 2400, stepslog)

    # BL-80 health step: shops the last pass flagged as empty or with a >50% drop get a full recrawl
    # (tools/recrawl_flagged.py; once per 6 h per shop; light 6 min / full 25 min). Results in
    # logs/recrawl_shops.json, folded into logs/STALE_SHOPS by shop_freshness.py. Never blocks.
    rcf_rc, rcf_out = run([PY, str(TOOLS / 'recrawl_flagged.py'), '--mode', args.mode],
                          600 if args.mode == 'light' else 1800, stepslog)
    log(f"recrawl_flagged rc={rcf_rc} {(rcf_out or '').strip().splitlines()[-1] if (rcf_out or '').strip() else ''}")
    if args.mode == 'full':
        # BL-80: Shopify catalogs past the 25k /products.json ceiling get prices/photos/stock for the
        # sitemap-only rows from per-collection products.json (tools/shopify_collection_fill.py).
        run([PY, str(TOOLS / 'shopify_collection_fill.py'), '--auto', '--budget', '900'], 3600, stepslog)

    if args.mode == 'full':
        # crawl_giftcards.py SHOPS is the source of truth and already includes
        # Bitrefill, CoinCards, ACEB, Cardstorm, Gyft and DigitalCoinGifts
        # (plus the original nine). Do not pass --only here.
        gstats = LOGS / '.stats-gift.json'
        grc, _ = run([PY, str(TOOLS / 'run_counted.py'), str(gstats), str(TOOLS / 'crawl_giftcards.py')], TIMEOUTS['gift'], stepslog)
        try:
            run_rec['giftcards'] = json.loads(gstats.read_text())
        except Exception:
            run_rec['giftcards'] = {}
        run_rec['giftcards']['rc'] = grc
        if grc == 0:
            st['lastGiftcardSuccessAt'] = iso()
        log(f"giftcards rc={grc} requests={run_rec['giftcards'].get('requests')} secs={run_rec['giftcards'].get('seconds')}")

    # r197ln: hand-built catalogs of feedless shops (Excel-Pratique, Code Sector) are re-read from the shops'
    # own pages by tools/manual_catalogs.py so freshness_guard reconfirms them; unchanged if any price is missing.
    run([PY, str(TOOLS / 'manual_catalogs.py')], 300, stepslog)
    grc, gout = run([PY, str(TOOLS / 'freshness_guard.py'), 'apply'], TIMEOUTS['small'], stepslog)
    try:
        run_rec['freshness'] = json.loads((LOGS / 'freshness.json').read_text())
    except Exception:
        run_rec['freshness'] = {'rc': grc}

    # Zero-token dead-link pass. A rotating subset of catalogs each light
    # pass (3-minute budget); 20 minutes on the full pass. 404/410, home or
    # category redirects, and product-not-found pages are dropped. 403/429/5xx,
    # timeouts and Cloudflare challenges are not. A shop with more than 30%
    # dead rows is flagged and left untouched. Never removes a shop listing.
    if args.mode == 'light':
        dlc = [PY, str(TOOLS / 'dead_link_check.py'), '--rotate', '--apply',
               '--budget', '180', '--workers', '6']
        dlt = 300
    else:
        dlc = [PY, str(TOOLS / 'dead_link_check.py'), '--rotate', '--apply',
               '--budget', '1200', '--workers', '6']
        dlt = TIMEOUTS['small'] + 300   # budget + margin so the checker saves its cursor/report (was killed at rc=124)
    dlc_rc, dlc_out = run(dlc, dlt, stepslog)
    run_rec['deadLinks'] = {'rc': dlc_rc}
    try:
        rep = json.loads((Path(_paths.RESULTS_S) / 'dead-link-report.json').read_text())
        run_rec['deadLinks'].update({k: rep.get(k) for k in
            ('shopsChecked', 'urlsChecked', 'urlsDead', 'deadRemoved', 'urlsMoved', 'shopsFlagged')})
    except Exception:
        pass
    log(f"dead_link_check rc={dlc_rc} " +
        ' '.join(f"{k}={v}" for k, v in run_rec['deadLinks'].items() if k != 'rc'))

    # New shops pick up icons here (light and full). fetch_shop_icons.py
    # itself skips any icon newer than 30 days, so a light pass only fetches
    # shops that are missing an icon or whose copy is stale.
    run([PY, str(TOOLS / 'fetch_shop_icons.py')], TIMEOUTS['small'], stepslog)

    # Ships-to countries (tools/ship_countries.py, zero AI, shop's own checkout list / shipping page).
    # Light: only shops without a record (new shops). Full: new shops + records older than 14 days,
    # oldest first, stops scheduling after 25 min. A failed read never replaces older evidence.
    sca = ['--new', '--workers', '6', '--budget-min', '8'] if args.mode == 'light' else ['--stale-days', '14', '--workers', '8', '--budget-min', '25']
    src_rc, _ = run([PY, str(TOOLS / 'ship_countries.py')] + sca, TIMEOUTS['small'] if args.mode == 'light' else 45 * 60, stepslog)
    run_rec['shipCountries'] = {'rc': src_rc}

    irc, _ = run([PY, str(TOOLS / 'build_index.py')], TIMEOUTS['index'], stepslog)
    if irc != 0:
        log('build_index failed; keeping the previous deployed data')
        run_rec['result'] = 'index-failed'
        return finish(st, run_rec, t0, refresh_ok=False)

    # Stable /shop/<slug> URLs for every shop, including newly added ones. Never uses AI.
    src, _ = run([PY, str(TOOLS / 'shop_slugs.py')], TIMEOUTS['small'], stepslog)
    run_rec['shopSlugs'] = {'rc': src}

    # SEO data for gift-card hubs (providers, Wave 1 brands). Local files only, zero AI; failure never blocks.
    try:
        brc, _ = run([PY, str(TOOLS / 'build_seo_counts.py')], TIMEOUTS['small'], stepslog)
        run_rec['seoCounts'] = {'rc': brc}
        crc, _ = run([PY, str(TOOLS / 'build_seo_buy.py')], TIMEOUTS['small'], stepslog)
        run_rec['seoBuy'] = {'rc': crc}
        grc2, _ = run([PY, str(TOOLS / 'build_seo_gift.py')], TIMEOUTS['small'], stepslog)
        run_rec['seoGift'] = {'rc': grc2}
    except Exception as e:  # noqa: BLE001
        run_rec['seoGift'] = {'err': str(e)[:120]}

    # Admin-only /admin/browse test: deterministic department tree (tools/browse_*.py, zero AI) ->
    # app/public/ps/c/. Classifications are cached in logs/browse_cache.pkl, so a pass is ~10s. Never blocks.
    try:
        brc2, _ = run([PY, str(TOOLS / 'build_browse.py')], 600, stepslog)
        run_rec['browse'] = {'rc': brc2}
    except Exception as e:  # noqa: BLE001
        run_rec['browse'] = {'err': str(e)[:120]}

    # Category facets for /admin/browse (tools/facet_rules.py + tools/build_facets.py, zero AI) -> app/public/ps/f/.
    # Reads build_browse output; never blocks.
    try:
        frc, _ = run([PY, str(TOOLS / 'build_facets.py')], 600, stepslog)
        run_rec['facets'] = {'rc': frc}
    except Exception as e:  # noqa: BLE001
        run_rec['facets'] = {'err': str(e)[:120]}

    # Facet regression fixtures + recall monitor (tools/test_facet_regression.py, tools/facet_recall_check.py, zero AI).
    # Writes logs/facet_regression.json, logs/facet_recall.json and logs/FACET_RECALL_ALERT (merged into
    # logs/HEALTH_ALERT by health_check.py). Never blocks.
    try:
        rgrc, _ = run([PY, str(TOOLS / 'test_facet_regression.py')], 600, stepslog)
        run_rec['facetRegression'] = {'rc': rgrc}
        rcrc, _ = run([PY, str(TOOLS / 'facet_recall_check.py')], 900, stepslog)
        run_rec['facetRecall'] = {'rc': rcrc}
    except Exception as e:  # noqa: BLE001
        run_rec['facetRecall'] = {'err': str(e)[:120]}

    # Shop-page filters (tools/build_shop_facets.py, zero AI) -> app/public/ps/sf/. Reads build_browse output; never blocks.
    try:
        sfrc, _ = run([PY, str(TOOLS / 'build_shop_facets.py')], 900, stepslog)
        run_rec['shopFacets'] = {'rc': sfrc}
    except Exception as e:  # noqa: BLE001
        run_rec['shopFacets'] = {'err': str(e)[:120]}

    # "Ships to" country filter data (tools/build_shipto.py, zero AI) -> app/data/shipto.json. Never blocks.
    try:
        src_, _ = run([PY, str(TOOLS / 'build_shipto.py')], 300, stepslog)
        run_rec['shipto'] = {'rc': src_}
    except Exception as e:  # noqa: BLE001
        run_rec['shipto'] = {'err': str(e)[:120]}

    # Per-shop freshness (zero tokens, no network). Writes logs/shop_freshness.json,
    # app/data/shop_freshness.json (shown on /admin/stats) and logs/STALE_SHOPS.
    # Informational only: it never blocks a deploy and never hides anything.
    sfr, sfo = run([PY, str(TOOLS / 'shop_freshness.py'), '--mode', args.mode, '--log-from', str(rlog_off)],
                   TIMEOUTS['small'], stepslog)
    try:
        run_rec['shopFreshness'] = json.loads(sfo.strip().splitlines()[-1])
    except Exception:
        run_rec['shopFreshness'] = {'rc': sfr}
    log(f"shop_freshness rc={sfr} " + json.dumps({k: run_rec['shopFreshness'].get(k) for k in ('buckets', 'flagged', 'byFlag')}))

    counts = index_counts()
    run_rec['counts'] = counts
    prev = st.get('lastGoodCounts') or {}
    if refresh_ok:
        st['lastDataSuccessAt'] = iso()
        if args.mode == 'full':
            st['lastFullSuccessAt'] = iso()
        else:
            st['lastLightSuccessAt'] = iso()

    # Sanity gate: a sudden large drop means a crawl problem, not shops emptying out.
    if prev.get('products') and counts['products'] < (1 - DROP_LIMIT) * prev['products']:
        log(f"SANITY GATE: products {counts['products']} vs last good {prev['products']} (> {int(DROP_LIMIT*100)}% drop); not deploying")
        st['sanityGate'] = {'at': iso(), 'products': counts['products'], 'lastGood': prev['products']}
        run_rec['result'] = 'sanity-gate'
        return finish(st, run_rec, t0, refresh_ok)
    st.pop('sanityGate', None)
    st['lastGoodCounts'] = counts

    h = data_hash()
    run_rec['dataHash'] = h
    deployed_at = st.get('deployedAt')
    age_h = (now() - dt.datetime.fromisoformat(deployed_at)).total_seconds() / 3600 if deployed_at else 1e9
    today = dt.date.today().isoformat()
    dcount = st.get('autoDeploys', {}).get(today, 0)
    want = args.force_deploy or h != st.get('deployedHash') or age_h > REDEPLOY_IF_OLDER_H
    if args.no_deploy:
        want = False
        run_rec['deploy'] = 'skipped (--no-deploy)'
    elif not want:
        run_rec['deploy'] = 'skipped (data unchanged)'
    elif deployed_at and age_h < MIN_TEST_DEPLOY_INTERVAL_H and not args.force_deploy:
        want = False
        run_rec['deploy'] = f'skipped (test deploy {age_h:.1f}h ago < min interval {MIN_TEST_DEPLOY_INTERVAL_H:g}h)'
    elif dcount >= MAX_AUTO_DEPLOYS_PER_DAY and not args.force_deploy:
        want = False
        run_rec['deploy'] = f'skipped (daily auto-deploy cap {MAX_AUTO_DEPLOYS_PER_DAY})'
    log(f"data hash {h} (deployed {st.get('deployedHash')}, age {age_h:.1f}h) deploy={'yes' if want else run_rec.get('deploy')}")
    # If the test project is over Hobby's 12-function cap, skip the failing
    # canary (saves a deploy slot and ~4 min) and still prod-mirror below.
    if want and not TEST_FLAG.exists() and not args.force_deploy:
        want = False
        run_rec['deploy'] = 'skipped (test-site deploy off: logs/TEST_DEPLOY_ENABLED absent)'
        log(run_rec['deploy'])
        st['deployedHash'] = h  # treat this data as "on the test site" so the prod-mirror canary check does not wait for a test deploy
    if want and test_site_blocked(st) and not args.force_deploy:
        run_rec['deploy'] = 'skipped (test project over Hobby 12-function cap)'
        log(run_rec['deploy'])
        want = False
    if want:
        ok, dpl = deploy(st)
        st.setdefault('autoDeploys', {})[today] = dcount + 1
        st['autoDeploys'] = dict(sorted(st['autoDeploys'].items())[-10:])
        if ok:
            st.update(deployedHash=h, deployedAt=iso(), deployedId=dpl, consecutiveDeployFailures=0, lastDeployOkAt=iso())
            run_rec['deploy'] = f'ok {dpl}'
        else:
            st['consecutiveDeployFailures'] = st.get('consecutiveDeployFailures', 0) + 1
            st['lastDeployFailAt'] = iso()
            run_rec['deploy'] = f'failed {dpl}'
    run_rec['verify'] = verify_site()
    log(f"verify {run_rec['verify']}")
    prod_mirror(st, run_rec, h, today, args)
    run_rec['result'] = 'ok' if refresh_ok else 'refresh-degraded'
    return finish(st, run_rec, t0, refresh_ok)

def should_prod_mirror(st: dict, h: str, today: str, args, prod_flag_exists: bool) -> tuple[bool, str]:
    """Pure prod-mirror gate. A failed or skipped test-site deploy is not a reason to skip.

    The sanity gate must already have passed (caller only invokes this after that).
    Health checks on the prod deploy itself are still run by prod_mirror().
    """
    if not prod_flag_exists or args.no_deploy:
        return False, 'off'
    p_at = st.get('prodDeployedAt')
    p_age = (now() - dt.datetime.fromisoformat(p_at)).total_seconds() / 3600 if p_at else 1e9
    if st.get('prodDeployedHash') == h and p_age <= REDEPLOY_IF_OLDER_H and not args.force_deploy:
        return False, 'skipped (data unchanged)'
    interval = MIN_VPS_DEPLOY_INTERVAL_H if VPS_FLAG.exists() else MIN_VERCEL_PROD_DEPLOY_INTERVAL_H
    if p_at and p_age < interval and not args.force_deploy:
        where = 'VPS' if VPS_FLAG.exists() else 'Vercel'
        return False, f'skipped (prod deploy {p_age:.1f}h ago < min {where} interval {interval:g}h)'
    pcount = st.get('prodDeploys', {}).get(today, 0)
    if pcount >= MAX_PROD_DEPLOYS_PER_DAY and not args.force_deploy:
        return False, f'skipped (daily prod cap {MAX_PROD_DEPLOYS_PER_DAY})'
    return True, 'yes'

def deploy_vps() -> tuple[bool, str]:
    """Prod deploy to the VPS via tools/deploy_vps.sh (full build, atomic release, rolling restart).
    Called while this pipeline run holds logs/.pipeline.lock, so the snapshot inside deploy_vps.sh must not
    wait for the same lock: BLS_PIPELINE_LOCK_HELD=1 tells it the caller already holds it."""
    env = dict(os.environ, BLS_PIPELINE_LOCK_HELD='1')
    try:
        r = subprocess.run(['bash', str(TOOLS / 'deploy_vps.sh')], cwd=ROOT, env=env, capture_output=True, text=True, timeout=3600)
    except subprocess.TimeoutExpired:
        log('vps deploy timeout')
        return False, 'vps-timeout'
    out = (r.stdout or '') + (r.stderr or '')
    (LOGS / 'deploy_vps.log').open('a').write(f"--- {iso()} rc={r.returncode}\n{out[-6000:]}\n")
    m = re.search(r'release (\d{8}-\d{6}) live on the VPS', out)
    rel = m.group(1) if m else ''
    log(f'vps deploy rc={r.returncode} release={rel or "?"}')
    return (r.returncode == 0 and bool(rel)), (f'vps-{rel}' if rel else 'vps-failed')

def prod_mirror(st: dict, run_rec: dict, h: str, today: str, args) -> None:
    """Mirror a successful index build to bitcoinlistings.org.

    The test site is the preferred canary: when this hash is READY there and the
    four verify paths return 200, that is recorded. A failed or skipped test-site
    deploy must not block the prod mirror (the test project can be over Hobby's
    12-function cap while production still deploys). The prod deploy still waits
    for READY and runs the same four health checks on bitcoinlistings.org.
    Switched off unless logs/PROD_DEPLOY_ENABLED exists. Same remaining guards
    as before: only after the sanity gate, only when the data hash differs from
    what production has (or prod data >20 h old), own daily cap.
    """
    go, reason = should_prod_mirror(st, h, today, args, PROD_FLAG.exists() or VPS_FLAG.exists())
    if not go:
        if reason != 'off':
            run_rec['prodDeploy'] = reason
            log(reason)
        return
    test_ok = st.get('deployedHash') == h and all(v == 200 for v in run_rec.get('verify', {}).values())
    if not test_ok:
        note = 'mirroring without test canary (%s)' % (run_rec.get('deploy') or 'test deploy skipped')
        run_rec['prodMirrorNote'] = note
        log(note)
    pcount = st.get('prodDeploys', {}).get(today, 0)
    if VPS_FLAG.exists():
        ok, dpl = deploy_vps()
    else:
        ok, dpl = deploy(st, 'deploy_prod_site.py', ['--production'])
    st.setdefault('prodDeploys', {})[today] = pcount + 1
    st['prodDeploys'] = dict(sorted(st['prodDeploys'].items())[-10:])
    if ok:
        st.update(prodDeployedHash=h, prodDeployedAt=iso(), prodDeployedId=dpl, prodConsecutiveFailures=0)
        run_rec['prodDeploy'] = f'ok {dpl}'
    else:
        st['prodConsecutiveFailures'] = st.get('prodConsecutiveFailures', 0) + 1
        run_rec['prodDeploy'] = f'failed {dpl}'
    run_rec['prodVerify'] = {p: http_status(PROD_SITE + p) for p in VERIFY_PATHS}
    log(f"prod deploy {run_rec['prodDeploy']} verify {run_rec['prodVerify']}")

def finish(st: dict, rec: dict, t0: float, refresh_ok: bool) -> int:
    rec['seconds'] = round(time.time() - t0, 1)
    rec['finishedAt'] = iso()
    st.setdefault('runs', []).append(rec)
    st['runs'] = st['runs'][-60:]
    st['lastRun'] = {k: rec.get(k) for k in ('mode', 'finishedAt', 'result', 'seconds', 'deploy')}
    save_state(st)
    log(f"=== {rec['mode']} pass end: {rec.get('result')} in {rec['seconds']}s, deploy: {rec.get('deploy')} ===")
    subprocess.run([PY, str(TOOLS / 'health_check.py'), '--no-http'], cwd=ROOT)
    return 0 if refresh_ok else 1

if __name__ == '__main__':
    sys.exit(main())
