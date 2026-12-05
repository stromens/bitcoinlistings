// broad + specific product-grid queries -> data/query_results.txt   (run from app/: npx tsx ../tools/qbroad.ts)
import { writeFileSync } from 'fs'
import { getIndex } from '../app/lib/listings'
const Q = ['food', 'meat', 'drinks', 'wine', 'beer', 'alcohol', 'coffee', 'tea', 'snacks', 'chocolate', 'honey', 'groceries',
  'electronics', 'tech', 'gadgets', 'computers', 'laptop', 'phones', 'watch', 'gaming', 'clothes', 'clothing', 'fashion', 'shoes',
  'jewelry', 'beauty', 'skincare', 'health', 'supplements', 'home', 'kitchen', 'furniture', 'toys', 'books', 'sports', 'outdoor',
  'pets', 'baby', 'gifts', 'art', 'tools', 'car parts', 'travel', 'hosting', 'lebensmittel', 'kleidung',
  'iphone', 'ribeye', 'trezor', 'macbook', 'merino socks', 'ledger nano', 'airpods', 'protein powder']
const idx = getIndex(); const L: string[] = [`product-grid results ${new Date().toISOString()} (top 15 per query; {category} [shop])`, '']
for (const q of Q) {
  const r = idx.searchProducts(q)
  const top = r.products.slice(0, 15)
  L.push(`=== ${q}: ${r.products.length} products, ${new Set(r.products.map(p => p.doc.id)).size} shops; top-15 shops ${new Set(top.map(p => p.doc.id)).size}`)
  top.forEach((p, i) => L.push(`${String(i + 1).padStart(2)} ${p.score.toFixed(2)} {${p.node != null && p.node >= 0 ? idx.taxo[p.node] : '-'}} [${p.doc.name.trim()}] ${p.title.slice(0, 70)}`))
  L.push('')
}
writeFileSync('../data/query_results.txt', L.join('\n'))
console.log(L.join('\n'))
