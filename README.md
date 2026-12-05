# bitcoinlistings

Product search across shops that accept bitcoin. Each listing shows whether the shop takes Lightning, on-chain, or both. Prices are shown in the shop's currency with sats and an approximate USD value.

The live site is https://bitcoinlistings.org. This repository holds its code. The shop list and crawl data are not included.

## Architecture

- **Crawler** (`tools/crawl*.py`, `tools/refresh_products.py`, `tools/shop_adapters.py`): reads public product pages and feeds of listed shops (Shopify, WooCommerce, Shopware and others). It sends an identified User-Agent and a delay between requests. Stock is taken only from the shop's own signals; if there is none it stays unknown.
- **Pipeline** (`tools/pipeline.py`, `tools/scheduler.py`): runs light and full refreshes, rebuilds the index, applies sanity gates and can deploy.
- **Browse classifier** (`tools/browse_tree.py`, `tools/browse_*_guard.py`, `tools/build_browse.py`, `tools/facet_*.py`): puts products into categories and facets with deterministic rules. No AI is used.
- **Web app** (`app/`): Next.js 13 (App Router), TypeScript, Tailwind. It serves search, browse, shop pages, gift cards, eSIMs, flights and hotels.
- **Database**: Postgres through Prisma (`app/prisma/schema.prisma`) for users, submissions, change requests and first-party stats. Product search reads generated JSON shards, not the database.
- **Deploy** (`tools/deploy_vps.sh`, `tools/vps/`): standalone build to a Linux VPS behind nginx or Caddy. Optional Vercel scripts are included.

## Run locally

Requirements: Node 20, npm, Python 3.11+, Postgres.

```
cp .env.example app/.env        # fill in DATABASE_URL, NEXTAUTH_SECRET, NEXTAUTH_URL
cd app
npm ci --legacy-peer-deps
npx prisma generate
npx prisma db push              # creates the tables
npm run dev                     # http://localhost:3000
```

Type-check: `cd app && ./node_modules/.bin/tsc --noEmit -p .`

A fresh checkout has no shops. The files in `app/data/` are empty placeholders, so the site starts with empty results. To fill them:

```
pip install curl_cffi beautifulsoup4 requests
cp data/listings_snapshot.example.json data/listings_snapshot.json   # then add your own shops
python3 tools/crawl.py
python3 tools/refresh_products.py
python3 tools/build_index.py
```

See `data/README.md` for the expected files. Tool paths default to this repository and can be changed with `BLS_ROOT`, `BLS_RESULTS_DIR` and `BLS_WORK_DIR`.

## Contributing

Issues and pull requests are welcome. Keep changes small and focused, run the type-check before opening a PR, and do not commit secrets, crawl output or personal data. Prices and stock must never be guessed: if a shop does not say, leave it unknown. Category and filter rules should be precise, and a rule that is often wrong is better removed.

## License

MIT, see `LICENSE`. Third-party material is listed in `NOTICE.md`.
