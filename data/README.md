# data/

Crawl inputs and outputs live here and are not part of the repository. The pipeline in `tools/` reads and writes:

- `listings_snapshot.json`: the list of shops (see `listings_snapshot.example.json` for the shape)
- `curated/`, `excluded_ids.json`, `crawl_despite_robots.json`, `affiliate_links.json`: optional local overrides
- `favicons.json`, `shop-icons.json`, `giftcards-cache/`: caches

The pipeline also writes `crawl/` (per-shop catalogs) and `app/data/*.json` plus `app/public/ps/` (search index shards).
Files under `app/data` in this repository are empty placeholders so the app type-checks; `tools/build_index.py` regenerates them.
