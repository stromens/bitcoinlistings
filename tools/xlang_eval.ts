// Cross-language search eval (zero AI): npx tsx ../tools/xlang_eval.ts out.json   (run from app/)
import fs from 'fs'
import { searchCatalog } from '../app/lib/search/product-store'
// [query, lang, English equivalent]
export const XQ: [string, string, string][] = [
  ['pescado', 'es', 'fish'], ['pescados', 'es', 'fish'], ['camiseta', 'es', 'tshirt'], ['zapatos', 'es', 'shoes'], ['café', 'es', 'coffee'],
  ['cafe', 'es', 'coffee'], ['tarjeta regalo', 'es', 'gift card'], ['cartera de hardware', 'es', 'hardware wallet'], ['libros', 'es', 'books'], ['miel', 'es', 'honey'],
  ['queso', 'es', 'cheese'], ['auriculares', 'es', 'headphones'], ['reloj', 'es', 'watch'], ['calcetines', 'es', 'socks'], ['sudadera', 'es', 'hoodie'],
  ['Fisch', 'de', 'fish'], ['Schuhe', 'de', 'shoes'], ['Kaffee', 'de', 'coffee'], ['Gutschein', 'de', 'gift card'], ['Bücher', 'de', 'books'],
  ['Käse', 'de', 'cheese'], ['Kopfhörer', 'de', 'headphones'], ['Socken', 'de', 'socks'], ['Honig', 'de', 'honey'], ['Hardware-Wallet', 'de', 'hardware wallet'],
  ['chaussures', 'fr', 'shoes'], ['vin', 'fr', 'wine'], ['poisson', 'fr', 'fish'], ['carte cadeau', 'fr', 'gift card'], ['livres', 'fr', 'books'], ['fromage', 'fr', 'cheese'], ['chaussettes', 'fr', 'socks'],
  ['scarpe', 'it', 'shoes'], ['pesce', 'it', 'fish'], ['libri', 'it', 'books'], ['formaggio', 'it', 'cheese'], ['buono regalo', 'it', 'gift card'],
  ['sapatos', 'pt', 'shoes'], ['peixe', 'pt', 'fish'], ['camisa', 'pt', 'shirt'], ['cartão presente', 'pt', 'gift card'], ['meias', 'pt', 'socks'],
  ['vis', 'nl', 'fish'], ['schoenen', 'nl', 'shoes'], ['boeken', 'nl', 'books'], ['kaas', 'nl', 'cheese'], ['cadeaubon', 'nl', 'gift card'],
  ['fisk', 'sv', 'fish'], ['skor', 'sv', 'shoes'], ['böcker', 'sv', 'books'], ['presentkort', 'sv', 'gift card'], ['strumpor', 'sv', 'socks'],
  ['ryba', 'cs', 'fish'], ['boty', 'cs', 'shoes'], ['knihy', 'cs', 'books'], ['káva', 'cs', 'coffee'], ['dárková karta', 'cs', 'gift card'],
  ['ryby', 'pl', 'fish'], ['książki', 'pl', 'books'], ['buty', 'pl', 'shoes'], ['kawa', 'pl', 'coffee'], ['karta podarunkowa', 'pl', 'gift card'], ['ser', 'pl', 'cheese'],
]
export const EN = ['fish', 'coffee', 'shoes', 'tshirt', 'shirt', 'wine', 'books', 'hardware wallet', 'gift card', 'honey', 'cheese', 'chocolate', 'watch', 'laptop', 'phone',
  'hoodie', 'socks', 'steak', 'tea', 'beer', 'vpn', 'trezor', '3d printer', 'headphones', 'coffee beans', 'olive oil', 'bitcoin book', 'running shoes', 'iphone 15', 'ssd']
async function main() {
  const out = process.argv[2] || '/tmp/xl.json'
  await searchCatalog({ q: 'warmup lamp', limit: 40 })
  const res: Record<string, { total: number; ms: number; top: string[] }> = {}
  const qs = [...XQ.map(x => x[0]), ...EN, ...XQ.map(x => x[2])].filter((q, i, a) => a.indexOf(q) === i)
  const hintOf = new Map(XQ.map(x => [x[0], x[1]]))
  for (const q of qs) {
    const t0 = performance.now()
    const lang = process.env.HINT === '0' ? undefined : (hintOf.get(q) || 'en')
    const r = await searchCatalog({ q, limit: 40, page: 1, lang })
    const ms = performance.now() - t0
    res[q] = { total: r.total, ms: Math.round(ms * 10) / 10, top: r.products.map(p => `${p.title.slice(0, 70)} | ${p.shop.name.trim()}`) }
    console.log(`${q.padEnd(24)} ${String(r.total).padStart(7)}  ${ms.toFixed(0)}ms  ${res[q].top.slice(0, 3).join(' ;; ').slice(0, 150)}`)
  }
  fs.writeFileSync(out, JSON.stringify(res, null, 1))
  const ms = Object.values(res).map(x => x.ms).sort((a, b) => a - b)
  console.log(`p50 ${ms[Math.floor(ms.length * 0.5)]} ms  p95 ${ms[Math.floor(ms.length * 0.95)]} ms  n=${ms.length}`)
}
main()
