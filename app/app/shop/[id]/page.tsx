import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound, permanentRedirect } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { StaticPaymentBadge } from '@/components/static-payment-badge'
import { StaticShopIcon } from '@/components/static-shop-icon'
import { StaticProductGrid } from '@/components/static-product-grid'
import { ProductLoadMore } from '@/components/product-load-more'
import { Suspense } from 'react'
import { ShopProducts } from '@/components/shop-filters'
import { ShareLink } from '@/components/share-link'
import { ShipCountries } from '@/components/ship-countries'
import { ArrowLeft, ExternalLink, Globe } from 'lucide-react'
import { DOCS, getDocByRef } from '@/lib/listings'
import { outboundRel, shopVisitUrl } from '@/lib/affiliates'
import { canonicalCategory, getVet } from '@/lib/vet'
import { isWorldwide } from '@/lib/country-mapping'
import { getT } from '@/lib/i18n/get-locale'
import { shareMeta } from '@/lib/og-meta'
import { shopText, categoryLabel, countryLabel } from '@/lib/i18n/shop-text'
import { shopPath, shopSlug } from '@/lib/shop-slug'
import { isProdRequest } from '@/lib/site-host-server'
import { listCatalogProducts } from '@/lib/products'
import { productUrl } from '@/lib/listings'
import { LISTABLE, shopIndexable, shopTitle, shopDescription, shopAnswerLine, payPhrase, countryIndexable, jsonLd, productJsonLd, normCategory, NOINDEX_FOLLOW } from '@/lib/seo'
import { fetchPriceRates } from '@/lib/price-rates'
import { shipState } from '@/lib/shipto'
import { serverShipChoice } from '@/lib/visitor-ship-server'

const TEST_SITE = (process.env.NEXT_PUBLIC_TEST_SITE_URL || 'http://localhost:3000')
const PROD_SITE = 'https://bitcoinlistings.org'

function siteBase() {
  return isProdRequest() ? PROD_SITE : TEST_SITE
}

/** Resolve /shop/:id (slug or legacy id). Redirect legacy ids to the slug URL. */
function resolveShop(param: string) {
  const doc = getDocByRef(param)
  if (!doc) return null
  const slug = shopSlug(doc.id)
  if (param !== slug) permanentRedirect(shopPath(doc.id))
  return doc
}

export function generateStaticParams() {
  return DOCS.map(d => ({ id: shopSlug(d.id) }))
}

export function generateMetadata({ params }: { params: { id: string } }): Metadata {
  const { t, locale } = getT()
  const doc = resolveShop(params.id)
  if (!doc) return { title: t('metaShopNotFound') }
  const url = siteBase() + shopPath(doc.id)
  let title = doc.name.trim()
  let description: string
  let ogDescription: string
  if (locale === 'en') {
    title = shopTitle(doc)
    description = shopDescription(doc)
    ogDescription = description
  } else {
    const blurb = (shopText(locale, doc.id, 'sells', doc.sells) || shopText(locale, doc.id, 'description', doc.description) || '').trim()
    description = blurb ? `${title} — ${blurb.slice(0, 160)}` : t('metaShopInDirectory', { name: title })
    ogDescription = blurb ? blurb.slice(0, 200) : t('metaShopGeneric')
  }
  return {
    title: locale === 'en' ? { absolute: title } : title,
    description,
    ...shareMeta({
      title,
      description: ogDescription,
      path: shopPath(doc.id),
      image: { type: 'shop', id: shopSlug(doc.id) },
      locale,
    }),
    alternates: {
      canonical: url,
      languages: { 'x-default': url },
    },
    ...(shopIndexable(doc) ? {} : { robots: NOINDEX_FOLLOW }),
  }
}

const RETAIL = new Set(['e-commerce', 'food & beverages', 'apparel', 'health', 'art & collectibles', 'electronics', 'home', 'fashion & accessories'])

function relatedShops(doc: (typeof DOCS)[number], limit = 4) {
  const cat = normCategory(doc.category).toLowerCase()
  const cc = doc.country?.code
  const same = LISTABLE.filter(d => d.id !== doc.id && !!cat && normCategory(d.category).toLowerCase() === cat)
  const near = same.filter(d => cc && cc !== 'WW' && d.country?.code === cc)
  const rest = same.filter(d => !near.includes(d))
  // stable order: bigger catalogs first, then name
  const key = (d: (typeof DOCS)[number]) => -Number((d as { catCount?: string | number }).catCount || 0)
  const sort = (a: (typeof DOCS)[number], b: (typeof DOCS)[number]) => key(a) - key(b) || a.name.localeCompare(b.name)
  return [...near.sort(sort), ...rest.sort(sort)].slice(0, limit)
}

export default async function ShopPage({ params }: { params: { id: string } }) {
  const doc = resolveShop(params.id)
  if (!doc) notFound()
  const { t, locale } = getT()
  const sells = shopText(locale, doc.id, 'sells', doc.sells)
  const description = shopText(locale, doc.id, 'description', doc.description)
  const shipsTo = shopText(locale, doc.id, 'shipsTo', doc.shipsTo)

  const vet = getVet(doc.id)
  const category = doc.category ? categoryLabel(locale, canonicalCategory(doc.category)) : ''
  const worldwide = doc.country ? isWorldwide(doc.country.name) : false
  const tags = (doc.tags || []).slice(0, 16)

  // Server-rendered first page of products (same query the grid would send), so crawlers see real product names and links.
  const first = await listCatalogProducts({ shopId: doc.id, page: 1, limit: 40 }).catch(() => null)
  // Shop grid default = in stock (hide only explicit sold-out); the client filter component applies the same default.
  const firstInStock = first ? { ...first, products: first.products.filter(p => p.stock !== 'out') } : null
  // Visitor "Ships to" default for the server-rendered grid (the client filter component applies the same default).
  const shipDefault = serverShipChoice(undefined).cc
  const shipBlocked = !!shipDefault && shipState(doc.id, shipDefault) === 'no'
  const rates = (await fetchPriceRates())?.rates || null
  const labels = { inStock: t('inStock'), soldOut: t('soldOut'), preorder: t('preorder'), lightning: t('lightning'), onchain: t('onchain') }
  const origin = siteBase()
  const pay = payPhrase(vet?.status)
  const catNorm = normCategory(doc.category)
  const retail = RETAIL.has(catNorm.toLowerCase())
  const cc = doc.country?.code
  const realCountry = !!cc && cc !== 'WW' && cc !== 'EU'
  const logo = doc.fav ? (doc.fav.startsWith('http') ? doc.fav : origin + doc.fav) : undefined
  const shipC = doc.ship && (doc.ship.l === 'country' || doc.ship.l === 'region') && doc.ship.c?.length ? doc.ship.c : null
  const area = doc.ship && (doc.ship.l === 'worldwide' || doc.ship.w) ? 'Worldwide' : shipC
  const org: Record<string, unknown> = {
    '@type': retail ? 'Store' : 'Organization',
    '@id': origin + shopPath(doc.id) + '#shop',
    name: doc.name.trim(),
    ...(doc.website ? { url: doc.website, sameAs: [doc.website] } : {}),
    ...(doc.sells || doc.description ? { description: (doc.sells || doc.description || '').trim() } : {}),
    ...(logo ? { logo } : {}),
    ...(realCountry && doc.country ? { address: { '@type': 'PostalAddress', addressCountry: doc.country.code } } : {}),
    ...(area ? { areaServed: area } : {}),
    ...(retail && pay ? { paymentAccepted: vet?.status === 'PASS_BOTH' ? 'Bitcoin (Lightning Network), Bitcoin (on-chain)' : vet?.status === 'PASS_LN' ? 'Bitcoin (Lightning Network)' : 'Bitcoin (on-chain)' } : {}),
  }
  const products = first?.products || []
  const ld: Record<string, unknown>[] = [
    {
      '@context': 'https://schema.org', '@type': 'WebPage', '@id': origin + shopPath(doc.id), url: origin + shopPath(doc.id),
      name: shopTitle(doc), isPartOf: { '@id': origin + '/#website' }, about: { '@id': origin + shopPath(doc.id) + '#shop' },
    },
    { '@context': 'https://schema.org', ...org },
    {
      '@context': 'https://schema.org', '@type': 'BreadcrumbList',
      itemListElement: [
        { '@type': 'ListItem', position: 1, name: 'Home', item: origin + '/' },
        { '@type': 'ListItem', position: 2, name: 'Shops', item: origin + '/shops' },
        { '@type': 'ListItem', position: 3, name: doc.name.trim(), item: origin + shopPath(doc.id) },
      ],
    },
  ]
  if (products.length > 0) {
    ld.push({
      '@context': 'https://schema.org', '@type': 'ItemList', name: `${doc.name.trim()} products`,
      numberOfItems: products.length,
      itemListElement: products.map((p, i) => {
        const url = p.path ? productUrl(doc, p.path) : ''
        return {
          '@type': 'ListItem',
          position: i + 1,
          item: productJsonLd({
            name: p.title,
            url: url || undefined,
            image: p.img,
            brand: doc.name.trim(),
            price: p.price,
            currency: p.currency,
            stock: p.stock,
            sellerName: doc.name.trim(),
            sellerUrl: doc.website || (origin + shopPath(doc.id)),
          }),
        }
      }),
    })
  }
  const related = relatedShops(doc)
  const countryHref = realCountry && countryIndexable(cc!) ? `/country/${cc!.toLowerCase()}` : null

  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="px-4 py-8 sm:py-12">
        <div className="mx-auto max-w-6xl">
          <Link href="/search" className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground">
            <ArrowLeft className="h-4 w-4" />
            {t('backToProducts')}
          </Link>

          <article className="mt-6">
            <div className="flex items-start gap-4">
              <div className="flex-shrink-0 rounded-2xl overflow-hidden bg-muted">
                <StaticShopIcon fav={doc.fav} name={doc.name} size={64} className="rounded-2xl" lazy={false} />
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-balance">{doc.name.trim()}</h1>
                  <StaticPaymentBadge status={vet?.status} lightning={labels.lightning} onchain={labels.onchain} />
                </div>
                <p className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted-foreground">
                  {category && <span>{category}</span>}
                  {category && doc.country && <span className="text-border">·</span>}
                  {doc.country && (
                    <span className="inline-flex items-center gap-1.5">
                      {worldwide ? (
                        <Globe className="h-3.5 w-3.5" />
                      ) : doc.country.flagUrl ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={doc.country.flagUrl} alt="" className="h-3.5 w-3.5 rounded-[2px] object-cover" />
                      ) : null}
                      {worldwide ? t('shipsWorldwide') : countryHref ? (
                        <Link href={countryHref} className="hover:text-foreground hover:underline">{countryLabel(locale, doc.country.code, doc.country.name)}</Link>
                      ) : countryLabel(locale, doc.country.code, doc.country.name)}
                    </span>
                  )}
                  {shipsTo && (
                    <span className="w-full sm:w-auto">{t('shipsToLine', { where: shipsTo })}</span>
                  )}
                </p>
              </div>
            </div>

            {locale === 'en' && (
              <p className="mt-4 text-sm text-muted-foreground">{shopAnswerLine(doc, catNorm)}</p>
            )}
            {sells && (
              <p className="mt-6 text-lg leading-relaxed">{sells}</p>
            )}
            <ShipCountries ship={doc.ship} locale={locale} />
            {description && (doc.description || '').trim() !== (doc.sells || '').trim() && (
              <p className="mt-3 text-muted-foreground leading-relaxed">{description}</p>
            )}

            <div className="mt-6 flex flex-wrap items-center gap-3">
              {doc.website && (
                <a
                  href={shopVisitUrl(doc)}
                  target="_blank"
                  rel={outboundRel(doc.id, doc.website, 'shop')}
                  className="inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90"
                >
                  {t('visitShop')}
                  <ExternalLink className="h-4 w-4" />
                </a>
              )}
              <ShareLink title={doc.name.trim()} label={t('share')} copiedLabel={t('linkCopied')} />
              <a href={`/report?shop=${doc.id}`} className="text-sm text-muted-foreground hover:text-foreground">
                {t('reportProblem')}
              </a>
            </div>

            {locale === 'en' && tags.length > 0 && (
              <div className="mt-8">
                <h2 className="text-sm font-medium text-muted-foreground mb-2">{t('sellsHeading')}</h2>
                <div className="flex flex-wrap gap-1.5">
                  {tags.map(t => (
                    <span key={t} className="rounded-full bg-muted px-2.5 py-1 text-xs">{t}</span>
                  ))}
                </div>
              </div>
            )}

            <div className="mt-10">
              <h2 className="text-lg font-semibold tracking-tight mb-4">{t('products')}</h2>
              <Suspense fallback={<>
                <noscript>{!shipBlocked && firstInStock?.products?.length ? <StaticProductGrid products={firstInStock.products} labels={labels} rates={rates} eager={4} /> : null}</noscript>
                <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4" aria-hidden="true" data-shop-grid-skeleton>
                  {Array.from({ length: 8 }).map((_, i) => (
                    <div key={i} className="animate-pulse overflow-hidden rounded-lg border bg-card">
                      <div className="aspect-square bg-muted" />
                      <div className="space-y-2 p-3">
                        <div className="h-3 w-5/6 rounded bg-muted" />
                        <div className="h-3 w-2/3 rounded bg-muted" />
                        <div className="h-3 w-1/3 rounded bg-muted" />
                      </div>
                    </div>
                  ))}
                </div>
              </>}>
                <ShopProducts shopId={doc.id} defaultShips={shipDefault}
                  fallback={<>
                    {!shipBlocked && firstInStock?.products?.length ? <StaticProductGrid products={firstInStock.products} labels={labels} rates={rates} eager={4} /> : null}
                  </>}
                  unavailableFallback={<>
                    {!shipBlocked && first?.products?.length ? <StaticProductGrid products={first.products} labels={labels} rates={rates} eager={4} /> : null}
                    {!shipBlocked && first?.hasMore ? <ProductLoadMore shopId={doc.id} startPage={2} /> : null}
                  </>} />
              </Suspense>
            </div>
            {related.length > 0 && (
              <nav className="mt-12" aria-label={category || t('shops')}>
                <h2 className="text-sm font-medium text-muted-foreground mb-2">{category || t('shops')}</h2>
                <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm">
                  {related.map(r => (
                    <li key={r.id}><Link href={shopPath(r.id)} className="text-primary hover:underline">{r.name.trim()}</Link></li>
                  ))}
                  <li><Link href="/shops" className="text-muted-foreground hover:text-foreground">{t('allShopsNav')}</Link></li>
                </ul>
              </nav>
            )}
          </article>
        </div>
      </div>
    </SiteShell>
  )
}
