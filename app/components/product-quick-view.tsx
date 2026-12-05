'use client'

import { useEffect, useRef, useState } from 'react'
import { useBackToClose } from '@/hooks/use-back-to-close'
import { proxied } from '@/lib/img-proxy'
import Link from 'next/link'
import { X, ExternalLink } from 'lucide-react'
import { ShopIcon } from '@/components/shop-icon'
import { PaymentBadge } from '@/components/payment-badge'
import { PriceTag } from '@/components/price-tag'
import { ProductCard, StockLabel, BrandTile } from '@/components/product-card'
import type { PublicProduct } from '@/lib/products'
import { shopPath } from '@/lib/shop-slug'
import { outboundRel } from '@/lib/affiliates'
import { useI18n } from '@/components/i18n-provider'

type LivePrice = {
  source: 'live' | 'stored'
  price: string
  currency: string
  soldOut: boolean
  stock?: string
  checkedAt: string
  storedPrice: string
  storedCurrency: string
  storedCheckedAt: string
}

export function ProductQuickView({
  product,
  related,
  onClose,
  onQuickView,
}: {
  product: PublicProduct
  related: PublicProduct[]
  onClose: () => void
  onQuickView?: (p: PublicProduct) => void
}) {
  const { t } = useI18n()
  const closeRef = useRef<HTMLButtonElement>(null)
  const prev = useRef<HTMLElement | null>(null)
  const [live, setLive] = useState<LivePrice | null>(null)
  const [checking, setChecking] = useState(false)
  const dismissPreview = useBackToClose(true, onClose, product.url)

  useEffect(() => {
    prev.current = document.activeElement as HTMLElement
    closeRef.current?.focus()
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') dismissPreview() }
    document.addEventListener('keydown', onKey)
    const orig = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = orig
      prev.current?.focus()
    }
  }, [product.url])

  useEffect(() => {
    if (!product.shop.id || !product.path) return
    let cancelled = false
    setLive(null)
    setChecking(true)
    const q = new URLSearchParams({ shop: product.shop.id, path: product.path })
    fetch('/api/live-price?' + q.toString())
      .then(r => r.ok ? r.json() : null)
      .then((j: LivePrice | null) => { if (!cancelled && j && j.price != null) setLive(j) })
      .catch(() => {})
      .finally(() => { if (!cancelled) setChecking(false) })
    return () => { cancelled = true }
  }, [product.shop.id, product.path])

  const price = live?.price || product.price
  const currency = live?.currency || product.currency
  const liveStock = live?.source === 'live' && live.stock !== undefined && live.stock !== null
    ? (live.stock || (live.soldOut ? 'out' : ''))
    : ''
  const stock = liveStock || product.stock || ''
  const soldOut = stock === 'out'

  const isLive = live?.source === 'live' && !soldOut && !!live.price
  const checkedAt = isLive ? live?.checkedAt : (live?.storedCheckedAt || product.priceCheckedAt)

  return (
    <div className="fixed inset-0 z-[80] flex items-end sm:items-center justify-center p-0 sm:p-6" role="dialog" aria-modal="true" aria-labelledby="qv-title">
      <button type="button" className="absolute inset-0 bg-black/50" aria-label={t('close')} onClick={dismissPreview} />
      <div className="relative z-10 w-full sm:max-w-3xl max-h-[92vh] overflow-y-auto rounded-t-3xl sm:rounded-3xl border border-border bg-background shadow-xl">
        <button ref={closeRef} type="button" onClick={dismissPreview} className="absolute top-3 right-3 z-10 rounded-full border border-border bg-card p-2" aria-label={t('close')}>
          <X className="h-4 w-4" />
        </button>
        <div className="grid sm:grid-cols-2 gap-0">
          <div className="relative aspect-square bg-muted/40">
            {product.img ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img key={product.img} src={product.img} alt={product.title} className="absolute inset-0 h-full w-full object-contain p-6" referrerPolicy="no-referrer"
                onError={(e) => {
                  const el = e.currentTarget
                  const next = [product.imgFallback, proxied(product.imgFallback || product.img)].filter(Boolean) as string[]
                  const i = Number(el.dataset.fb || 0)
                  if (i < next.length) { el.dataset.fb = String(i + 1); el.src = next[i] } else { el.style.visibility = 'hidden' }
                }} />
            ) : (
              <BrandTile p={product} big />
            )}
          </div>
          <div data-bl-shop={product.shop.id} data-bl-product={product.title} className="p-5 sm:p-6 flex flex-col">
            <h2 id="qv-title" className="text-xl font-semibold tracking-tight text-balance pr-8">{product.title}</h2>
            <div className="mt-3">
              <PriceTag
                price={price}
                currency={currency}
                priceCheckedAt={checkedAt}
                soldOut={soldOut}
                live={isLive}
                className="text-lg"
              />
              <StockLabel stock={stock} className="block mt-1" />
              {!price && !soldOut && !checking && <p className="text-sm text-muted-foreground">{t('noPriceOnFeed')}</p>}
              {checking && !live && <p className="text-[11px] text-muted-foreground/80">{t('checkingLivePrice')}</p>}
            </div>
            <Link href={shopPath(product.shop.id)} className="mt-4 inline-flex items-center gap-2 text-sm hover:text-primary min-w-0">
              <ShopIcon fav={product.shop.fav} lightning={product.shop.vetStatus === 'PASS_LN'} size={20} />
              <span className="truncate font-medium">{product.shop.name}</span>
              <PaymentBadge status={product.shop.vetStatus} />
            </Link>
            {product.url && (
              <a href={product.url} target="_blank" rel={outboundRel(product.shop.id, product.url)} className="mt-6 inline-flex items-center justify-center gap-2 rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground hover:bg-primary/90">
                {t('viewOnShopSite')}
                <ExternalLink className="h-4 w-4" />
              </a>
            )}
          </div>
        </div>
        {related.length > 0 && (
          <div className="border-t border-border p-5 sm:p-6">
            <h3 className="text-sm font-semibold mb-3">{t('relatedProducts')}</h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
              {related.slice(0, 3).map(r => (
                <ProductCard key={r.url + r.title} p={r} onQuickView={onQuickView} />
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
