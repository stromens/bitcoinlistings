import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { StaticProductGrid } from '@/components/static-product-grid'
import { BetaPill } from '@/components/beta-pill'
import { getDoc, productUrl } from '@/lib/listings'
import { fmtN, jsonLd, productJsonLd } from '@/lib/seo'
import { fetchPriceRates } from '@/lib/price-rates'
import { prototypesAllowed, PROTOTYPE_ROBOTS } from '@/lib/prototypes-admin'
import { bestPage, bestPages, bestItemsLive, satsLabel } from '@/lib/prototypes'

export const dynamic = 'force-dynamic'

export async function generateMetadata({ params }: { params: { slug: string } }): Promise<Metadata> {
  const p = bestPage(params.slug)
  if (!p || !(await prototypesAllowed())) return { title: 'Not found', robots: PROTOTYPE_ROBOTS }
  return { title: { absolute: p.title }, robots: PROTOTYPE_ROBOTS }
}

export default async function BestSlugPage({ params }: { params: { slug: string } }) {
  if (!(await prototypesAllowed())) notFound()
  const p = bestPage(params.slug)
  if (!p) notFound()
  const rates = (await fetchPriceRates())?.rates || null
  const items = bestItemsLive(p, rates)
  if (!items.length) notFound()
  const labels = { inStock: 'In stock', soldOut: 'Sold out', preorder: 'Pre-order', lightning: 'Lightning', onchain: 'On-chain' }
  const shops = new Set(items.map(x => x.shop.id)).size
  const ld = {
    '@context': 'https://schema.org',
    '@type': 'ItemList',
    name: p.title,
    numberOfItems: items.length,
    itemListElement: items.map((product, i) => {
      const doc = getDoc(product.shop.id)
      const url = doc && product.path ? productUrl(doc, product.path) : ''
      return {
        '@type': 'ListItem',
        position: i + 1,
        item: productJsonLd({
          name: product.title,
          url: url || undefined,
          image: product.img,
          price: product.price,
          currency: product.currency,
          stock: product.stock,
          sellerName: product.shop.name,
        }),
      }
    }),
  }
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto max-w-6xl px-4 py-10">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{p.h1}</h1>
          <BetaPill />
        </div>
        <p className="mt-2 text-muted-foreground">
          {fmtN(items.length)} products · {fmtN(shops)} shops · up to {satsLabel(p.maxSats)}
        </p>
        <div className="mt-6">
          <StaticProductGrid products={items} labels={labels} rates={rates} eager={6} />
        </div>
        <p className="mt-8 flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-muted-foreground">
          <Link href="/best" className="hover:text-foreground">Best</Link>
          {bestPages().filter(x => x.slug !== p.slug).map(x => (
            <Link key={x.slug} href={`/best/${x.slug}`} className="hover:text-foreground">{x.h1}</Link>
          ))}
        </p>
      </div>
    </SiteShell>
  )
}
