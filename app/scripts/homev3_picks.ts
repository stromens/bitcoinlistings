import { HOME_ROWS, resolvePicks } from '@/lib/home-mockup'
async function main() {
  for (const r of HOME_ROWS) {
    const ps = await resolvePicks(r.picks)
    console.log('##', r.dept, ps.length + '/' + r.picks.length)
    for (const p of ps) console.log('   ', p.title.slice(0, 70), '|', p.price, p.currency, '|', p.shop.name, '|', p.shop.vetStatus)
    const got = new Set(ps.map(p => p.title.replace(/\s+/g,' ').trim().toLowerCase()))
    for (const pk of r.picks) if (![...got].some(g => g.startsWith(pk.title.replace(/\s+/g,' ').trim().toLowerCase()))) console.log('    MISSING:', pk.title)
  }
}
main()
