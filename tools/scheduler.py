#!/usr/bin/env python3
"""Wall-clock scheduler for the test-site pipeline. No AI, no cron needed.

Polls every 30s against the real clock (survives box suspend/resume, unlike one
long sleep):
  - full pass  daily at 04:10 Europe/Stockholm, or ASAP if the last full start
               is more than 26h ago (missed because the box was down)
  - light pass every LIGHT_MINUTES (Shopify + WooCommerce), not during a full
  - health check every 30 min (writes/clears logs/HEALTH_ALERT)
  - housekeeping daily: log rotation, /tmp/bls cleanup
Restarts itself when its own file changes. Supervised by tools/supervise.sh.
"""
from __future__ import annotations
import _paths  # noqa: E402
import datetime as dt, json, os, subprocess, sys, time
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(_paths.ROOT_S)
LOGS = ROOT / 'logs'
SCHED = LOGS / 'scheduler_state.json'
PIDFILE = LOGS / 'scheduler.pid'
TZ = ZoneInfo('Europe/Stockholm')
FULL_AT = (4, 10)
LIGHT_MINUTES = int(os.environ.get('BLS_LIGHT_MINUTES', '60'))
HEALTH_MINUTES = 30
PY = sys.executable or 'python3'
SELF_MTIME = Path(__file__).stat().st_mtime

def log(m: str) -> None:
    print(f'{dt.datetime.now(TZ).isoformat(timespec="seconds")} {m}', flush=True)

def load() -> dict:
    try:
        return json.loads(SCHED.read_text())
    except Exception:
        return {}

def save(s: dict) -> None:
    SCHED.write_text(json.dumps(s, indent=1))

def ts(s: dict, k: str) -> float:
    return float(s.get(k, 0))

def spawn(args: list[str]) -> subprocess.Popen:
    out = (LOGS / 'pipeline.stdout.log').open('a')
    return subprocess.Popen([PY, *args], cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                            env={**os.environ, 'TZ': 'Europe/Stockholm'})

def main() -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    PIDFILE.write_text(str(os.getpid()))
    log(f'scheduler start pid={os.getpid()} full {FULL_AT[0]:02d}:{FULL_AT[1]:02d} daily, light every {LIGHT_MINUTES} min')
    child: subprocess.Popen | None = None
    child_mode = ''
    while True:
        s = load()
        nowt = time.time()
        local = dt.datetime.now(TZ)
        if child and child.poll() is not None:
            log(f'{child_mode} pass exited rc={child.returncode}')
            if child.returncode == 75:
                # skipped on the pipeline lock: retry in 10 min, not a day (full) or an hour (light)
                if child_mode == 'full':
                    s['fullRetryAt'] = nowt + 600; save(s)
                    log('full pass skipped (lock held); retrying in 10 min')
                elif child_mode == 'light':
                    s['lightRetryAt'] = nowt + 600; save(s)
                    log('light pass skipped (lock held); retrying in 10 min')
            child = None
        if child is None:
            today_slot = local.replace(hour=FULL_AT[0], minute=FULL_AT[1], second=0, microsecond=0).timestamp()
            full_due = ((nowt >= today_slot and ts(s, 'lastFullStart') < today_slot) or nowt - ts(s, 'lastFullStart') > 26 * 3600
                        or (ts(s, 'fullRetryAt') and nowt >= ts(s, 'fullRetryAt')))
            light_due = nowt - ts(s, 'lastLightStart') >= LIGHT_MINUTES * 60
            light_due = light_due or (ts(s, 'lightRetryAt') and nowt >= ts(s, 'lightRetryAt'))
            if full_due:
                s['lastFullStart'] = s['lastLightStart'] = nowt
                s.pop('fullRetryAt', None); s.pop('lightRetryAt', None); save(s)
                child, child_mode = spawn([str(ROOT / 'tools' / 'pipeline.py'), 'full']), 'full'
                log('started full pass')
            elif light_due:
                s['lastLightStart'] = nowt; s.pop('lightRetryAt', None); save(s)
                child, child_mode = spawn([str(ROOT / 'tools' / 'pipeline.py'), 'light']), 'light'
                log('started light pass')
        if nowt - ts(s, 'lastHealth') >= HEALTH_MINUTES * 60:
            s['lastHealth'] = nowt; save(s)
            subprocess.run([PY, str(ROOT / 'tools' / 'health_check.py')], cwd=ROOT,
                           stdout=(LOGS / 'health.log').open('a'), stderr=subprocess.STDOUT)
        if nowt - ts(s, 'lastHousekeeping') >= 24 * 3600:
            s['lastHousekeeping'] = nowt; save(s)
            subprocess.run(['bash', str(ROOT / 'tools' / 'housekeeping.sh')], cwd=ROOT,
                           stdout=(LOGS / 'housekeeping.log').open('a'), stderr=subprocess.STDOUT)
        if child is None and Path(__file__).stat().st_mtime != SELF_MTIME:
            log('scheduler file changed; restarting')
            os.execv(PY, [PY, __file__])
        time.sleep(30)

if __name__ == '__main__':
    main()
