import type { Metadata } from 'next'
import Link from 'next/link'
import { SiteShell } from '@/components/site-shell'
import { StaticShopIcon } from '@/components/static-shop-icon'
import { StaticProductGrid } from '@/components/static-product-grid'
import { StaticPaymentBadge } from '@/components/static-payment-badge'
import { getDoc } from '@/lib/listings'
import { getVet, acceptsLightning } from '@/lib/vet'
import { shopPath } from '@/lib/shop-slug'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { siteStats, fmtN, jsonLd, countryIndexable, LISTABLE } from '@/lib/seo'
import { LIGHTNING, buyPages, sampleProducts } from '@/lib/seo-buy'
import { fetchPriceRates } from '@/lib/price-rates'
import { getT } from '@/lib/i18n/get-locale'

export async function generateMetadata(): Promise<Metadata> {
  const { t, locale } = getT()
  const title = t('metaLnTitle', { n: fmtN(LIGHTNING.shops) })
  const description = t('metaLnDesc', { n: fmtN(LIGHTNING.shops), p: fmtN(LIGHTNING.products) })
  return { ...pageShare(title, description, '/lightning', { type: 'generic', title: t('lnShopsTitle') }, locale), title: { absolute: title } }
}

export default async function LightningPage() {
  const { t } = getT()
  const st = await siteStats()
  const rates = (await fetchPriceRates())?.rates || null
  const labels = { inStock: t('inStock'), soldOut: t('soldOut'), preorder: t('preorder'), lightning: t('lightning'), onchain: t('onchain') }
  const origin = siteOrigin()
  const shops = LIGHTNING.top.map(t => getDoc(t.id)).filter((d): d is NonNullable<ReturnType<typeof getDoc>> => !!d)
  const allLn = LISTABLE.filter(d => acceptsLightning(getVet(d.id)?.status)).sort((a, b) => a.name.trim().localeCompare(b.name.trim()))
  const more = allLn.filter(d => !shops.some(s => s.id === d.id))
  const cats = buyPages(true).filter(p => p.lightning > 0)
  const ccCount = new Map<string, { name: string; n: number }>()
  for (const d of shops) {
    const c = d.country
    if (c && countryIndexable(c.code)) ccCount.set(c.code, { name: c.name, n: (ccCount.get(c.code)?.n || 0) + 1 })
  }
  const countries = [...ccCount.entries()].sort((a, b) => b[1].n - a[1].n).slice(0, 8)
  const ld = [
    { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: origin + '/' },
      { '@type': 'ListItem', position: 2, name: 'Lightning', item: origin + '/lightning' } ] },
    { '@context': 'https://schema.org', '@type': 'ItemList', name: 'Shops that accept Bitcoin Lightning',
      itemListElement: allLn.map((d, i) => ({ '@type': 'ListItem', position: i + 1, name: d.name.trim(), url: origin + shopPath(d.id) })) },
  ]
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('lnShopsTitle')}</h1>
        <p className="mt-2 text-muted-foreground">{t('lnOfShops', { a: fmtN(LIGHTNING.shops), b: fmtN(st.shops) })}</p>
        <ul className="mt-6 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
          {shops.map(d => (
            <li key={d.id}>
              <Link href={shopPath(d.id)} className="flex items-center gap-3 rounded-2xl border border-border bg-card p-3 hover:border-primary/40">
                <StaticShopIcon fav={d.fav} name={d.name} size={32} className="rounded-lg" lazy />
                <span className="min-w-0 flex-1 flex items-center gap-2">
                  <span className="font-medium truncate">{d.name.trim()}</span>
                  <StaticPaymentBadge status={getVet(d.id)?.status} lightning={labels.lightning} onchain={labels.onchain} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
        {more.length > 0 && (
          <ul className="mt-4 flex flex-wrap gap-2">
            {more.map(d => (
                <li key={d.id}>
                  <Link href={shopPath(d.id)} className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1.5 text-sm hover:border-primary/40">
                    <StaticShopIcon fav={d.fav} name={d.name} size={16} lazy />
                    <span>{d.name.trim()}</span>
                  </Link>
                </li>
              ))}
          </ul>
        )}
        {(cats.length > 0 || countries.length > 0) && (

          <ul className="mt-8 flex flex-wrap gap-2 text-sm">
            {cats.map(p => (
              <li key={p.slug}><Link href={`/buy/${p.slug}`} className="inline-flex gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 hover:border-primary/40">{p.title}<span className="text-muted-foreground text-xs">{p.lightning}</span></Link></li>
            ))}
            {countries.map(([cc, c]) => (
              <li key={cc}><Link href={`/country/${cc.toLowerCase()}`} className="inline-flex gap-1.5 rounded-full border border-border bg-card px-3 py-1.5 hover:border-primary/40">{c.name}</Link></li>
            ))}
          </ul>
        )}
        <div className="mt-10">
          <StaticProductGrid products={sampleProducts(LIGHTNING.sample)} labels={labels} rates={rates} eager={0} />
          <p className="mt-4 text-sm"><Link href="/search?payment=lightning" className="text-muted-foreground hover:text-foreground">{fmtN(LIGHTNING.products)} →</Link></p>
        </div>
      </div>
    </SiteShell>
  )
}
