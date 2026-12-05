#!/bin/bash
# Is the refresh pipeline alive? Matches the supervisor however it was started:
#   bash tools/supervise.sh   (relative, from the repo dir; ensure_pipeline.sh / shell hook)
#   bash /path/to/repo/tools/supervise.sh   (absolute)
# Use THIS (or ensure_pipeline.sh --check) in watchdogs, not pgrep -f with the absolute path,
# which misses the relative form.
# Prints one line per component; exit 0 when the supervisor and scheduler run, else 1.
sup=$(pgrep -f '(^|[ /])tools/supervise\.sh( |$)' | tr '\n' ' ')
sch=$(pgrep -f '(^|[ /])tools/scheduler\.py( |$)' | tr '\n' ' ')
pip=$(pgrep -f '(^|[ /])tools/pipeline\.py (light|full)' | tr '\n' ' ')
echo "supervise.sh: ${sup:-DOWN}"
echo "scheduler.py: ${sch:-DOWN}"
echo "pipeline.py: ${pip:-idle}"
[ -f "${BLS_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}/logs/PAUSED" ] && echo "PAUSED file present"
[ -n "$sup" ] && [ -n "$sch" ]
