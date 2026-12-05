#!/usr/bin/env bash
# Monthly refresh of the free DB-IP Lite country database used by nginx GeoIP2 (visitor country -> X-Vercel-Ip-Country).
# Free download, no account: https://db-ip.com/db/download/ip-to-country-lite (CC BY 4.0).
# Downloads into a temp file, validates it, and only then atomically replaces the live file and reloads nginx.
# If anything fails, the existing database is kept untouched. Installed on the VPS as /usr/local/sbin/bls-dbip-refresh,
# scheduled by /etc/cron.d/bls-dbip-refresh.
set -euo pipefail
DEST=/etc/nginx/geoip/dbip-country-lite.mmdb
LOG_TAG=bls-dbip-refresh
log() { logger -t "$LOG_TAG" -- "$*" 2>/dev/null || true; echo "$(date -Is) $*"; }

mkdir -p "$(dirname "$DEST")"
TMP=$(mktemp "$(dirname "$DEST")/.dbip-XXXXXX.mmdb")
trap 'rm -f "$TMP" "$TMP.gz"' EXIT

ok=""
for ym in "$(date -u +%Y-%m)" "$(date -u -d 'last month' +%Y-%m)"; do
  url="https://download.db-ip.com/free/dbip-country-lite-${ym}.mmdb.gz"
  if curl -fsSL --retry 3 --retry-delay 10 --max-time 300 -o "$TMP.gz" "$url" && gzip -dc "$TMP.gz" > "$TMP" 2>/dev/null; then
    ok="$ym"; break
  fi
  log "download failed: $url"
done
if [ -z "$ok" ]; then log "no DB-IP file downloaded; keeping existing $DEST"; exit 1; fi

# sanity: size and MaxMind DB metadata marker
size=$(stat -c %s "$TMP")
if [ "$size" -lt 1000000 ] || ! tail -c 200000 "$TMP" | grep -aq $'\xab\xcd\xefMaxMind.com'; then
  log "downloaded file $ok looks invalid (size $size); keeping existing $DEST"; exit 1
fi
if [ -f "$DEST" ] && cmp -s "$TMP" "$DEST"; then log "DB-IP $ok identical to installed file; nothing to do"; exit 0; fi

if [ -f "$DEST" ]; then cp -p "$DEST" "${DEST}.prev"; fi
chmod 644 "$TMP"
mv -f "$TMP" "$DEST"
if nginx -t >/dev/null 2>&1; then
  systemctl reload nginx && log "installed DB-IP Lite $ok and reloaded nginx"
else
  log "nginx -t failed after replacing DB; restoring previous database"
  if [ -f "${DEST}.prev" ]; then cp -p "${DEST}.prev" "$DEST"; fi
  exit 1
fi
