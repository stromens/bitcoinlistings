import { getIndex } from '../app/lib/listings'
for (const q of process.argv.slice(2)) {
  const r = getIndex().searchProducts(q).products.slice(0, 24)
  const di = (p: any) => p.doc.cat.indexOf(p.title)
  const acc = r.filter(p => (p.doc.cata || []).includes(di(p)))
  const shops = [...new Set(r.map(p => p.doc.name.trim()))]
  console.log(`${q}: top24 accessories=${acc.length} [${acc.map(p => p.title.slice(0, 28) + ' @' + (r.indexOf(p) + 1)).join('; ')}] shops: ${shops.join(', ')}`)
}
