import { TILE_PICKS, resolvePicks } from '@/lib/home-mockup'
async function main() {
  const p = (await resolvePicks([TILE_PICKS.auto], { onePerShop: false }))[0]
  console.log(JSON.stringify({ img: p?.img, fb: p?.imgFallback }))
  for (const u of [p?.img, p?.imgFallback].filter(Boolean) as string[]) {
    try { const r = await fetch(u, { headers: { 'user-agent': 'Mozilla/5.0' } }); const b = await r.arrayBuffer(); console.log(r.status, r.headers.get('content-type'), b.byteLength, u) } catch (e) { console.log('ERR', String(e), u) }
  }
}
main()
