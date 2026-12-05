#!/bin/bash
# Daily: rotate logs (>5 MB, keep 6 gz), trim /tmp/bls scratch. Never touches data or crawl/.
ROOT="${BLS_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "$ROOT/logs" || exit 0
for f in *.log; do
  [ -f "$f" ] || continue
  if [ "$(stat -c %s "$f")" -gt 5000000 ]; then
    for i in 5 4 3 2 1; do [ -f "$f.$i.gz" ] && mv -f "$f.$i.gz" "$f.$((i+1)).gz"; done
    gzip -c "$f" > "$f.1.gz" && : > "$f"
    rm -f "$f.7.gz"
    echo "$(date -Is) rotated $f"
  fi
done
# crawler append-only log in /tmp
J=/tmp/bls/product_refresh.jsonl
[ -f "$J" ] && [ "$(stat -c %s "$J")" -gt 20000000 ] && tail -n 20000 "$J" > "$J.tmp" && mv "$J.tmp" "$J"
find /tmp/bls -maxdepth 1 -name 'daily-src*.tgz' -mmin +120 -delete 2>/dev/null
echo "$(date -Is) housekeeping done; disk free: $(df -h "$ROOT" | awk 'NR==2{print $4}')"
