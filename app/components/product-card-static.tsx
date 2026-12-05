import Link from 'next/link'
import type { PublicProduct } from '@/lib/products'
import { proxied } from '@/lib/img-proxy'
import { shopPath } from '@/lib/shop-slug'
import { outboundRel } from '@/lib/affiliates'
import { StaticShopIcon } from '@/components/static-shop-icon'
import { StaticPaymentBadge } from '@/components/static-payment-badge'
import { StaticPrice } from '@/components/static-price'

export type CardLabels = {
  inStock: string
  soldOut: string
  preorder: string
  lightning: string
  onchain: string
}

function StockLabel({ stock, labels }: { stock?: string; labels: CardLabels }) {
  if (stock === 'in') return <span className="text-xs text-emerald-700 dark:text-emerald-400">{labels.inStock}</span>
  if (stock === 'out') return <span className="text-xs text-muted-foreground">{labels.soldOut}</span>
  if (stock === 'preorder') return <span className="text-xs text-muted-foreground">{labels.preorder}</span>
  return null
}

function BrandTile({ p }: { p: PublicProduct }) {
  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 overflow-hidden bg-[hsl(30_10%_7%)] px-3">
      <span aria-hidden="true" className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(247,147,26,0.28),transparent_68%)]" />
      <span className="relative rounded-2xl bg-white p-2.5 shadow-md ring-1 ring-primary/35">
        <StaticShopIcon fav={p.shop.fav} name={p.shop.name} size={56} lazy />
      </span>
      <span className="relative text-xs font-medium text-zinc-100 text-center line-clamp-2">{p.title}</span>
    </div>
  )
}

function Photo({ p, eager, priority }: { p: PublicProduct; eager: boolean; priority: boolean }) {
  const chain = [p.img, p.imgFallback, proxied(p.imgFallback || p.img)].filter((u, i, a) => u && a.indexOf(u) === i)
  const src = chain[0]
  if (!src) return <BrandTile p={p} />
  const fb = chain.slice(1).join('|')
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={p.title}
      width={600}
      height={600}
      loading={eager ? 'eager' : 'lazy'}
      fetchPriority={priority ? 'high' : 'auto'}
      decoding="async"
      referrerPolicy="no-referrer"
      data-fb={fb || undefined}
      data-ph=""
      className="absolute inset-0 h-full w-full object-contain p-3 transition-transform duration-200 group-hover:scale-[1.03]"
    />
  )
}

export function ProductCardStatic({
  p,
  labels,
  rates,
  eager = false,
  priority = false,
}: {
  p: PublicProduct
  labels: CardLabels
  rates?: Record<string, number> | null
  eager?: boolean
  priority?: boolean
}) {
  const photo = <Photo p={p} eager={eager} priority={priority} />
  return (
    <article data-bl-shop={p.shop.id} data-bl-product={p.title} className="group flex min-w-0 flex-col rounded-2xl border border-border bg-card overflow-hidden shadow-sm hover:border-primary/40 hover:shadow-md transition">
      <div className="relative aspect-square w-full bg-background">
        {p.url ? (
          <a href={p.url} target="_blank" rel={outboundRel(p.shop.id, p.url)} className="absolute inset-0" aria-label={p.title}>
            {photo}
          </a>
        ) : photo}
      </div>
      <div className="p-3 flex flex-col gap-1.5 flex-1">
        {p.url ? (
          <a href={p.url} target="_blank" rel={outboundRel(p.shop.id, p.url)} className="text-sm font-medium leading-snug line-clamp-2 hover:text-primary">
            {p.title}
          </a>
        ) : (
          <span className="text-sm font-medium leading-snug line-clamp-2">{p.title}</span>
        )}
        <StaticPrice price={p.price} currency={p.currency} rates={rates} soldOut={p.stock === 'out'} />
        <StockLabel stock={p.stock} labels={labels} />
        <div className="mt-auto pt-1 flex items-center gap-1.5 min-w-0">
          <Link href={shopPath(p.shop.id)} className="flex items-center gap-1.5 min-w-0 text-xs text-muted-foreground hover:text-foreground">
            <StaticShopIcon fav={p.shop.fav} name={p.shop.name} size={16} lazy />
            <span className="truncate">{p.shop.name}</span>
          </Link>
          <StaticPaymentBadge status={p.shop.vetStatus} lightning={labels.lightning} onchain={labels.onchain} className="flex-shrink-0 scale-90 origin-right" />
        </div>
      </div>
    </article>
  )
}
