#!/bin/bash
# Idempotent: make sure the Python deps are installed and the supervisor/scheduler are running.
#   ensure_pipeline.sh          start the supervisor if it is not running
#   ensure_pipeline.sh --check  same, then run the health check (prints OK or the alert;
#                               exit 1 and logs/HEALTH_ALERT on hard failure)
# Call it from cron, a systemd timer or a CI job if you want the refresh to survive reboots.
ROOT="${BLS_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
LOGDIR=$ROOT/logs
# Hard pause: nothing restarts while logs/PAUSED exists.
[ -f "$LOGDIR/PAUSED" ] && exit 0
mkdir -p "$LOGDIR" /tmp/bls
export TZ="${TZ:-Europe/Stockholm}" PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

if ! python3 -c 'import curl_cffi, bs4, requests' 2>/dev/null; then
  echo "$(date -Is) installing python deps" >> "$LOGDIR/ensure.log"
  python3 -m pip install --user --quiet --break-system-packages curl_cffi beautifulsoup4 requests >> "$LOGDIR/ensure.log" 2>&1 \
    || python3 -m pip install --user --quiet curl_cffi beautifulsoup4 requests >> "$LOGDIR/ensure.log" 2>&1
fi

if ! pgrep -f '(^|[ /])tools/supervise\.sh( |$)' >/dev/null; then
  setsid nohup bash "$ROOT/tools/supervise.sh" >/dev/null 2>&1 < /dev/null &
  sleep 1
  echo "$(date -Is) started supervisor" >> "$LOGDIR/ensure.log"
fi

if [ "${1:-}" = "--check" ]; then
  SUP=$(pgrep -f '(^|[ /])tools/supervise\.sh( |$)' | head -1)
  SCH=$(pgrep -f '(^|[ /])tools/scheduler\.py( |$)' | head -1)
  echo "pipeline: supervisor $([ -n "$SUP" ] && echo "running (pid $SUP)" || echo DOWN), scheduler $([ -n "$SCH" ] && echo "running (pid $SCH)" || echo starting)"
  python3 "$ROOT/tools/health_check.py"
  exit $?
fi
exit 0
