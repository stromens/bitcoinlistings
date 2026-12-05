'use client'

import { useEffect, useRef, useState } from 'react'
import dynamic from 'next/dynamic'
import { Loader2 } from 'lucide-react'
import type { PublicProduct } from '@/lib/products'
import { useI18n } from '@/components/i18n-provider'

const ProductCard = dynamic(() => import('@/components/product-card').then(m => m.ProductCard), { ssr: false })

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

/** Loads page 2+ of a shop catalog once the static grid is near the viewport. */
export function ProductLoadMore({ shopId, brand, startPage = 2, pageSize = 40 }: { shopId?: string; brand?: string; startPage?: number; pageSize?: number }) {
  const { locale } = useI18n()
  const [items, setItems] = useState<PublicProduct[]>([])
  const [page, setPage] = useState(startPage - 1)
  const [hasMore, setHasMore] = useState(true)
  const [loading, setLoading] = useState(false)
  const moreRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!hasMore || loading || (!shopId && !brand)) return
    const el = moreRef.current
    if (!el) return
    const io = new IntersectionObserver(entries => {
      if (!entries.some(e => e.isIntersecting)) return
      io.disconnect()
      setLoading(true)
      const next = page + 1
      const params = new URLSearchParams({ mode: 'products', q: '', page: String(next), limit: String(pageSize) })
      if (shopId) params.set('shop', shopId)
      if (brand) params.set('brand', brand)
      if (locale) params.set('hl', locale)
      fetch(`/api/search?${params}`)
        .then(r => r.json())
        .then(d => {
          setItems(prev => [...prev, ...(d.products || []).map(toPublic)])
          setPage(d.page || next)
          setHasMore(!!d.hasMore)
        })
        .catch(() => setHasMore(false))
        .finally(() => setLoading(false))
    }, { rootMargin: '800px' })
    io.observe(el)
    return () => io.disconnect()
  }, [hasMore, page, loading, shopId, brand, pageSize, locale])

  return (
    <div>
      {items.length > 0 && (
        <div className="mt-3 sm:mt-4 grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">
          {items.map((p, i) => (
            <ProductCard key={(p.url || p.title) + i} p={p} />
          ))}
        </div>
      )}
      {(hasMore || loading) && (
        <div ref={moreRef} className="flex justify-center py-8">
          {loading && <Loader2 className="h-6 w-6 animate-spin text-primary" />}
        </div>
      )}
    </div>
  )
}
