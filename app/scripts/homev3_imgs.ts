import { productMapByIds } from '@/lib/search/product-store'
import fs from 'fs'
async function main() {
  const ids = process.argv.slice(2).map(Number)
  const m = await productMapByIds(ids)
  for (const id of ids) { const p = m.get(id); console.log(JSON.stringify({ id, t: p?.title, img: p?.img, fb: p?.imgFallback, shop: p?.shop.name })) }
}
main()
