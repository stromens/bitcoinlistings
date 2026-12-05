#!/bin/bash
# Weekly re-index of the bitcoinlistings search. One command:  tools/reindex.sh
# Re-entrant: if it stops halfway, just run it again; finished steps are skipped (state in /tmp/bls/reindex/state.json).
# Read-only towards the live site (public API GETs only). Does NOT deploy; deploying is a separate step (see tools/deploy_vps.sh).
# Optional: run single steps, e.g.  tools/reindex.sh links build report
set -euo pipefail
export TZ=Europe/Stockholm
cd "${BLS_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
mkdir -p /tmp/bls/reindex
exec 9>/tmp/bls/reindex/lock
flock -n 9 || { echo "another reindex is running"; exit 1; }
python3 tools/reindex.py "$@" 2>&1 | tee -a /tmp/bls/reindex/last.log
echo "report: data/reindex_report.txt"
