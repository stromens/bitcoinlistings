# Third-party material

- `app/lib/og/fonts/*.ttf`: Liberation Sans, SIL Open Font License 1.1 (http://scripts.sil.org/OFL).
- `app/lib/search/xlang-dict.json`, `app/lib/search/xterms.json`: term lists derived from Wiktionary data
  (via kaikki.org), licensed CC BY-SA. Regenerate with `tools/build_xlang.py` and `tools/build_xterms.py`.
- Visitor-country lookup in `tools/vps/nginx-bls-cache.conf` uses the DB-IP Lite country database (CC BY 4.0).
