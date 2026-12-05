# Bitcoin Listings shop badge: browser extension prototype (Manifest V3)

On a shop domain that is listed on bitcoinlistings.org, this extension shows a small high-contrast badge in the
bottom-right corner. The badge links to that shop's page, `https://bitcoinlistings.org/shop/<slug>`, and carries the
shop's payment badges (Lightning gold, On-chain navy). Nothing is sent anywhere; the badge is drawn from the bundled
`shops.json`. The × hides the badge for the current page.

## Files
- `manifest.json`: MV3 manifest. No permissions are requested. The content script runs on all http/https pages and
  does nothing unless the host is in `shops.json`.
- `content.js`: looks up `location.hostname` (and its parent domains, so `shop.example.com` matches `example.com`)
  in `shops.json` and draws the badge.
- `shops.json`: domain → `{slug, name, pay}`. Built by `python3 tools/build_prototypes.py` (zero AI tokens).
- `icon48.png`, `icon128.png`: extension icons.

## Load unpacked (Chrome / Chromium / Edge / Brave)
1. Open `chrome://extensions`.
2. Turn on **Developer mode** (top right).
3. Click **Load unpacked** and choose this `extension/` folder.
4. Open any shop listed in `shops.json`, for example `https://store.bitcoinmagazine.com/`. The badge appears
   bottom-right.

## Refresh the shop list
`cd /workspace/bitcoinlistings-search && python3 tools/build_prototypes.py`, then reload the extension in
`chrome://extensions`.
