#!/usr/bin/env python3
"""Run another pipeline script unchanged while counting its outbound HTTP requests.

Usage: run_counted.py STATS_JSON SCRIPT.py [args...]
Wraps curl_cffi and requests Session.request (no behaviour change) so the
orchestrator can log real request counts per run and per host. No AI.
"""
from __future__ import annotations
import json, os, runpy, sys, threading, time
from collections import Counter
from urllib.parse import urlparse

stats_path, script, *rest = sys.argv[1:]
lock = threading.Lock()
hosts: Counter = Counter()
statuses: Counter = Counter()
t0 = time.time()

def _wrap(cls):
    orig = cls.request
    def request(self, method, url, *a, **kw):
        h = urlparse(str(url)).netloc.lower()
        try:
            r = orig(self, method, url, *a, **kw)
        except Exception:
            with lock:
                hosts[h] += 1; statuses['error'] += 1
            raise
        with lock:
            hosts[h] += 1; statuses[str(getattr(r, 'status_code', '?'))[:1] + 'xx'] += 1
        return r
    cls.request = request

try:
    from curl_cffi import requests as _cr
    _wrap(_cr.Session)
except Exception:
    pass
try:
    import requests as _rq
    _wrap(_rq.Session)
except Exception:
    pass

def dump():
    total = sum(hosts.values())
    top = hosts.most_common(15)
    json.dump({'script': os.path.basename(script), 'args': rest, 'seconds': round(time.time() - t0, 1),
               'requests': total, 'hosts': len(hosts), 'maxPerHost': top[0][1] if top else 0,
               'topHosts': top, 'statuses': dict(statuses)}, open(stats_path, 'w'), indent=1)

sys.argv = [script, *rest]
sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
code = 0
try:
    runpy.run_path(script, run_name='__main__')
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
finally:
    dump()
sys.exit(code)
