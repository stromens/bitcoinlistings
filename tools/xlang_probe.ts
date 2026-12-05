// false-friend probe (zero AI): English words that are also words in other languages must not change.
// npx tsx ../tools/xlang_probe.ts out.json  (run from app/; OLD=1 from /tmp/oldapp)
import fs from 'fs'
import { searchCatalog } from '../app/lib/search/product-store'
export const PROBE: [string, string][] = [
  ['gift', 'en'], ['gift', 'de'], ['case', 'en'], ['ring', 'en'], ['mat', 'en'], ['pan', 'en'], ['pet', 'en'], ['tee', 'en'], ['boot', 'en'], ['kit', 'en'],
  ['red', 'en'], ['art', 'en'], ['brand', 'en'], ['angel', 'en'], ['chef', 'en'], ['rock', 'en'], ['slip', 'en'], ['box', 'en'], ['ray', 'en'], ['pad', 'en'],
  ['bra', 'en'], ['bad', 'en'], ['hut', 'en'], ['rat', 'en'], ['vin', 'en'], ['ost', 'en'], ['fall', 'en'], ['bank', 'en'], ['taste', 'en'], ['chips', 'en'],
]
async function main() {
  await searchCatalog({ q: 'warmup lamp', limit: 40 })
  const res: Record<string, { total: number; top: string[] }> = {}
  for (const [q, l] of PROBE) {
    const r = await searchCatalog({ q, limit: 20, page: 1, lang: l })
    res[`${q}|${l}`] = { total: r.total, top: r.products.map(p => `${p.title.slice(0, 60)} | ${p.shop.name.trim()}`) }
  }
  fs.writeFileSync(process.argv[2], JSON.stringify(res, null, 1))
}
main()
