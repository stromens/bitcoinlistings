import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { StaticShopIcon } from '@/components/static-shop-icon'
import { StaticProductGrid } from '@/components/static-product-grid'
import { InfiniteMore } from '@/components/infinite-more'
import { getDoc, productUrl } from '@/lib/listings'
import { shopPath } from '@/lib/shop-slug'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { fmtN, jsonLd, productJsonLd, countryIndexable, NOINDEX_FOLLOW } from '@/lib/seo'
import { buyPage, buyPages, buyBrandPages, sampleProducts, brandCatalogPage, BUY_GROUPS, BUY_PAGE_SIZE } from '@/lib/seo-buy'
import { countryByCode } from '@/lib/collections'
import { fetchPriceRates } from '@/lib/price-rates'
import { getT } from '@/lib/i18n/get-locale'

export function generateStaticParams() {
  return buyPages(true).map(p => ({ slug: p.slug }))
}

function pageNum(searchParams?: { page?: string | string[] }): number {
  const raw = Array.isArray(searchParams?.page) ? searchParams?.page[0] : searchParams?.page
  return Math.max(1, parseInt(String(raw || '1'), 10) || 1)
}

export function generateMetadata({ params, searchParams }: { params: { slug: string }; searchParams?: { page?: string } }): Metadata {
  const p = buyPage(params.slug)
  if (!p || p.shopCount === 0) return { title: 'Not found' }
  const pg = pageNum(searchParams)
  const title = p.kind === 'brand'
    ? `Buy ${p.title} with Bitcoin – ${fmtN(p.products)} Products`
    : `Buy ${p.title} with Bitcoin – ${fmtN(p.shopCount)} Shops`
  const ln = p.lightning ? `, ${fmtN(p.lightning)} with Lightning` : ''
  const description = p.kind === 'brand'
    ? `Pay for ${p.title} with Bitcoin. ${fmtN(p.products)} products from ${fmtN(p.shopCount)} shops${ln}. Live prices in the shop's currency, with sats.`
    : p.kind === 'node'
    ? `${fmtN(p.products)} ${p.title.toLowerCase()} products from ${fmtN(p.shopCount)} shops that accept Bitcoin${ln}. Live prices in the shop's currency, with sats.`
    : `${fmtN(p.shopCount)} ${p.title.toLowerCase()} shops that accept Bitcoin${ln}.`
  const robots = !p.indexable || pg > 1 ? NOINDEX_FOLLOW : undefined
  return { ...pageShare(title, description, '/buy/' + p.slug, { type: 'generic', title: `Buy ${p.title} with Bitcoin` }, 'en'), title: { absolute: title }, ...(robots ? { robots } : {}) }
}

function pageHref(slug: string, n: number) {
  return n <= 1 ? `/buy/${slug}` : `/buy/${slug}?page=${n}`
}

export default async function BuyPage({ params, searchParams }: { params: { slug: string }; searchParams?: { page?: string } }) {
  const p = buyPage(params.slug)
  if (!p || p.shopCount === 0) notFound()
  const origin = siteOrigin()
  const rates = (await fetchPriceRates())?.rates || null
  const { t } = getT()
  const labels = { inStock: t('inStock'), soldOut: t('soldOut'), preorder: t('preorder'), lightning: t('lightning'), onchain: t('onchain') }
  const shops = p.shops.map(s => getDoc(s.id)).filter((d): d is NonNullable<ReturnType<typeof getDoc>> => !!d)
  const group = BUY_GROUPS.find(g => g.includes(p.slug)) || []
  const indexable = new Set(buyPages(true).map(x => x.slug))
  const related = group.filter(s => s !== p.slug && indexable.has(s)).map(s => buyPage(s)!)
  const brandRelated = p.kind === 'brand' || p.slug === 'phones' || p.slug === 'electronics' || p.slug === 'computers-laptops' || p.slug === 'watches'
    ? buyBrandPages(true).filter(b => b.slug !== p.slug)
    : []
  const countries = p.countries.filter(cc => countryIndexable(cc)).map(cc => ({ cc, name: countryByCode(cc)?.name || cc }))
  const pg = pageNum(searchParams)
  const catalog = p.kind === 'brand' ? brandCatalogPage(p.slug, pg, BUY_PAGE_SIZE) : null
  const listed = catalog ? sampleProducts(catalog.items) : sampleProducts(p.sample)
  const listTotal = catalog ? catalog.total : listed.length
  const ld: Record<string, unknown>[] = [
    { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: origin + '/' },
      { '@type': 'ListItem', position: 2, name: 'Buy with Bitcoin', item: origin + '/buy' },
      { '@type': 'ListItem', position: 3, name: p.title, item: `${origin}/buy/${p.slug}` } ] },
    { '@context': 'https://schema.org', '@type': 'ItemList', name: `${p.title} shops that accept Bitcoin`,
      numberOfItems: shops.length,
      itemListElement: shops.map((d, i) => ({ '@type': 'ListItem', position: i + 1, name: d.name.trim(), url: origin + shopPath(d.id) })) },
  ]
  if (listed.length > 0) {
    ld.push({
      '@context': 'https://schema.org',
      '@type': 'ItemList',
      name: `Buy ${p.title} with Bitcoin`,
      numberOfItems: listed.length,
      itemListElement: listed.map((prod, i) => {
        const doc = getDoc(prod.shop.id)
        const url = doc && prod.path ? productUrl(doc, prod.path) : ''
        return {
          '@type': 'ListItem',
          position: i + 1,
          item: productJsonLd({
            name: prod.title,
            url: url || undefined,
            image: prod.img,
            brand: p.title,
            price: prod.price,
            currency: prod.currency,
            stock: prod.stock,
            sellerName: prod.shop.name,
          }),
        }
      }),
    })
  }
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('buyBrandWith', { brand: p.title })}</h1>
        <p className="mt-2 text-muted-foreground">
          {t('shopsCount', { n: fmtN(p.shopCount) })} · {t('uiProductsCount', { n: fmtN(p.products) })} · {t('lnAcceptCount', { n: fmtN(p.lightning) })}
        </p>
        {listed.length > 0 && (
          <div className="mt-6">
            {p.kind === 'brand' && catalog ? (
              <div data-infinite-grid="">
                <StaticProductGrid products={listed} labels={labels} rates={rates} eager={0} />
                <InfiniteMore
                  nextHref={pg * BUY_PAGE_SIZE < listTotal ? pageHref(p.slug, pg + 1) : null}
                  prevHref={pg > 1 ? pageHref(p.slug, pg - 1) : null}
                />
              </div>
            ) : <StaticProductGrid products={listed} labels={labels} rates={rates} eager={0} />}
          </div>
        )}
        <ul className="mt-8 flex flex-wrap gap-2">
          {shops.map(d => (
            <li key={d.id}>
              <Link href={shopPath(d.id)} className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1.5 text-sm hover:border-primary/40">
                <StaticShopIcon fav={d.fav} name={d.name} size={16} lazy />
                <span>{d.name.trim()}</span>
              </Link>
            </li>
          ))}
        </ul>
        <p className="mt-8 flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-muted-foreground">
          <Link href="/buy" className="hover:text-foreground">{t('navBuy')}</Link>
          {related.map(r => <Link key={r.slug} href={`/buy/${r.slug}`} className="hover:text-foreground">{r.title}</Link>)}
          {brandRelated.map(r => <Link key={r.slug} href={`/buy/${r.slug}`} className="hover:text-foreground">{r.title}</Link>)}
          {p.slug === 'travel' && <Link href="/flights" className="hover:text-foreground">{t('navFlights')}</Link>}
          {p.slug === 'travel' && <Link href="/hotels" className="hover:text-foreground">{t('navHotels')}</Link>}
          {p.slug === 'travel' && <Link href="/esims" className="hover:text-foreground">{t('esims')}</Link>}
          <Link href="/lightning" className="hover:text-foreground">{t('lightning')}</Link>
          {countries.map(c => <Link key={c.cc} href={`/country/${c.cc.toLowerCase()}`} className="hover:text-foreground">{c.name}</Link>)}
        </p>
      </div>
    </SiteShell>
  )
}
