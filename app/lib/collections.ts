import { DOCS, publicBusiness } from '@/lib/listings'
import { getVet, acceptsLightning, acceptsOnchain } from '@/lib/vet'
import type { SearchDoc } from '@/lib/search/engine'
import type { MessageKey } from '@/lib/i18n/t'
import { isAdultDoc } from '@/lib/adult'

// Default feeds leave adult shops out (they stay on their shop pages, the Adult category and adult searches).
const FEED_DOCS = (): SearchDoc[] => DOCS.filter(d => !isAdultDoc(d))

/** Message keys for a collection's visible text (English source text below is kept for reference only). */
export function collectionKeys(slug: string) {
  const k = 'col_' + slug.replace(/-/g, '_')
  return { title: (k + '_title') as MessageKey, teaser: (k + '_teaser') as MessageKey, intro: (k + '_intro') as MessageKey }
}

export type CollectionDef = {
  slug: string
  title: string
  teaser: string
  intro: string
  match: (d: SearchDoc) => boolean
}

function hay(d: SearchDoc) {
  return [d.name, d.sells, d.category, ...(d.tags || [])].filter(Boolean).join(' ').toLowerCase()
}

export const COLLECTIONS: CollectionDef[] = [
  {
    slug: 'travel-lightning',
    title: 'Travel on a Lightning budget',
    teaser: 'Flights, eSIMs and stays that take bitcoin.',
    intro: 'Shops in this guide are listed under Travel or clearly sell flights, lodging or travel eSIMs.',
    match: (d) => {
      const h = hay(d)
      const cat = (d.category || '').toLowerCase()
      return cat === 'travel' || /\b(flight|flights|airline|airfare|hotel|hotels|esim|e-sim|roaming|vacation rental|accommodation)\b/.test(h)
    },
  },
  {
    slug: 'privacy-sats',
    title: 'Privacy stack paid in sats',
    teaser: 'VPNs, eSIMs and privacy tools you can buy with bitcoin.',
    intro: 'These shops sell VPNs, eSIMs, privacy phones or related tools, based on their own name, description or tags — not on a review or rating.',
    match: (d) => /\b(vpn|privacy|graphene|de-?googled?|faraday|esim|e-sim|no-?kyc)\b/.test(hay(d)),
  },
  {
    slug: 'food-bitcoin',
    title: 'Eat and drink with bitcoin',
    teaser: 'Coffee, meat, chocolate and other food shops in the directory.',
    intro: 'Every shop here is in the Food & Beverages category on the directory.',
    match: (d) => /food|beverage/.test((d.category || '').toLowerCase()),
  },
  {
    slug: 'coffee',
    title: 'Coffee, paid in bitcoin',
    teaser: 'Roasters and coffee shops that take sats.',
    intro: 'Shops whose own name, description or tags mention coffee, espresso or a roastery.',
    match: (d) => /\b(coffee|espresso|roastery|roaster)\b/.test([d.name, d.sells].filter(Boolean).join(' ').toLowerCase()),
  },
  {
    slug: 'clothing',
    title: 'Clothes and merch',
    teaser: 'Apparel shops that accept bitcoin.',
    intro: 'Shops listed in the Apparel category.',
    match: (d) => (d.category || '').toLowerCase() === 'apparel',
  },
  {
    slug: 'gift-cards',
    title: 'Gift cards and top-ups',
    teaser: 'Buy a card or airtime with bitcoin.',
    intro: 'Shops whose own name, description or tags mention gift cards, vouchers or top-ups.',
    match: (d) => /\b(gift ?card|giftcard|voucher|top-?ups?|refill)\b/.test(hay(d)),
  },
  {
    slug: 'hosting',
    title: 'Hosting and VPNs',
    teaser: 'VPS, domains and VPN services billed in bitcoin.',
    intro: 'Shops whose own name, description or tags mention web hosting, VPS, domains or VPN service.',
    match: (d) => /\b(vps|web ?hosting|webhosting|dedicated server|virtual private server|domain registrar|\bvpn\b)\b/.test(hay(d)),
  },
]

export function collectionShops(slug: string) {
  const c = COLLECTIONS.find(x => x.slug === slug)
  if (!c) return []
  const rows = FEED_DOCS().filter(c.match).map(publicBusiness)
  return rows.sort((a, b) => {
    const rank = (s: string | null | undefined) => s === 'PASS_BOTH' ? 0 : s === 'PASS_LN' ? 1 : s === 'PASS_ONCHAIN' ? 2 : 3
    const d = rank(a.vetStatus) - rank(b.vetStatus)
    return d || a.name.trim().localeCompare(b.name.trim())
  })
}

export function collectionCounts() {
  return COLLECTIONS.map(c => ({ ...c, count: FEED_DOCS().filter(c.match).length }))
}

export function recentlyAdded(limit = 24) {
  // Tie-break: same createdAt -> the shop later in the index (added later) comes first.
  const rows = FEED_DOCS().map((d, pos) => {
    const at = d.createdAt || ''
    return at ? { doc: publicBusiness(d), at, pos } : null
  }).filter((x): x is { doc: ReturnType<typeof publicBusiness>; at: string; pos: number } => {
    if (!x) return false
    const t = Date.parse(x.at)
    return !isNaN(t)
  })
  rows.sort((a, b) => (Date.parse(b.at) - Date.parse(a.at)) || (b.pos - a.pos))
  return rows.slice(0, limit).map(({ doc, at }) => ({ doc, at }))
}

/** @deprecated Use recentlyAdded. Kept so older imports keep compiling. Sorted by createdAt, not vet dates. */
export function recentlyVerified(limit = 24) {
  return recentlyAdded(limit)
}

export function todaysFind(day = new Date().toISOString().slice(0, 10)) {
  const pool = FEED_DOCS().filter(d => {
    const s = getVet(d.id)?.status
    return acceptsLightning(s) || acceptsOnchain(s)
  })
  if (!pool.length) return null
  let h = 2166136261
  for (let i = 0; i < day.length; i++) h ^= day.charCodeAt(i) * (i + 1) + 16777619
  const doc = pool[Math.abs(h) % pool.length]
  return publicBusiness(doc)
}

export function countryShopCounts() {
  const map = new Map<string, { id: string; name: string; code: string; flagUrl: string; count: number }>()
  for (const d of FEED_DOCS()) {
    const c = d.country
    if (!c) continue
    const cur = map.get(c.code) || { id: c.id, name: c.name, code: c.code, flagUrl: c.flagUrl, count: 0 }
    cur.count++
    map.set(c.code, cur)
  }
  return [...map.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name))
}

export function shopsInCountry(code: string) {
  const c = code.toUpperCase()
  return FEED_DOCS().filter(d => d.country && d.country.code.toUpperCase() === c)
    .map(publicBusiness)
    .sort((a, b) => a.name.trim().localeCompare(b.name.trim()))
}

export function countryByCode(code: string) {
  const c = code.toUpperCase()
  const d = DOCS.find(x => x.country && x.country.code.toUpperCase() === c)
  return d?.country
}
