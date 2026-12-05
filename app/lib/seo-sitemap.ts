/** Sitemap content: index + child files, all derived from index data (zero AI). */
import { INDEX_META } from '@/lib/listings'
import { shopPath } from '@/lib/shop-slug'
import { COLLECTIONS } from '@/lib/collections'
import { LISTABLE, shopIndexable, countryGroups, countryIndexable } from '@/lib/seo'
import { extraSitemapGroups } from '@/lib/seo-pages'

export const SITEMAP_MAX = 45000

export type Entry = { loc: string; lastmod?: string }

function iso(raw?: string | null): string | undefined {
  if (!raw) return undefined
  const fixed = raw.replace(/([+-]\d\d)(\d\d)$/, '$1:$2')
  const d = new Date(fixed)
  return isNaN(d.getTime()) ? undefined : d.toISOString()
}

export const BUILT = () => iso(INDEX_META.builtAt)

const GUIDE_REDIRECTED = new Set(['coffee', 'clothing', 'food-bitcoin', 'hosting', 'gift-cards'])

export function coreEntries(base: string): Entry[] {
  const lm = BUILT()
  const out: Entry[] = ['/', '/search', '/shops', '/gift-cards', '/esims', '/flights', '/hotels', '/countries', '/guides', '/recently-added', '/developers'].map(p => ({ loc: base + p, lastmod: lm }))
  for (const [cc] of countryGroups()) if (countryIndexable(cc)) out.push({ loc: `${base}/country/${cc.toLowerCase()}`, lastmod: lm })
  for (const c of COLLECTIONS) if (!GUIDE_REDIRECTED.has(c.slug)) out.push({ loc: `${base}/guide/${c.slug}`, lastmod: lm })
  return out
}

export function shopEntries(base: string): Entry[] {
  return LISTABLE.filter(shopIndexable).map(d => ({ loc: base + shopPath(d.id), lastmod: iso(d.priceCheckedAt) || iso(d.createdAt) || BUILT() }))
}

export type Group = { name: string; entries: Entry[] }

export function groups(base: string): Group[] {
  const gs: Group[] = [{ name: 'pages', entries: coreEntries(base) }]
  const shops = shopEntries(base)
  for (let i = 0; i < shops.length; i += SITEMAP_MAX) gs.push({ name: `shops-${i / SITEMAP_MAX + 1}`, entries: shops.slice(i, i + SITEMAP_MAX) })
  for (const g of extraSitemapGroups(base)) {
    for (let i = 0; i < g.entries.length; i += SITEMAP_MAX) gs.push({ name: g.entries.length > SITEMAP_MAX ? `${g.name}-${i / SITEMAP_MAX + 1}` : g.name, entries: g.entries.slice(i, i + SITEMAP_MAX) })
  }
  return gs
}

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

export function renderUrlset(entries: Entry[]): string {
  return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n` +
    entries.map(e => `<url><loc>${esc(e.loc)}</loc>${e.lastmod ? `<lastmod>${e.lastmod}</lastmod>` : ''}</url>`).join('\n') + `\n</urlset>\n`
}

export function renderIndex(base: string, gs: Group[]): string {
  const lm = BUILT()
  return `<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n` +
    gs.map(g => {
      const last = g.entries.map(e => e.lastmod || '').sort().pop() || lm
      return `<sitemap><loc>${base}/sitemaps/${g.name}.xml</loc>${last ? `<lastmod>${last}</lastmod>` : ''}</sitemap>`
    }).join('\n') + `\n</sitemapindex>\n`
}
