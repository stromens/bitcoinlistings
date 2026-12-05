// Product-search regression harness (zero AI): npx tsx ../tools/search_regress.ts out.json [N]   (run from app/)
import fs from 'fs'
import { searchCatalog } from '../app/lib/search/product-store'
export const QUERIES = ['3d printer', 'three d printer', '3D-printer', '3d printers', 'printer', 'iphone 15', 'coffee beans', 'hardware wallet', 'gift card amazon', 'tshirt', 'laptop', 'running shoes', 'vpn', 'esim', 'trezor', 'honey', 'steak', 'hoodie', 'headphones', 'usb c cable', '4k monitor', 'ssd', 'funko pop', 'olive oil', 'bitcoin book']
async function main() {
  const out = process.argv[2] || '/tmp/sr.json'
  const N = +(process.argv[3] || 20)
  const qs = process.env.Q ? process.env.Q.split('|') : QUERIES
  const res: Record<string, { total: number; ms: number; top: string[] }> = {}
  for (const q of qs) {
    const t0 = Date.now()
    const r = await searchCatalog({ q, limit: N, page: 1 })
    const ms = Date.now() - t0
    res[q] = { total: r.total, ms, top: r.products.map(p => `${p.title.slice(0, 70)} | ${p.shop.name} | ${p.price} ${p.currency}`) }
    console.log(`\n=== ${q}  total ${r.total}  ${ms}ms`)
    res[q].top.forEach((s, i) => console.log(String(i + 1).padStart(2), s))
  }
  fs.writeFileSync(out, JSON.stringify(res, null, 1))
}
main()
