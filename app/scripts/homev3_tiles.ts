import { TILE_PICKS, resolvePicks } from '@/lib/home-mockup'
async function main() {
  for (const [k, p] of Object.entries(TILE_PICKS)) {
    const r = await resolvePicks([p], { onePerShop: false })
    console.log(k, r.length ? 'OK ' + r[0].title.slice(0, 60) : 'MISSING ' + p.title)
  }
}
main()
