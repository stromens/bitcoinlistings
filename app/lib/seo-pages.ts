/** Registry of extra indexable page groups for the sitemap (Phase B). */
import type { Entry } from '@/lib/seo-sitemap'
import { buyPages } from '@/lib/seo-buy'
import { GIFT_BRANDS } from '@/lib/seo'
import { INDEX_META } from '@/lib/listings'
import { esimSitemapPaths } from '@/lib/esim'

function built(): string | undefined {
  const d = new Date(String(INDEX_META.builtAt).replace(/([+-]\d\d)(\d\d)$/, '$1:$2'))
  return isNaN(d.getTime()) ? undefined : d.toISOString()
}

export function extraSitemapGroups(base: string): { name: string; entries: Entry[] }[] {
  const lm = built()
  const e = (p: string): Entry => ({ loc: base + p, lastmod: lm })
  const buy = buyPages(true)
  return [
    { name: 'hubs', entries: [e('/lightning'), ...(buy.length ? [e('/buy')] : [])] },
    { name: 'buy', entries: buy.map(p => e('/buy/' + p.slug)) },
    { name: 'gift-cards', entries: [e('/gift-cards/shops'), ...Object.keys(GIFT_BRANDS).map(s => e('/gift-cards/' + s))] },
    { name: 'esims', entries: esimSitemapPaths().map(e) },
  ].filter(g => g.entries.length > 0)
}
