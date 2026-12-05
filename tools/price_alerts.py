#!/usr/bin/env python3
"""Price-drop alert prototype (admin-only). Zero AI tokens, no email is ever sent.

Watches live in data/prototypes/alerts_watches.json (added with `follow`). Each run:
  1. finds the watched product in the current product store (app/public/ps) by shop + path (+ title),
  2. converts its current shop price to sats with current BTC rates,
  3. if sats fell by at least --threshold % (default 3) versus the baseline, appends an alert to
     logs/price_alert_emails.log (the "email": prototype only, written to the log, never sent) and resets the
     baseline to the new sats so the same drop is not alerted twice,
  4. writes app/data/prototypes/alerts.json, which the admin-only /alerts pages render.

Usage:
  python3 tools/price_alerts.py follow --shop <shop-slug-or-id> --path <stored path> [--title T] --email <test address>
  python3 tools/price_alerts.py run [--threshold 3]
  python3 tools/price_alerts.py list
  python3 tools/price_alerts.py simulate-drop <watch-slug> <pct>   # test only: records a synthetic earlier baseline
"""
from __future__ import annotations
import argparse, hashlib, json, re, sys, unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from proto_catalog import Catalog, sats_of, fetch_rates, now_iso, ROOT, APP

WATCHES = ROOT / 'data' / 'prototypes' / 'alerts_watches.json'
OUT = APP / 'data' / 'prototypes' / 'alerts.json'
EMAIL_LOG = ROOT / 'logs' / 'price_alert_emails.log'
WALLET_RE = re.compile(r"\b(ledger|trezor|coldcard|bitbox\d*|seedsigner\+?|tapsigner|hardware[ -]?wallets?|onekey|keystone|jade (plus|core)|blockstream jade|ngrave|coolwallet|safepal|ellipal)\b", re.I)
TEST_EMAIL_RE = re.compile(r'@(example\.(com|org|net)|invalid|localhost|test)$', re.I)


def slugify(s: str) -> str:
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode()
    s = re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
    return s[:70].strip('-')


def load_watches() -> dict:
    if WATCHES.exists():
        return json.load(open(WATCHES))
    return {'dropThresholdPct': 3, 'watches': []}


def save_watches(d: dict) -> None:
    WATCHES.parent.mkdir(parents=True, exist_ok=True)
    WATCHES.write_text(json.dumps(d, ensure_ascii=False, indent=1))


def shop_id_for(c: Catalog, ref: str) -> str | None:
    if ref in c.shop_idx:
        return ref
    for sid, slug in c.slugs.items():
        if slug == ref and sid in c.shop_idx:
            return sid
    return None


def current(c: Catalog, w: dict, rates: dict):
    gid = c.gid_for(w['shop'], w['path'], w['title'])
    if gid is None:
        return None
    r = c.rec(gid)
    sats = sats_of(c.amount(gid), c.currency(gid), rates)
    return {'gid': gid, 'price': r[3] or '', 'cur': c.currency(gid), 'stock': r[5] or '', 'path': r[1] or '',
            'img': c.image_url(gid), 'sats': int(round(sats)) if sats else None}


def cmd_follow(args):
    c = Catalog()
    sid = shop_id_for(c, args.shop)
    if not sid:
        raise SystemExit(f'unknown shop {args.shop}')
    si = c.shop_idx[sid]
    hits = [g for g in range(len(c.recs)) if c.recs[g][6] == si and (c.recs[g][1] or '') == args.path and (not args.title or c.recs[g][0] == args.title)]
    if len(hits) != 1 and args.title:
        hits = [g for g in range(len(c.recs)) if c.recs[g][6] == si and c.recs[g][0] == args.title]
    if len(hits) != 1:
        raise SystemExit(f'product not found or ambiguous ({len(hits)} matches); pass --title')
    if WALLET_RE.search(c.rec(hits[0])[0] or ''):
        raise SystemExit('hardware wallets are excluded from alerts (the maintainer, 2026-12-03)')
    if not TEST_EMAIL_RE.search(args.email or ''):
        raise SystemExit('prototype: only test addresses (@example.com/.org/.net, .invalid, .localhost, .test) are allowed')
    rates = fetch_rates()['rates']
    gid = hits[0]
    r = c.rec(gid)
    sats = sats_of(c.amount(gid), c.currency(gid), rates)
    if not sats:
        raise SystemExit('product has no usable price/currency')
    d = load_watches()
    shop_slug = c.shop_slug(sid)
    h = hashlib.sha1(f'{sid}|{r[1]}|{r[0]}'.encode()).hexdigest()[:6]
    slug = f"{shop_slug}-{slugify(r[0])}-{h}".strip('-')
    for w in d['watches']:
        if w['slug'] == slug and w['email'].lower() == args.email.lower():
            print('already following', slug)
            return
    now = now_iso()
    d['watches'].append({
        'slug': slug, 'shop': sid, 'shopSlug': shop_slug, 'title': r[0] or '', 'path': r[1] or '', 'img': c.image_url(gid),
        'email': args.email, 'createdAt': now,
        'baselineSats': int(round(sats)), 'baselinePrice': r[3] or '', 'baselineCur': c.currency(gid), 'baselineAt': now,
        'events': [],
    })
    save_watches(d)
    print('following', slug, 'baseline', int(round(sats)), 'sats')


def cmd_run(args):
    c = Catalog()
    d = load_watches()
    thr = args.threshold if args.threshold is not None else d.get('dropThresholdPct', 3)
    d['dropThresholdPct'] = thr
    rates_info = fetch_rates()
    rates = rates_info['rates']
    now = now_iso()
    out_watches, alerts = [], 0
    for w in d['watches']:
        cur = current(c, w, rates)
        rec = dict(w)
        if cur is None or cur['sats'] is None:
            rec.update(status='missing', lastSats=None, lastPrice='', lastCur='', lastCheckedAt=now)
            out_watches.append(rec)
            continue
        rec.update(status='watching', lastSats=cur['sats'], lastPrice=cur['price'], lastCur=cur['cur'], lastCheckedAt=now,
                   path=cur['path'] or w['path'], img=cur['img'] or w.get('img', ''))
        base = w.get('baselineSats') or 0
        if base > 0 and cur['stock'] != 'out':
            pct = (base - cur['sats']) / base * 100
            if pct >= thr:
                ev = {'at': now, 'type': 'drop', 'satsBefore': base, 'satsAfter': cur['sats'], 'pct': round(pct, 1),
                      'priceBefore': w.get('baselinePrice', ''), 'priceAfter': cur['price'], 'cur': cur['cur']}
                if w.get('simulatedBaseline'):
                    ev['testData'] = True
                w.setdefault('events', []).append(ev)
                rec['events'] = w['events']
                tag = ' [TEST DATA: simulated baseline]' if ev.get('testData') else ''
                line = (f"{now}\tALERT (log only, not sent){tag}\tto={w['email']}\twatch=/alerts/{w['slug']}\t"
                        f"product={w['title']}\tshop={w['shopSlug']}\t"
                        f"sats {base:,} -> {cur['sats']:,} (-{pct:.1f}%)\tprice {w.get('baselinePrice','')} -> {cur['price']} {cur['cur']}\n")
                EMAIL_LOG.parent.mkdir(parents=True, exist_ok=True)
                with open(EMAIL_LOG, 'a') as f:
                    f.write(line)
                w.update(baselineSats=cur['sats'], baselinePrice=cur['price'], baselineCur=cur['cur'], baselineAt=now)
                rec.update(baselineSats=cur['sats'], baselinePrice=cur['price'], baselineCur=cur['cur'], baselineAt=now)
                alerts += 1
        out_watches.append(rec)
    save_watches(d)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({'updatedAt': now, 'dropThresholdPct': thr, 'btcUsd': rates_info['usd'],
                               'ratesSource': rates_info['source'], 'watches': out_watches}, ensure_ascii=False, indent=1))
    print(f'checked {len(out_watches)} watches, {alerts} drop alerts logged to {EMAIL_LOG}')


def cmd_list(args):
    d = load_watches()
    for w in d['watches']:
        print(w['slug'], '|', w['email'], '| baseline', w['baselineSats'], 'sats | events', len(w.get('events', [])))


def cmd_simulate(args):
    """Test only: pretend the baseline was <pct>% higher, so the next run sees a drop. Marked as test data."""
    d = load_watches()
    for w in d['watches']:
        if w['slug'] == args.slug:
            w['baselineSats'] = int(round(w['baselineSats'] * (1 + args.pct / 100)))
            w['simulatedBaseline'] = True
            save_watches(d)
            print('simulated baseline', w['baselineSats'])
            return
    raise SystemExit('no such watch')


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    f = sub.add_parser('follow')
    f.add_argument('--shop', required=True)
    f.add_argument('--path', default='')
    f.add_argument('--title')
    f.add_argument('--email', required=True)
    r = sub.add_parser('run')
    r.add_argument('--threshold', type=float)
    sub.add_parser('list')
    s = sub.add_parser('simulate-drop')
    s.add_argument('slug')
    s.add_argument('pct', type=float)
    a = ap.parse_args()
    {'follow': cmd_follow, 'run': cmd_run, 'list': cmd_list, 'simulate-drop': cmd_simulate}[a.cmd](a)


if __name__ == '__main__':
    main()
