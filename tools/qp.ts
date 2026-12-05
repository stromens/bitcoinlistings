// product-grid tester: npx tsx ../tools/qp.ts "iphone" "ribeye"   (run from app/)
import { getIndex, productUrl, bigImg } from '../app/lib/listings'
const N = +(process.env.N || 16)
for (const q of process.argv.slice(2)) {
  const r = getIndex().searchProducts(q)
  const shops = new Set(r.products.map(p => p.doc.id))
  console.log(`\n=== ${q}: ${r.products.length} products from ${shops.size} shops; ${r.hits.length} shops match; with img ${r.products.filter(p => p.img).length}`)
  r.products.slice(0, N).forEach((p, i) => console.log(String(i + 1).padStart(2), p.score.toFixed(3), `[${p.doc.name.trim()}]`, '{' + (p.node != null && p.node >= 0 ? getIndex().taxo[p.node] : '-') + '}', p.title.slice(0, 60), p.img ? '' : '(no img)', process.env.U ? productUrl(p.doc, p.path) + ' ' + bigImg(p.img)[0] : ''))
  console.log('shop-only:', r.hits.filter(h => !shops.has(h.doc.id)).slice(0, 8).map(h => h.doc.name.trim()).join(', '))
}
