'use client'

import { useEffect, useRef, useState } from 'react'
import { Loader2 } from 'lucide-react'
import { ProductCard } from '@/components/product-card'
import { ProductQuickView } from '@/components/product-quick-view'
import type { PublicProduct } from '@/lib/products'
import { useI18n } from '@/components/i18n-provider'
import { shopPath } from '@/lib/shop-slug'
import { trackSearch } from '@/lib/track-client'

type ShopMatch = { id: string; name: string; website?: string; fav?: string; sells?: string; category?: string; vetStatus?: string | null }

function withSoldOutLast(list: PublicProduct[]) {
  return [...list].sort((a, b) => Number(a.stock === 'out') - Number(b.stock === 'out'))
}

function toPublic(p: any): PublicProduct {
  return {
    title: p.title,
    url: p.url,
    path: p.path || '',
    img: p.img,
    imgFallback: p.imgFallback || '',
    price: p.price || '',
    currency: p.currency || '',
    stock: p.stock || '',
    priceCheckedAt: p.priceCheckedAt || '',
    catalogSrc: p.catalogSrc || '',
    node: undefined,
    shop: {
      id: p.shop.id,
      name: p.shop.name,
      fav: p.shop.fav,
      vetStatus: p.shop.vetStatus || null,
      country: p.shop.country || null,
      category: p.shop.category,
      shipsTo: p.shop.shipsTo,
      createdAt: p.shop.createdAt,
    },
  }
}

export function ProductGrid({
  q,
  country = 'all',
  payment = 'all',
  lightning,
  category = 'all',
  seed,
  shopId,
  ssrMeta,
}: {
  q: string
  country?: string
  payment?: string
  lightning?: string
  category?: string
  seed?: PublicProduct[]
  shopId?: string
  /** Server-rendered first page (shop pages): shown at once, no spinner, no refetch of page 1. */
  ssrMeta?: { total: number; hasMore: boolean }
}) {
  payment = payment !== 'all' ? payment : (lightning && lightning !== 'all' ? lightning : 'all')
  const { t, locale } = useI18n()
  const ssr = !!(shopId && ssrMeta && seed)
  const firstRun = useRef(true)
  const [products, setProducts] = useState<PublicProduct[]>(ssr ? (seed as PublicProduct[]) : withSoldOutLast(seed || []))
  const [shops, setShops] = useState<ShopMatch[]>([])
  const [meta, setMeta] = useState({ total: ssr ? ssrMeta!.total : seed?.length || 0, page: 1, hasMore: ssr ? ssrMeta!.hasMore : false })
  const [loading, setLoading] = useState(ssr ? false : (!seed || !!shopId))
  const [loadingMore, setLoadingMore] = useState(false)
  const [quick, setQuick] = useState<PublicProduct | null>(null)
  const reqId = useRef(0)
  const moreRef = useRef<HTMLDivElement>(null)

  const load = async (page: number) => {
    if (!q && !shopId) return
    const id = ++reqId.current
    page === 1 ? setLoading(true) : setLoadingMore(true)
    try {
      const params = new URLSearchParams({ mode: 'products', q, country, payment, category, page: String(page), limit: '40' })
      if (shopId) params.set('shop', shopId)
      if (q && locale) params.set('hl', locale)
      const r = await fetch(`/api/search?${params}`)
      const d = await r.json()
      if (id !== reqId.current) return
      const items = (d.products || []).map(toPublic)
      setProducts(prev => page === 1 ? items : [...prev, ...items])
      if (page === 1) setShops(d.shops || [])
      setMeta({ total: d.total || 0, page: d.page || page, hasMore: !!d.hasMore })
      if (page === 1 && q) trackSearch(q, d.total || 0)
    } finally {
      if (id === reqId.current) { setLoading(false); setLoadingMore(false) }
    }
  }

  useEffect(() => {
    if (firstRun.current) {
      firstRun.current = false
      if (ssr) return
    }
    if (!q && !shopId) {
      setProducts(withSoldOutLast(seed || []))
      setMeta({ total: seed?.length || 0, page: 1, hasMore: false })
      setLoading(false)
      return
    }
    setProducts([]); setShops([]); load(1)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, country, payment, category, shopId])

  useEffect(() => {
    if (!meta.hasMore || loading || loadingMore) return
    const el = moreRef.current
    if (!el) return
    const io = new IntersectionObserver(entries => {
      if (entries.some(e => e.isIntersecting)) load(meta.page + 1)
    }, { rootMargin: '600px' })
    io.observe(el)
    return () => io.disconnect()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [meta.hasMore, meta.page, loading, loadingMore, q, shopId])

  const relatedFor = (p: PublicProduct) => {
    const sameShop = products.filter(x => x.shop.id === p.shop.id && x.url !== p.url)
    const rest = products.filter(x => x.shop.id !== p.shop.id && x.url !== p.url)
    return [...sameShop, ...rest].slice(0, 3)
  }

  if (loading) {
    return (
      <div className="flex justify-center py-20" role="status" aria-live="polite">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
        <span className="sr-only">{t('loading')}</span>
      </div>
    )
  }

  return (
    <div>
      {q && (
        <p className="text-sm text-muted-foreground mb-4">
          {meta.total
            ? t('productsFor', { n: meta.total.toLocaleString(locale === 'pcm' ? 'en' : locale), q })
            : <>{t('noProducts', { q })}{shops.length ? ' ' + t('shopsStillMatch') : ''}</>}
        </p>
      )}

      {products.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">
          {products.map((p, i) => (
            <ProductCard key={(p.url || p.title) + i} p={p} onQuickView={setQuick} />
          ))}
        </div>
      )}

      {meta.hasMore && (
        <div ref={moreRef} className="flex justify-center py-8">
          {loadingMore && <Loader2 className="h-6 w-6 animate-spin text-primary" />}
        </div>
      )}

      {shops.length > 0 && products.length === 0 && (
        <ul className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-2">
          {shops.map(s => (
            <li key={s.id}>
              <a href={shopPath(s.id)} className="block rounded-2xl border border-border bg-card px-4 py-3 hover:border-primary/40">
                <span className="font-medium">{s.name}</span>
                {s.sells && <span className="block text-sm text-muted-foreground line-clamp-1">{s.sells}</span>}
              </a>
            </li>
          ))}
        </ul>
      )}

      {quick && (
        <ProductQuickView
          product={quick}
          related={relatedFor(quick)}
          onClose={() => setQuick(null)}
          onQuickView={setQuick}
        />
      )}
    </div>
  )
}
