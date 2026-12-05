import Link from 'next/link'
import type { PublicProduct } from '@/lib/products'
import { proxied } from '@/lib/img-proxy'
import { shopPath } from '@/lib/shop-slug'
import { outboundRel } from '@/lib/affiliates'
import { StaticShopIcon } from '@/components/static-shop-icon'
import { StaticPaymentBadge } from '@/components/static-payment-badge'
import { StaticPrice } from '@/components/static-price'

/** Homepage-mockup product card: borderless white image tile, quiet text block, high-contrast payment badges.
 *  If the image (and its fallbacks) fail, the SiteShell error listener hides the whole card. */
export function HomeMockupCard({ p, rates, eager = false }: { p: PublicProduct; rates?: Record<string, number> | null; eager?: boolean }) {
  const chain = [p.img, p.imgFallback, proxied(p.imgFallback || p.img)].filter((u, i, a) => u && a.indexOf(u) === i)
  const src = chain[0]
  const fb = chain.slice(1).join('|')
  const rel = outboundRel(p.shop.id, p.url)
  return (
    <article data-bl-shop={p.shop.id} data-bl-product={p.title} className="group flex h-full min-w-0 flex-col">
      <a href={p.url} target="_blank" rel={rel} aria-label={p.title}
        className="relative block aspect-square w-full overflow-hidden rounded-2xl bg-white ring-1 ring-black/[0.06] transition-shadow duration-200 group-hover:shadow-[0_8px_30px_-12px_rgba(0,0,0,0.18)] dark:ring-white/10">
        {src ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={src} alt={p.title} width={600} height={600} loading={eager ? 'eager' : 'lazy'} decoding="async" referrerPolicy="no-referrer"
            data-fb={fb || undefined}
            data-ph=""
            className="absolute inset-0 h-full w-full object-contain p-5 transition-transform duration-300 ease-out group-hover:scale-[1.03] sm:p-7" />
        ) : null}
      </a>
      <div className="flex flex-1 flex-col gap-1 px-0.5 pt-3">
        <a href={p.url} target="_blank" rel={rel} className="line-clamp-3 text-[15px] font-medium leading-snug text-foreground hover:underline underline-offset-2">
          {p.title}
        </a>
        <StaticPrice price={p.price} currency={p.currency} rates={rates} className="text-[15px]" />
        <div className="mt-auto flex items-center justify-between gap-2 pt-1.5 min-w-0">
          <Link href={shopPath(p.shop.id)} className="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground">
            <StaticShopIcon fav={p.shop.fav} name={p.shop.name} size={16} lazy />
            <span className="truncate">{p.shop.name}</span>
          </Link>
          <StaticPaymentBadge status={p.shop.vetStatus} className="shrink-0" />
        </div>
      </div>
    </article>
  )
}
