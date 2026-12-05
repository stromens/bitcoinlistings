import data from '@/data/shipto.json'

/** "Ships to" country filter data (tools/build_shipto.py -> app/data/shipto.json, from data/shipping_countries.json).
 *  Only checkout / cart country lists and platform shipping-zone APIs count as known.
 *  yes = the shop's list / rates include the country (or worldwide, not excluded)
 *  no  = the shop's complete list lacks it, or a sampled probe tested it with no rate
 *  unknown = no known data for this shop, or a sampled probe never tested this country */
export type ShipState = 'yes' | 'no' | 'unknown'
type Entry = { y?: string[]; n?: string[]; x?: string[]; w?: 1; s?: 1 }
const SHOPS = (data as unknown as { shops: Record<string, Entry> }).shops || {}
// the maintainer's own statement left out by tools/build_shipto.py: Berylmedia ships to NL only (the maintainer).
const OLIVER_KNOWN: Record<string, string[]> = { xfc21401d804595fa093cf58d: ['NL'] }
// Digital goods whose own cart showed no product needs shipping (source digital-digital): worldwide unless data says otherwise.
const DIGITAL_WORLDWIDE = new Set([
  'cmezt9i1q0005s50161jdoazb', 'cmwtdlpkx0009k107b3g2irmw', 'cmwtdlple000dk107qqyv91qz', 'cmwtdlpzk003lk1072tjtll68',
  'cmwtdlqbv006dk107ugvy9r3f', 'cmwtdlqe9006xk107mjj5s7p1', 'cmwtdlqm3008zk1076j7gdtlm', 'x0869c0a1ee466ae7f7d3e96a',
  'x09a8da90aef5728aadacaf22', 'x164c11d8385580bf81662440', 'x24c75dc5bae67691d915a2c8', 'x24fa3cfb14d8e81d5057c753',
  'x251fc81cf0beaac01d4bfab2', 'x255e2e7c34f687dacebd853a', 'x683d18283b562266120a2cb7', 'x7b3214719ade84dfc8c7675b',
  'xa01da00f96842bbdf74ff3e5', 'xa4946ce9d7d8b002d317dbaf', 'xaf29ad22dbbc1df642d971a0', 'xec4fdcc082cadd7cc05c0de7',
])

export const SHIP_PARAM = 'ship'
export const SHIP_UNKNOWN_PARAM = 'shipu'

export function shipState(shopId: string, cc: string): ShipState {
  const c = (cc || '').toUpperCase()
  if (!/^[A-Z]{2}$/.test(c)) return 'unknown'
  const o = OLIVER_KNOWN[shopId]
  if (o) return o.includes(c) ? 'yes' : 'no'
  const e = SHOPS[shopId]
  if (!e) return DIGITAL_WORLDWIDE.has(shopId) ? 'yes' : 'unknown'
  if (e.x?.includes(c)) return 'no'
  if (e.y?.includes(c)) return 'yes'
  if (e.w) return 'yes'
  if (e.s) return e.n?.includes(c) ? 'no' : 'unknown'
  return 'no'
}

/** Keep a product? yes always; unknown only when the toggle is on; no never. */
export function shipKeeps(state: ShipState, includeUnknown: boolean): boolean {
  return state === 'yes' || (includeUnknown && state === 'unknown')
}

export function isShipCountry(v: string | null | undefined): boolean {
  return !!v && /^[A-Z]{2}$/.test(v)
}
