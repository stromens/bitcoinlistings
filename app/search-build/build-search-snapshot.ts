// Deploy-time search snapshot (zero AI). Run before `next build` (tools/deploy_test_site.py + deploy_prod_site.py buildCommand):
//   npx tsx search-build/build-search-snapshot.ts
// Writes, next to the product index in public/ps/ (each file stamped with the data it was built from, and
// ignored at runtime when the stamp doesn't match - then the old path is used):
//   shopidx.v8      postings of the shop search index (lib/search/engine.ts), so a cold start skips tokenising
//                   every shop's catalogue text
//   shopprof.json   per-shop category profile + adult shops + product ids without a product URL
//   rank/<i>.json   ranking-only copy of p/<i>.json: [title, hasPath, hasPrice, shop, node, flags] (about 1/3 the bytes)
import fs from 'fs'
import path from 'path'
import v8 from 'v8'
import { DOCS, getIndex, INDEX_STAMP } from '../lib/listings'

const t0 = Date.now()
const ps = path.join(process.cwd(), 'public', 'ps')
if (!fs.existsSync(path.join(ps, 'meta.json'))) { console.log('search snapshot: no public/ps/meta.json, skipped'); process.exit(0) }
const meta = JSON.parse(fs.readFileSync(path.join(ps, 'meta.json'), 'utf8'))
const stamp: string = meta.builtAt

// 1. shop index postings
const idx = getIndex()
fs.writeFileSync(path.join(ps, 'shopidx.v8'), v8.serialize({ v: 2, stamp: INDEX_STAMP, postings: idx.snapshotPostings(), suggestTerms: idx.suggestTerms }))

// 2. rank shards + ids without a path
fs.mkdirSync(path.join(ps, 'rank'), { recursive: true })
const nopath: number[] = []
let n = 0
for (let i = 0; i < meta.shardCount; i++) {
  const fp = path.join(ps, 'p', `${i}.json`)
  if (!fs.existsSync(fp)) continue
  const recs = JSON.parse(fs.readFileSync(fp, 'utf8')) as unknown[][]
  const out = recs.map((r, j) => {
    if (!r || !r[1]) nopath.push(i * meta.shardSize + j)
    if (!r) return 0
    return [r[0] || '', r[1] ? 1 : 0, r[3] ? 1 : 0, r[6], r[7], r[8] || 0]
  })
  fs.writeFileSync(path.join(ps, 'rank', `${i}.json`), JSON.stringify({ s: stamp, r: out }))
  n += recs.length
}

// 3. per-shop category profile (from nodes.json) + adult shops
const starts: number[] = meta.shops.map((s: { start: number }) => s.start)
const shopOf = (id: number) => { let lo = 0, hi = starts.length - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (starts[m] <= id) lo = m; else hi = m - 1 } return lo }
const byShop = new Map<number, Map<number, number>>()
const nodesFp = path.join(ps, 'nodes.json')
if (fs.existsSync(nodesFp)) {
  const nodes = JSON.parse(fs.readFileSync(nodesFp, 'utf8')) as Record<string, number[]>
  for (const [nk, ids] of Object.entries(nodes)) for (const id of ids) {
    const si = shopOf(id); let m = byShop.get(si); if (!m) { m = new Map(); byShop.set(si, m) }
    m.set(+nk, (m.get(+nk) || 0) + 1)
  }
}
const adult: number[] = []
for (const [si, m] of byShop) { const c = m.get(0) || 0; if (c >= 50 && c / Math.max(1, meta.shops[si].count) >= 0.5) adult.push(si) }
fs.writeFileSync(path.join(ps, 'shopprof.json'), JSON.stringify({
  s: stamp, adult, nopath,
  byShop: [...byShop.entries()].map(([si, m]) => [si, [...m.entries()].flat()]),
}))
console.log(`search snapshot: ${DOCS.length} shops, ${n} products, ${nopath.length} without path, ${adult.length} adult shops, ${Date.now() - t0} ms`)
