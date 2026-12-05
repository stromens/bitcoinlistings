#!/bin/bash
# Keeps tools/scheduler.py alive forever (restart with backoff). Single instance via flock.
ROOT="${BLS_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
LOGDIR=$ROOT/logs
[ -f "$LOGDIR/PAUSED" ] && exit 0
mkdir -p "$LOGDIR"
exec 8>"$LOGDIR/.supervisor.lock"
flock -n 8 || exit 0
echo $$ > "$LOGDIR/supervisor.pid"
export TZ=Europe/Stockholm
delay=10
while true; do
  start=$(date +%s)
  echo "$(date -Is) supervisor: starting scheduler" >> "$LOGDIR/scheduler.log"
  python3 "$ROOT/tools/scheduler.py" >> "$LOGDIR/scheduler.log" 2>&1 8>&-
  rc=$?
  ran=$(( $(date +%s) - start ))
  [ $ran -gt 600 ] && delay=10 || delay=$(( delay * 2 > 600 ? 600 : delay * 2 ))
  echo "$(date -Is) supervisor: scheduler exited rc=$rc after ${ran}s; restart in ${delay}s" >> "$LOGDIR/scheduler.log"
  sleep $delay
done
