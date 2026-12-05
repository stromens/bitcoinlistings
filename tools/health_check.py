#!/usr/bin/env python3
"""Hard-failure watchdog for the test-site refresh pipeline. No AI, sends nothing.

Alerts ONLY on hard failure:
  - no successful product-data refresh for more than 2h
  - no successful gift-card crawl for more than 72h
  - the test-site deploy failed twice or more in a row (not this alert if the
    only problem is the Hobby 12-function cap on the test project; prod mirroring continues)
  - the site or an API is not HTTP 200 (two tries, 20s apart)
  - product count dropped more than 30% vs the last good build (sanity gate)
  - the freshness safety brake engaged (crawler stopped reconfirming many shops)
  - less than 1 GB free on the disk holding the repository
On alert: writes logs/HEALTH_ALERT (human-readable, first line "HEALTH_ALERT ...")
and prints it; exit code 1. When healthy: removes the marker, prints "OK ...", exit 0.
Per-shop freshness flags (logs/STALE_SHOPS from shop_freshness.py) are added to health.json
and the OK line as a note; they never raise HEALTH_ALERT. Routine updates never alert. Usage: health_check.py [--no-http]
"""
from __future__ import annotations
import _paths  # noqa: E402
import datetime as dt, json, shutil, sys, time
from pathlib import Path

ROOT = Path(_paths.ROOT_S)
LOGS = ROOT / 'logs'
MARKER = LOGS / 'HEALTH_ALERT'
sys.path.insert(0, str(ROOT / 'tools'))

def age_h(ts: str | None) -> float | None:
    if not ts:
        return None
    try:
        t = dt.datetime.fromisoformat(ts.replace('Z', '+00:00'))
    except ValueError:
        return None
    return (dt.datetime.now(dt.timezone.utc) - t).total_seconds() / 3600

def main() -> int:
    no_http = '--no-http' in sys.argv
    try:
        st = json.loads((LOGS / 'pipeline_state.json').read_text())
    except Exception:
        st = {}
    problems = []

    last = st.get('lastDataSuccessAt')
    if not last:  # before the first orchestrated run, fall back to the crawler report
        try:
            last = json.loads((ROOT / 'crawl' / 'product_refresh_report.json').read_text()).get('finishedAt')
        except Exception:
            last = None
    a = age_h(last)
    if a is None or a > 2:
        problems.append(f'No successful product refresh for {"ever" if a is None else f"{a:.1f}h"} (limit 2h). Last: {last}')

    g = st.get('lastGiftcardSuccessAt')
    if not g:
        try:
            g = json.loads((ROOT / 'app' / 'data' / 'giftcards' / 'meta.json').read_text()).get('generatedAt')
        except Exception:
            g = None
    ga = age_h(g)
    if ga is None or ga > 72:
        problems.append(f'No successful gift-card crawl for {"ever" if ga is None else f"{ga:.0f}h"} (limit 72h). Last: {g}')

    cap_blocked = bool((st.get('testSiteBlocked') or {}).get('reason')) or (LOGS / 'TEST_SITE_FUNCTION_CAP').exists()
    if st.get('consecutiveDeployFailures', 0) >= 2 and not cap_blocked:
        problems.append(f"Test-site deploy failed {st['consecutiveDeployFailures']} times in a row (last fail {st.get('lastDeployFailAt')}). See logs/deploy.log")

    if st.get('sanityGate'):
        sg = st['sanityGate']
        problems.append(f"Product count dropped to {sg['products']} from {sg['lastGood']} (>30%). Deploy held at {sg['at']}")

    try:
        fr = json.loads((LOGS / 'freshness.json').read_text())
        if fr.get('brake'):
            problems.append(f"Freshness brake: {fr['staleProducts']} of {fr['products']} products in {fr['staleShops']} shops not reconfirmed for {fr['staleHours']:.0f}h; nothing hidden. Crawler likely broken for these shops")
    except Exception:
        pass

    free = shutil.disk_usage(_paths.ROOT_S).free / 1e9
    if free < 1:
        problems.append(f'Only {free:.2f} GB free on the repository disk')

    if not no_http:
        from pipeline import verify_site
        res = verify_site()
        bad = {p: c for p, c in res.items() if c != 200}
        if bad:
            time.sleep(20)
            res = verify_site()
            bad = {p: c for p, c in res.items() if c != 200}
        if bad:
            problems.append('Site/API not 200: ' + ', '.join(f'{p} -> {c or "no response"}' for p, c in bad.items()))
    else:
        # reuse the last pipeline verify result
        v = (st.get('runs') or [{}])[-1].get('verify') or {}
        bad = {p: c for p, c in v.items() if c != 200}
        if bad:
            problems.append('Site/API not 200 at last run: ' + ', '.join(f'{p} -> {c}' for p, c in bad.items()))

    # Facet recall monitor (tools/facet_recall_check.py): recall < 90% or coverage drop > 10% -> alert line here.
    try:
        fr_lines = (LOGS / 'FACET_RECALL_ALERT').read_text().strip().splitlines()
        for ln in fr_lines[1:]:
            if ln.startswith('- '):
                problems.append('Facet ' + ln[2:])
    except Exception:
        pass

    now = dt.datetime.now().astimezone().isoformat(timespec='seconds')
    # Per-shop freshness flags (tools/shop_freshness.py). Informational: reported, never an alert by itself.
    stale_note = ''
    try:
        stale_note = (LOGS / 'STALE_SHOPS').read_text().splitlines()[0]
    except Exception:
        pass
    (LOGS / 'health.json').write_text(json.dumps({'at': now, 'ok': not problems, 'problems': problems,
                                                  'staleShops': stale_note or None}, indent=1))
    if problems:
        text = f'HEALTH_ALERT {now} bitcoinlistings test-site pipeline\n' + '\n'.join(f'- {p}' for p in problems) + \
               '\nLogs: logs/pipeline.log, pipeline_state.json\n'
        MARKER.write_text(text)
        print(text, end='')
        return 1
    if MARKER.exists():
        MARKER.unlink()
    cap_note = ' | note: test project over Hobby 12-function cap (prod mirror continues)' if cap_blocked else ''
    print(f"OK {now} last refresh {last} ({a:.1f}h ago), deploy failures in a row: {st.get('consecutiveDeployFailures', 0)}"
          + cap_note
          + (f" | note: {stale_note} (logs/STALE_SHOPS)" if stale_note else ''))
    return 0

if __name__ == '__main__':
    sys.exit(main())
