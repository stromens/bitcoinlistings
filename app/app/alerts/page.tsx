import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { BetaPill } from '@/components/beta-pill'
import { StaticPaymentBadge } from '@/components/static-payment-badge'
import { fmtN } from '@/lib/seo'
import { formatPrice } from '@/lib/money'
import { fetchPriceRates } from '@/lib/price-rates'
import { getDoc } from '@/lib/listings'
import { prototypesAllowed, PROTOTYPE_ROBOTS } from '@/lib/prototypes-admin'
import { alertWatches, protoProduct, liveSats, satsLabel, ALERT_THRESHOLD_PCT } from '@/lib/prototypes'

export const dynamic = 'force-dynamic'

export async function generateMetadata(): Promise<Metadata> {
  if (!(await prototypesAllowed())) return { title: 'Not found', robots: PROTOTYPE_ROBOTS }
  return { title: { absolute: 'Price-drop alerts' }, robots: PROTOTYPE_ROBOTS }
}

export default async function AlertsIndexPage() {
  if (!(await prototypesAllowed())) notFound()
  const rates = (await fetchPriceRates())?.rates || null
  const cards = alertWatches().map(w => {
    const product = protoProduct(w)
    const price = product?.price || w.lastPrice
    const cur = (product?.currency || w.lastCur || '').toUpperCase()
    const nowSats = liveSats(price, cur, rates)
    const lastDrop = w.events.length ? w.events[w.events.length - 1] : null
    return { w, product, priceLabel: formatPrice(price || '', cur), nowSats, lastDrop, shopName: getDoc(w.shop)?.name?.trim() || w.shopSlug }
  })
  return (
    <SiteShell>
      <div className="mx-auto max-w-6xl px-4 py-8 sm:py-10">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">Price-drop alerts</h1>
          <BetaPill />
        </div>
        <p className="mt-2 text-muted-foreground">{fmtN(cards.length)} watches · alert at −{ALERT_THRESHOLD_PCT}%</p>
        {cards.length > 0 && (
          <ul className="mt-6 grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 lg:grid-cols-4">
            {cards.map(({ w, product, priceLabel, nowSats, lastDrop, shopName }) => (
              <li key={w.slug} className="min-w-0">
                <Link href={`/alerts/${w.slug}`} className="flex h-full flex-col overflow-hidden rounded-2xl border border-border bg-card hover:border-primary/40">
                  <div className="flex aspect-square w-full items-center justify-center bg-white">
                    {(product?.img || w.img) ? <img src={product?.img || w.img} alt={w.title} className="h-full w-full object-contain p-3" loading="lazy" /> : null}
                  </div>
                  <div className="flex flex-1 flex-col gap-1.5 p-3">
                    {lastDrop ? (
                      <span className="inline-flex w-fit flex-wrap items-center gap-1 rounded-full bg-emerald-600 px-2 py-0.5 text-xs font-bold text-white">
                        −{lastDrop.pct}%{lastDrop.testData ? ' · Test data' : ''}
                      </span>
                    ) : (
                      <span className="inline-flex w-fit rounded-full border border-border px-2 py-0.5 text-xs font-medium text-muted-foreground">Watching</span>
                    )}
                    <span className="break-words text-sm font-semibold leading-snug sm:text-base">{w.title}</span>
                    <span className="flex flex-wrap items-baseline gap-x-2 text-sm tabular-nums">
                      {priceLabel ? <span className="font-semibold">{priceLabel}</span> : null}
                      {nowSats != null ? <span className="text-xs text-muted-foreground">{satsLabel(nowSats)}</span> : null}
                    </span>
                    {lastDrop ? (
                      <span className="text-xs text-muted-foreground tabular-nums">{satsLabel(lastDrop.satsBefore)} → {satsLabel(lastDrop.satsAfter)} at refresh</span>
                    ) : null}
                    <span className="mt-auto flex flex-wrap items-center gap-1.5 pt-1 text-xs text-muted-foreground">
                      <span className="break-words">{shopName}</span>
                      {product ? <StaticPaymentBadge status={product.shop.vetStatus} /> : null}
                    </span>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </SiteShell>
  )
}
