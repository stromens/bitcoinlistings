#!/usr/bin/env bash
# Switch the VPS from plain HTTP (stage 1) to HTTPS (stage 2).
# Run it AFTER the DNS change (A/AAAA for your domain + www -> the VPS, or Cloudflare proxied to that
# origin). Does NOT change DNS.
# Env: VPS_HOST (IPv4, required), VPS_HOST6 (IPv6, optional), VPS_USER (default ubuntu),
#      VPS_KEY (path to the ssh private key, required)
#
#   tools/vps/enable_https.sh            # check DNS, get Let's Encrypt cert (HTTP-01), enable HTTPS, test
#   tools/vps/enable_https.sh --force    # skip the DNS check (e.g. Cloudflare proxy hides the origin IP)
#   tools/vps/enable_https.sh --staging  # use the Let's Encrypt staging CA (test, untrusted cert)
#   tools/vps/enable_https.sh --revert   # go back to stage 1 (plain HTTP on :80)
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
KEY=${VPS_KEY:?set VPS_KEY (path to the ssh private key)}
VPS4=${VPS_HOST:?set VPS_HOST}
VPS6=${VPS_HOST6:-none}
VPS_USER=${VPS_USER:-ubuntu}
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=accept-new -o BatchMode=yes -o ConnectTimeout=20 "$VPS_USER@$VPS4")
FORCE=0; STAGING=""
remote(){ "${SSH[@]}" "$@"; }
doh(){ curl -s -H 'accept: application/dns-json' "https://cloudflare-dns.com/dns-query?name=$1&type=$2" | python3 -c 'import json,sys
d=json.load(sys.stdin); print(" ".join(a["data"] for a in d.get("Answer",[]) if a["type"] in (1,28)))'; }

if [ "${1:-}" = "--revert" ]; then
  remote "sudo cp /etc/nginx/bls-stage1.conf /etc/nginx/sites-available/bitcoinlistings.conf; sudo nginx -t && sudo systemctl reload nginx && echo reverted-to-stage1"
  exit 0
fi
for a in "$@"; do [ "$a" = "--force" ] && FORCE=1; [ "$a" = "--staging" ] && STAGING="--staging"; done

echo "== DNS (public resolver)"
A4=$(doh bitcoinlistings.org A); W4=$(doh www.bitcoinlistings.org A); A6=$(doh bitcoinlistings.org AAAA)
echo "  bitcoinlistings.org A: ${A4:-none}  AAAA: ${A6:-none}"
echo "  www.bitcoinlistings.org A: ${W4:-none}"
if [ $FORCE = 0 ]; then
  bad=0
  grep -qE "$VPS4|$VPS6" <<<"$A4 $A6" || { echo "  !! bitcoinlistings.org does not point to the VPS"; bad=1; }
  grep -qE "$VPS4|$VPS6" <<<"$W4" || { echo "  !! www.bitcoinlistings.org does not point to the VPS (a CNAME to Vercel must be replaced by A/AAAA to the VPS)"; bad=1; }
  [ $bad = 0 ] || { echo "Change DNS first, or rerun with --force"; exit 2; }
fi

echo "== upload stage configs to the VPS"
remote "mkdir -p \$HOME/bls-vps-conf"
scp -q -i "$KEY" "$HERE/nginx-bitcoinlistings-stage1.conf" "$HERE/nginx-bitcoinlistings-stage2-https.conf" $VPS_USER@$VPS4:/home/$VPS_USER/bls-vps-conf/

echo "== certbot + certificate (HTTP-01 via /var/www/letsencrypt)"
remote "set -e
  sudo cp \$HOME/bls-vps-conf/nginx-bitcoinlistings-stage1.conf /etc/nginx/bls-stage1.conf
  command -v certbot >/dev/null || sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq certbot >/dev/null
  sudo mkdir -p /var/www/letsencrypt
  sudo certbot certonly --webroot -w /var/www/letsencrypt -d bitcoinlistings.org -d www.bitcoinlistings.org \
     --non-interactive --agree-tos --register-unsafely-without-email --keep-until-expiring $STAGING
  sudo test -f /etc/letsencrypt/options-ssl-nginx.conf || printf 'ssl_session_cache shared:le_nginx_SSL:10m;\nssl_session_timeout 1440m;\nssl_session_tickets off;\nssl_protocols TLSv1.2 TLSv1.3;\nssl_prefer_server_ciphers off;\n' | sudo tee /etc/letsencrypt/options-ssl-nginx.conf >/dev/null
  sudo cp \$HOME/bls-vps-conf/nginx-bitcoinlistings-stage2-https.conf /etc/nginx/sites-available/bitcoinlistings.conf
  sudo nginx -t
  sudo systemctl reload nginx
  sudo systemctl enable --now certbot.timer >/dev/null 2>&1 || true
  echo 'renewal dry-run:'; sudo certbot renew --dry-run 2>&1 | tail -2
"
echo "== test"
remote "curl -s -o /dev/null -w '  https apex via local resolve: %{http_code}\n' --resolve bitcoinlistings.org:443:127.0.0.1 https://bitcoinlistings.org/ -k
  curl -s -o /dev/null -w '  https www -> %{http_code} %{redirect_url}\n' --resolve www.bitcoinlistings.org:443:127.0.0.1 https://www.bitcoinlistings.org/x?y=1 -k
  curl -s -o /dev/null -w '  http apex -> %{http_code} %{redirect_url}\n' -H 'Host: bitcoinlistings.org' http://127.0.0.1/x?y=1"
