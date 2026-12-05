import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { BetaPill } from '@/components/beta-pill'
import { StaticPaymentBadge } from '@/components/static-payment-badge'
import { shopPath } from '@/lib/shop-slug'
import { formatDateLabel, formatPrice, fiatToUsd, formatUsdApprox, parseAmount } from '@/lib/money'
import { fetchPriceRates } from '@/lib/price-rates'
import { getDoc } from '@/lib/listings'
import { prototypesAllowed, PROTOTYPE_ROBOTS } from '@/lib/prototypes-admin'
import { alertWatch, protoProduct, liveSats, satsLabel } from '@/lib/prototypes'

export const dynamic = 'force-dynamic'

export async function generateMetadata({ params }: { params: { slug: string } }): Promise<Metadata> {
  const w = alertWatch(params.slug)
  if (!w || !(await prototypesAllowed())) return { title: 'Not found', robots: PROTOTYPE_ROBOTS }
  return { title: { absolute: `Price-drop alert: ${w.title}` }, robots: PROTOTYPE_ROBOTS }
}

export default async function AlertPage({ params }: { params: { slug: string } }) {
  if (!(await prototypesAllowed())) notFound()
  const w = alertWatch(params.slug)
  if (!w) notFound()
  const rates = (await fetchPriceRates())?.rates || null
  const product = protoProduct(w)
  const doc = getDoc(w.shop)
  const price = product?.price || w.lastPrice
  const cur = (product?.currency || w.lastCur || '').toUpperCase()
  const nowSats = liveSats(price, cur, rates)
  const amount = parseAmount(price || '')
  const usd = amount != null && cur && rates && cur !== 'USD' ? fiatToUsd(amount, cur, rates) : null
  const priceLabel = formatPrice(price || '', cur)
  const events = [...w.events].reverse()
  const lastDrop = events[0] || null
  const shopName = doc?.name?.trim() || w.shopSlug
  const shopUrl = product?.url || ''
  return (
    <SiteShell>
      <div className="mx-auto max-w-5xl px-4 py-8 sm:py-10">
        <p className="mb-4 text-sm text-muted-foreground">
          <Link href="/alerts" className="hover:text-foreground">← Price-drop alerts</Link>
        </p>
        <div className="grid gap-6 md:grid-cols-[minmax(0,440px)_1fr] md:gap-10">
          <div className="flex aspect-square w-full items-center justify-center overflow-hidden rounded-2xl border border-border bg-white">
            {(product?.img || w.img) ? (
              <img src={product?.img || w.img} alt={w.title} className="h-full w-full object-contain p-4" />
            ) : null}
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <BetaPill />
              <span className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Price-drop alert</span>
            </div>
            <h1 className="mt-2 break-words text-2xl font-bold leading-tight tracking-tight sm:text-3xl">{w.title}</h1>
            <p className="mt-2 flex flex-wrap items-center gap-2 text-sm">
              <Link href={shopPath(w.shop)} className="font-medium hover:underline">{shopName}</Link>
              {product ? <StaticPaymentBadge status={product.shop.vetStatus} /> : null}
            </p>

            <div className="mt-5 flex flex-wrap items-baseline gap-x-3 gap-y-1">
              {priceLabel ? <span className="text-3xl font-bold tabular-nums">{priceLabel}</span> : null}
              {usd != null ? <span className="text-base text-muted-foreground tabular-nums">≈&nbsp;{formatUsdApprox(usd)}</span> : null}
              {nowSats != null ? <span className="text-base font-semibold tabular-nums">{satsLabel(nowSats)} <span className="text-xs font-normal text-muted-foreground">at current BTC rate</span></span> : null}
            </div>

            {lastDrop ? (
              <div className="mt-5 rounded-xl border-2 border-emerald-600 bg-emerald-50 px-4 py-3 text-emerald-950 dark:bg-emerald-950/30 dark:text-emerald-100">
                <p className="text-lg font-bold">Price dropped {lastDrop.pct}%</p>
                <p className="mt-0.5 text-base tabular-nums">
                  {satsLabel(lastDrop.satsBefore)} → <span className="font-bold">{satsLabel(lastDrop.satsAfter)}</span>
                </p>
                <p className="mt-0.5 text-xs opacity-80">Sats at the refresh on {formatDateLabel(lastDrop.at)}</p>
                {lastDrop.testData ? (
                  <p className="mt-1 inline-block rounded-full border border-emerald-700/40 px-2 py-0.5 text-xs font-medium">Test data (simulated baseline)</p>
                ) : null}
              </div>
            ) : (
              <div className="mt-5 rounded-xl border border-border bg-card px-4 py-3">
                <p className="font-semibold">No price drop yet</p>
                <p className="mt-0.5 text-sm text-muted-foreground tabular-nums">Watching from {satsLabel(w.baselineSats)} ({formatDateLabel(w.baselineAt)})</p>
              </div>
            )}

            {shopUrl ? (
              <a href={shopUrl} target="_blank" rel="noopener noreferrer nofollow"
                className="mt-5 inline-flex w-full items-center justify-center rounded-full bg-[#F7931A] px-6 py-3 text-base font-bold text-[#0B0F19] hover:brightness-95 sm:w-auto">
                Go to shop →
              </a>
            ) : null}

            <h2 className="mt-8 text-lg font-semibold">Price history</h2>
            <ul className="mt-2 divide-y divide-border rounded-xl border border-border text-sm">
              <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2">
                <span className="text-muted-foreground">{formatDateLabel(w.createdAt)}</span>
                <span className="tabular-nums">Follow started · {satsLabel(w.events.length ? w.events[0].satsBefore : w.baselineSats)}{w.events.length && w.events[0].testData ? ' (test data)' : ''}</span>
              </li>
              {w.events.map((e, i) => (
                <li key={i} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2">
                  <span className="text-muted-foreground">{formatDateLabel(e.at)}</span>
                  <span className="flex flex-wrap items-center gap-2 tabular-nums">
                    <span>{satsLabel(e.satsBefore)} → <span className="font-semibold">{satsLabel(e.satsAfter)}</span></span>
                    <span className="font-semibold text-emerald-700">−{e.pct}%</span>
                    {e.testData ? <span className="rounded-full border border-border px-2 py-0.5 text-xs text-muted-foreground">Test data</span> : null}
                  </span>
                </li>
              ))}
              {w.lastCheckedAt ? (
                <li className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2">
                  <span className="text-muted-foreground">{formatDateLabel(w.lastCheckedAt)}</span>
                  <span className="tabular-nums">
                    {w.status === 'missing' ? 'Not in the catalog' : <>Last refresh · {w.lastSats != null ? satsLabel(w.lastSats) : '—'} (sats at that refresh)</>}
                  </span>
                </li>
              ) : null}
            </ul>
          </div>
        </div>
      </div>
    </SiteShell>
  )
}
