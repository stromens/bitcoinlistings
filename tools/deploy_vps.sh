#!/usr/bin/env bash
# Deploy the site to a plain Linux VPS as an atomic release.
# Builds a standalone Next.js bundle (search snapshot -> prisma generate -> next build,
# standalone output) from a snapshot of app/ taken under the pipeline lock, uploads it over ssh
# (tar; the box has no rsync), switches the /srv/bls/current symlink atomically and restarts the
# systemd instances bls@3000 + bls@3001 (rolling restart) behind nginx. Keeps the last 3 releases for rollback. Never touches DNS. Not wired into the scheduler.
# The VPS side (systemd units, nginx/Caddy config) lives in tools/vps/.
#
# Usage:
#   tools/deploy_vps.sh                 # snapshot + build + upload + switch + restart + smoke test
#   tools/deploy_vps.sh --no-build      # reuse the last local standalone build (/tmp/bls-vps/build)
#   tools/deploy_vps.sh --list          # list releases on the VPS, mark current
#   tools/deploy_vps.sh --rollback [REL]# switch current to REL (default: previous release) + restart
# Env: VPS_HOST (required), VPS_USER (default ubuntu), VPS_KEY (path to your ssh key, required)
set -euo pipefail
ROOT="${BLS_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
APP=$ROOT/app
LOCK=$ROOT/logs/.pipeline.lock
WORK=${BLS_DEPLOY_WORK:-/tmp/bls-vps}   # scratch space for the build
BUILD=$WORK/build
DIST=.next-vps
VPS_HOST=${VPS_HOST:?set VPS_HOST}
VPS_USER=${VPS_USER:-ubuntu}
VPS_KEY=${VPS_KEY:?set VPS_KEY (path to the ssh private key)}
SSH=(ssh -i "$VPS_KEY" -o StrictHostKeyChecking=accept-new -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=15 "$VPS_USER@$VPS_HOST")
REMOTE=/srv/bls
KEEP=3
log(){ echo "[deploy_vps $(date +%H:%M:%S)] $*"; }
remote(){ "${SSH[@]}" "$@"; }


smoke(){
  remote 'ok=1; for p in / "/search?q=ssd" /shops /robots.txt /sitemap.xml; do
      # stage 2 (HTTPS): port 80 answers 308 -> https; then test https on 443 via local resolve
      c=$(curl -s -o /dev/null -w "%{http_code}" -H "Host: bitcoinlistings.org" "http://127.0.0.1$p")
      if [ "$c" = 308 ] || [ "$c" = 301 ]; then c=$(curl -s -o /dev/null -w "%{http_code}" --resolve bitcoinlistings.org:443:127.0.0.1 "https://bitcoinlistings.org$p"); fi
      echo "  $p $c"; [ "$c" = 200 ] || ok=0; done; exit $((1-ok))'
}

case "${1:-}" in
  --list)
    remote "cd $REMOTE/releases && cur=\$(basename \$(readlink -f $REMOTE/current 2>/dev/null) 2>/dev/null); for d in \$(ls -1 | sort); do [ \"\$d\" = \"\$cur\" ] && echo \"* \$d (current)\" || echo \"  \$d\"; done"; exit 0;;
  --rollback)
    remote "set -e; cd $REMOTE/releases; cur=\$(basename \$(readlink -f $REMOTE/current));
      tgt='${2:-}'; if [ -z \"\$tgt\" ]; then tgt=\$(ls -1 | sort | awk -v c=\"\$cur\" '\$0<c' | tail -1); fi
      [ -n \"\$tgt\" ] && [ -d \"\$tgt\" ] || { echo 'no rollback target'; exit 1; }
      ln -sfn $REMOTE/releases/\$tgt $REMOTE/current.tmp && mv -T $REMOTE/current.tmp $REMOTE/current
      sudo /usr/local/sbin/bls-restart; sleep 2; echo \"rolled back: \$cur -> \$tgt\""
    smoke; exit $?;;
esac

# 1. snapshot the app source under the pipeline lock
mkdir -p "$WORK"
if [ "${1:-}" != "--no-build" ]; then
if [ "${BLS_PIPELINE_LOCK_HELD:-}" = 1 ]; then LOCKCMD=(); else LOCKCMD=(flock -w 7200 "$LOCK"); fi
"${LOCKCMD[@]}" bash -c "
  set -e
  rm -rf '$BUILD.new'; mkdir -p '$BUILD.new'
  tar -C '$APP' -cf - --exclude=./node_modules --exclude=./.next --exclude='./.next-*' --exclude=./tmp \
     --exclude='./.env*' --exclude=./check_db.js --exclude='*.xlsx' --exclude=./scripts . | tar -C '$BUILD.new' -xf -
"
fi
REL=$(date +%Y%m%d-%H%M%S)
if [ "${1:-}" != "--no-build" ] || [ ! -f "$BUILD/$DIST/standalone/server.js" ]; then
  # keep node_modules from the previous local build if the lockfile is unchanged
  if [ -d "$BUILD/node_modules" ] && cmp -s "$BUILD/package-lock.json" "$BUILD.new/package-lock.json"; then
    mv "$BUILD/node_modules" "$BUILD.new/node_modules"
  fi
  rm -rf "$BUILD"; mv "$BUILD.new" "$BUILD"
  if [ ! -d "$BUILD/node_modules" ]; then
    (cd "$BUILD" && npm install --legacy-peer-deps --no-audit --no-fund >/dev/null)
  fi
  # 2. build from the locked snapshot
  bash -c "
    set -e; cd '$BUILD'
    export NEXT_DIST_DIR=$DIST NEXT_OUTPUT_MODE=standalone NEXT_TELEMETRY_DISABLED=1
    npx tsx search-build/build-search-snapshot.ts
    npx prisma generate >/dev/null
    npx next build > '$WORK/build.log' 2>&1 || { tail -40 '$WORK/build.log'; exit 1; }
  "
  log "build ok"
else
  log "reusing last local build"
fi
SA=$BUILD/$DIST/standalone
[ -f "$SA/server.js" ] || { echo "standalone server.js missing"; exit 1; }
rm -rf "$SA/$DIST/static"; mkdir -p "$SA/$DIST"; cp -a "$BUILD/$DIST/static" "$SA/$DIST/static"
echo "$REL" > "$SA/RELEASE"
cp "$BUILD/package-lock.json" "$SA/.package-lock.json" 2>/dev/null || true

# 3. upload to a new release dir
log "upload release $REL"
remote "mkdir -p $REMOTE/releases/$REL.tmp && rm -rf $REMOTE/releases/$REL.tmp/*"
tar -C "$SA" -cf - . | gzip -1 | remote "tar -C $REMOTE/releases/$REL.tmp -xzf -"
remote "set -e; cd $REMOTE/releases; mv $REL.tmp $REL
  sudo chown -R bls:bls $REL; sudo chmod -R u+rwX,g+rX,o-rwx $REL
  sudo test -f $REL/server.js"

# 4. atomic switch + restart, auto-rollback if the smoke test fails
PREV=$(remote "basename \$(readlink -f $REMOTE/current 2>/dev/null) 2>/dev/null || true")
remote "ln -sfn $REMOTE/releases/$REL $REMOTE/current.tmp && mv -T $REMOTE/current.tmp $REMOTE/current && sudo /usr/local/sbin/bls-restart"
sleep 5
if smoke; then
  log "release $REL live on the VPS (previous: ${PREV:-none})"
else
  log "smoke test FAILED"
  if [ -n "$PREV" ] && [ "$PREV" != "$REL" ]; then
    remote "ln -sfn $REMOTE/releases/$PREV $REMOTE/current.tmp && mv -T $REMOTE/current.tmp $REMOTE/current && sudo /usr/local/sbin/bls-restart"
    log "rolled back to $PREV"
  fi
  exit 1
fi

# 5. keep the last $KEEP releases (never delete current)
remote "cd $REMOTE/releases; cur=\$(basename \$(readlink -f $REMOTE/current)); ls -1 | grep -v '\.tmp\$' | sort | head -n -$KEEP | while read d; do [ \"\$d\" = \"\$cur\" ] || rm -rf -- \"\$d\"; done; ls -1"
