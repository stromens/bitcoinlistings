// usage: cd app && N=3 npx tsx ../tools/q.ts "iphone" "coffee" ...
import fs from 'fs'
import { SearchIndex } from '../app/lib/search/engine'
const data = JSON.parse(fs.readFileSync(__dirname + '/../app/data/search-index.json', 'utf8'))
const idx = new SearchIndex(data.docs)
const P: string[] = data.prefixes || []
function url(d: any, p: string) { const m = /^(\d)(.*)$/.exec(p); const x = m ? P[+m[1]] + m[2] : p; return /^https?:/.test(x) ? x : (d.base || '').replace(/\/$/, '') + x }
const n = parseInt(process.env.N || '5')
for (const q of process.argv.slice(2)) {
  const t0 = Date.now()
  const hits = idx.search(q, { limit: 200 })
  const ms = Date.now() - t0
  console.log(`\n### ${q}  (${hits.length} results, ${ms}ms)`)
  hits.slice(0, n).forEach((h, i) => {
    console.log(`${i + 1}. ${h.doc.name} [${h.score.toFixed(1)}] ${h.doc.siteStatus !== 'ok' ? '(' + h.doc.siteStatus + ')' : ''} — ${(h.doc.sells || '').slice(0, 70)} | ${h.matched.slice(0, 3).join(' / ').slice(0, 80)}`)
    for (const p of h.products) console.log(`     → ${p.title.slice(0, 60)}${p.path ? '  ' + url(h.doc, p.path) : ''}`)
  })
}
