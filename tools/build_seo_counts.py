#!/usr/bin/env python3
"""Exact product counts per shop for SEO text (zero AI, local files only).
Counts unique product URLs (path) per shop from app/public/ps shards; the index `count` in meta.json also
holds duplicates and collection rows, so it must not be quoted. Writes app/data/seo-counts.json."""
import json, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUB = os.path.join(ROOT, 'app', 'public')
OUT = os.path.join(ROOT, 'app', 'data', 'seo-counts.json')
def count_store(root, by_title=False):
    PS = os.path.join(PUB, root)
    meta = json.load(open(os.path.join(PS, 'meta.json')))
    size = meta['shardSize']
    shards = {}
    def shard(i):
        if i not in shards:
            shards[i] = json.load(open(os.path.join(PS, 'p', f'{i}.json')))
        return shards[i]
    counts = {}
    for s in meta['shops']:
        seen = set()
        for g in range(s['start'] + (s.get('catn') or 0), s['start'] + s['count']):
            row = shard(g // size)[g % size]
            path = row[1]
            if path: seen.add((row[0], path) if by_title else path)
        counts[s['id']] = len(seen)
        if len(shards) > 6:
            for k in list(shards)[:-3]: shards.pop(k)
    return meta.get('builtAt'), counts

built, counts = count_store('ps')
_, es = count_store('es', by_title=True)
json.dump({'builtAt': built, 'shops': counts, 'esim': es}, open(OUT, 'w'), separators=(',', ':'))
print('shops', len(counts), 'total', sum(counts.values()), 'esim shops', len(es), 'esim total', sum(es.values()))
