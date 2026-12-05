'use client'

import Link from 'next/link'
import { useState } from 'react'
import { ShopIcon } from '@/components/shop-icon'
import { PaymentBadge } from '@/components/payment-badge'
import { PriceTag } from '@/components/price-tag'
import type { PublicProduct } from '@/lib/products'
import { useI18n } from '@/components/i18n-provider'
import type { MessageKey } from '@/lib/i18n/messages'
import { proxied } from '@/lib/img-proxy'
import { shopPath } from '@/lib/shop-slug'
import { outboundRel } from '@/lib/affiliates'

export function StockLabel({ stock, className = '' }: { stock?: string; className?: string }) {
  const { t } = useI18n()
  if (stock === 'in') return <span className={`text-xs text-emerald-700 dark:text-emerald-400 ${className}`}>{t('inStock')}</span>
  if (stock === 'out') return <span className={`text-xs text-muted-foreground ${className}`}>{t('soldOut')}</span>
  if (stock === 'preorder') return <span className={`text-xs text-muted-foreground ${className}`}>{t('preorder')}</span>
  return null
}

/** The shop publishes no photo for this product (services, VPS plans, some sitemap shops): show the
 *  shop's own icon plus the product name on a dark/orange branded tile, never an invented product photo. */
export function BrandTile({ p, big = false }: { p: PublicProduct; big?: boolean }) {
  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 overflow-hidden bg-[hsl(30_10%_7%)] px-3">
      <span aria-hidden="true" className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(247,147,26,0.28),transparent_68%)]" />
      <span className="relative rounded-2xl bg-white p-2.5 shadow-md ring-1 ring-primary/35">
        <ShopIcon fav={p.shop.fav} lightning={p.shop.vetStatus === 'PASS_LN'} size={big ? 96 : 56} />
      </span>
      <span className={`relative ${big ? 'text-sm' : 'text-xs'} font-medium text-zinc-100 text-center line-clamp-2`}>{p.title}</span>
    </div>
  )
}

function Photo({ p }: { p: PublicProduct }) {
  // shop image -> smaller stored variant -> same-origin proxy (hotlink-blocked shops) -> placeholder
  const chain = [p.img, p.imgFallback, proxied(p.imgFallback || p.img)].filter((u, i, a) => u && a.indexOf(u) === i)
  const [idx, setIdx] = useState(0)
  const src = chain[idx]
  const dead = !src
  if (dead) return <BrandTile p={p} />
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={p.title}
      width={600}
      height={600}
      loading="lazy"
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => setIdx(i => i + 1)}
      className="absolute inset-0 h-full w-full object-contain p-3 transition-transform duration-200 group-hover:scale-[1.03]"
    />
  )
}

export function ProductCard({ p, onQuickView }: { p: PublicProduct; onQuickView?: (p: PublicProduct) => void }) {
  const { t } = useI18n()
  return (
    <article data-bl-shop={p.shop.id} data-bl-product={p.title} className="group flex min-w-0 flex-col rounded-2xl border border-border bg-card overflow-hidden shadow-sm hover:border-primary/40 hover:shadow-md transition">
      <div className="relative aspect-square w-full bg-background">
        {p.url ? (
          <a href={p.url} target="_blank" rel={outboundRel(p.shop.id, p.url)} className="absolute inset-0" aria-label={p.title}>
            <Photo p={p} />
          </a>
        ) : (
          <Photo p={p} />
        )}
        {onQuickView && (
          <button
            type="button"
            onClick={() => onQuickView(p)}
            className="absolute bottom-2 right-2 rounded-full bg-background/95 border border-border px-3 py-1 text-xs font-medium opacity-100 sm:opacity-0 sm:group-hover:opacity-100 focus:opacity-100 transition"
          >
            {t('quickView')}
          </button>
        )}
      </div>
      <div className="p-3 flex flex-col gap-1.5 flex-1">
        {p.url ? (
          <a href={p.url} target="_blank" rel={outboundRel(p.shop.id, p.url)} className="text-sm font-medium leading-snug line-clamp-2 hover:text-primary">
            {p.title}
          </a>
        ) : (
          <span className="text-sm font-medium leading-snug line-clamp-2">{p.title}</span>
        )}
        <PriceTag price={p.price} currency={p.currency} priceCheckedAt={p.priceCheckedAt} soldOut={p.stock === 'out'} />
        <StockLabel stock={p.stock} />
        {p.shop.shipMatch && <ShipMatchLine m={p.shop.shipMatch} />}
        <div className="mt-auto pt-1 flex items-center gap-1.5 min-w-0">
          <Link href={shopPath(p.shop.id)} className="flex items-center gap-1.5 min-w-0 text-xs text-muted-foreground hover:text-foreground">
            <ShopIcon fav={p.shop.fav} lightning={p.shop.vetStatus === 'PASS_LN'} size={16} />
            <span className="truncate">{p.shop.name}</span>
          </Link>
          <PaymentBadge status={p.shop.vetStatus} className="flex-shrink-0 scale-90 origin-right" />
        </div>
      </div>
    </article>
  )
}

const REGION_KEY: Record<string, MessageKey> = {
  EUROPE: 'esimEurope', NORDICS: 'shipRNordics', NA: 'regionNorthAmerica', GCC: 'shipRGulf',
  LATAM: 'esimLatinAmerica', SADC: 'shipRSouthernAfrica', INTL: 'shipRIntl',
}

/** How the shop matched the selected "Ships to" country: its own country list, a region it names, or worldwide. */
function ShipMatchLine({ m }: { m: NonNullable<PublicProduct['shop']['shipMatch']> }) {
  const { t, locale } = useI18n()
  const loc = locale === 'pcm' ? 'en' : locale
  let where = m.cc || ''
  try { where = (m.cc && new Intl.DisplayNames([loc, 'en'], { type: 'region' }).of(m.cc)) || where } catch { /* code */ }
  const region = m.region ? (m.region === 'EU' ? 'EU' : m.region === 'EEA' ? 'EEA' : REGION_KEY[m.region] ? t(REGION_KEY[m.region]) : m.region) : t('shipTheRegion')
  const text = m.level === 'country' ? t('shipsToLine', { where })
    : m.level === 'worldwide' ? t('shipsWorldwidePhrase')
    : m.level === 'region' ? `${t('shipsToLine', { where: region })} · ${t('shipRegionOnly')}`
    : m.level === 'domestic' ? `${t('shipsWithinPrefix')} ${where} · ${t('shipOtherDestUnknown')}`
    : m.level === 'digital' ? `${m.service ? t('shipService') : t('shipDigital')} · ${m.online ? t('shipDeliveredOnline') : t('shipNoShipping')}`
    : t('shopBasedInUnknown', { where })
  return <span className={`text-xs ${m.level === 'country' || m.level === 'worldwide' || (m.level === 'digital' && m.online) ? 'text-foreground' : 'text-muted-foreground'}`} data-ship-level={m.level}>{text}</span>
}
