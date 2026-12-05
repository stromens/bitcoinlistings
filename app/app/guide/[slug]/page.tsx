import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { BusinessCard } from '@/components/business-card'
import { StaticProductGrid } from '@/components/static-product-grid'
import { COLLECTIONS, collectionShops, collectionKeys } from '@/lib/collections'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { localizeBusiness } from '@/lib/i18n/shop-text'
import { ArrowLeft } from 'lucide-react'
import { fmtN, jsonLd, breadcrumbList } from '@/lib/seo'
import { shopPath } from '@/lib/shop-slug'
import { buyPage, sampleProducts } from '@/lib/seo-buy'
import { esimStats } from '@/lib/esim'
import { fetchPriceRates } from '@/lib/price-rates'

export function generateStaticParams() {
  return COLLECTIONS.map(c => ({ slug: c.slug }))
}

export function generateMetadata({ params }: { params: { slug: string } }): Metadata {
  const c = COLLECTIONS.find(x => x.slug === params.slug)
  const { t, locale } = getT()
  if (!c) return pageShare(t('guides'), t('metaGuidesDesc'), '/guides', { type: 'generic', title: t('guides') }, locale)
  if (params.slug === 'travel-lightning' && locale === 'en') {
    const shops = collectionShops('travel-lightning')
    const esim = esimStats()
    const title = 'Book Flights and Hotels with Bitcoin'
    const description = `Book flights and hotels with Bitcoin. ${fmtN(esim.products)} eSIM plans and ${fmtN(shops.length)} travel shops that accept Bitcoin.`
    return { ...pageShare(title, description, '/guide/travel-lightning', { type: 'guide', slug: 'travel-lightning', title }, locale), title: { absolute: title } }
  }
  const k = collectionKeys(c.slug)
  const title = t(k.title)
  return pageShare(title, t(k.teaser), `/guide/${c.slug}`, { type: 'guide', slug: c.slug, title }, locale)
}

export default async function GuidePage({ params }: { params: { slug: string } }) {
  const c = COLLECTIONS.find(x => x.slug === params.slug)
  if (!c) notFound()
  const { t, locale } = getT()
  const k = collectionKeys(c.slug)
  const shops = collectionShops(c.slug).map(s => localizeBusiness(s, locale))
  const ln = shops.filter(s => s.vetStatus === 'PASS_LN' || s.vetStatus === 'PASS_BOTH').length
  const origin = siteOrigin()
  const travel = params.slug === 'travel-lightning'
  const esim = travel ? esimStats() : null
  const travelBuy = travel ? buyPage('travel') : null
  const rates = travel ? (await fetchPriceRates())?.rates || null : null
  const labels = { inStock: t('inStock'), soldOut: t('soldOut'), preorder: t('preorder'), lightning: t('lightning'), onchain: t('onchain') }
  const samples = travelBuy?.sample?.length ? sampleProducts(travelBuy.sample) : []
  const title = travel && locale === 'en' ? 'Book flights and hotels with Bitcoin' : t(k.title)
  const ld: Record<string, unknown>[] = [
    breadcrumbList(origin, [
      { name: 'Home', path: '/' },
      { name: t('guides'), path: '/guides' },
      { name: title, path: `/guide/${c.slug}` },
    ]),
    {
      '@context': 'https://schema.org',
      '@type': 'ItemList',
      name: title,
      numberOfItems: shops.length,
      itemListElement: shops.map((s, i) => ({
        '@type': 'ListItem',
        position: i + 1,
        name: s.name.trim(),
        url: origin + shopPath(s.id),
      })),
    },
  ]
  if (travel) {
    ld.push({
      '@context': 'https://schema.org',
      '@type': 'ItemList',
      name: 'Travel with Bitcoin',
      itemListElement: [
        { '@type': 'ListItem', position: 1, name: 'Flights', url: origin + '/flights' },
        { '@type': 'ListItem', position: 2, name: 'Hotels', url: origin + '/hotels' },
        { '@type': 'ListItem', position: 3, name: 'eSIMs', url: origin + '/esims' },
      ],
    })
  }
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto max-w-6xl px-4 py-10">
        <Link href="/guides" className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-4 w-4" /> {t('allGuides')}
        </Link>
        <h1 className="mt-4 text-3xl sm:text-4xl font-bold tracking-tight">{title}</h1>
        {travel && locale === 'en' ? (
          <p className="mt-2 text-sm text-muted-foreground">
            {fmtN(shops.length)} travel shops · {fmtN(ln)} accept Lightning{esim && esim.products > 0 ? ` · ${fmtN(esim.products)} eSIM plans` : ''}
          </p>
        ) : (
          <>
            <p className="mt-3 text-muted-foreground max-w-2xl leading-relaxed">{t(k.intro)}</p>
            <p className="mt-2 text-sm text-muted-foreground">{t('shopsCount', { n: shops.length })}{ln ? ` · ${t('nLightning', { n: ln })}` : ''}</p>
          </>
        )}
        {travel && (
          <ul className="mt-6 flex flex-wrap gap-2">
            <li><Link href="/flights" className="inline-flex rounded-full border border-border bg-card px-4 py-2 text-sm font-medium hover:border-primary/40">Flights</Link></li>
            <li><Link href="/hotels" className="inline-flex rounded-full border border-border bg-card px-4 py-2 text-sm font-medium hover:border-primary/40">Hotels</Link></li>
            <li><Link href="/esims" className="inline-flex rounded-full border border-border bg-card px-4 py-2 text-sm font-medium hover:border-primary/40">eSIMs</Link></li>
            <li><Link href="/buy/travel" className="inline-flex rounded-full border border-border bg-card px-4 py-2 text-sm font-medium hover:border-primary/40">Travel shops</Link></li>
          </ul>
        )}
        {samples.length > 0 && (
          <div className="mt-8"><StaticProductGrid products={samples} labels={labels} rates={rates} eager={0} /></div>
        )}
        <div className="mt-8 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {shops.map(s => <BusinessCard key={s.id} business={s} />)}
        </div>
        {params.slug === 'privacy-sats' && (
          <p className="mt-8 flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-muted-foreground">
            <Link href="/buy/vpn" className="hover:text-foreground">VPN</Link>
            <Link href="/esims" className="hover:text-foreground">eSIMs</Link>
          </p>
        )}
      </div>
    </SiteShell>
  )
}
