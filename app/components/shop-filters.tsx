'use client'

import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { Loader2 } from 'lucide-react'
import type { PublicProduct } from '@/lib/products'
import { ProductCard } from '@/components/product-card'
import { SearchFacetPanel, type SearchFacetView, type SearchFacetActive } from '@/components/search-facets'
import { useI18n } from '@/components/i18n-provider'
import { EmptyResults } from '@/components/empty-results'
import { BrowseShipFilter } from '@/components/browse-ship-filter'

const PAGE = 40
const FILTER_KEYS = ['sort', 'min', 'max', 'oos', 'ships']

function toPublic(p: any): PublicProduct {
  return {
    title: p.title, url: p.url, path: p.path || '', img: p.img, imgFallback: p.imgFallback || '',
    price: p.price || '', currency: p.currency || '', stock: p.stock || '', priceCheckedAt: p.priceCheckedAt || '',
    catalogSrc: p.catalogSrc || '',
    shop: { id: p.shop.id, name: p.shop.name, fav: p.shop.fav, vetStatus: p.shop.vetStatus || null, country: p.shop.country || null,
      category: p.shop.category, shipsTo: p.shop.shipsTo, createdAt: p.shop.createdAt },
  }
}

const CUR_SYMBOL: Record<string, string> = { USD: '$', EUR: '€', GBP: '£', AUD: 'A$', CAD: 'C$', NZD: 'NZ$', CHF: 'CHF ' }

/** Shop products with filters (category + shop-specific facets, price, sort, include out of stock).
 *  State lives in the URL. The server-rendered default grid is shown until the filter data is loaded. */
/** Placeholder grid shown until the visitor's ships-to default has been applied (avoids a flash of products that vanish). */
function ShopGridSkeleton() {
  return (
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
  )
}

export function ShopProducts({ shopId, fallback, unavailableFallback, defaultShips = '' }: { shopId: string; fallback: ReactNode; unavailableFallback?: ReactNode; defaultShips?: string }) {
  const { t } = useI18n()
  const sp = useSearchParams()
  const router = useRouter()
  const pathname = usePathname()
  const qs = [...sp.entries()].filter(([k, v]) => (/^f_[a-z_]+$/.test(k) || FILTER_KEYS.includes(k)) && v)
    .sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join('&')
  const [available, setAvailable] = useState<boolean | null>(null)
  const [products, setProducts] = useState<PublicProduct[]>([])
  const [meta, setMeta] = useState({ total: 0, page: 1, hasMore: false })
  const [facets, setFacets] = useState<SearchFacetView[]>([])
  const [active, setActive] = useState<SearchFacetActive[]>([])
  const [units, setUnits] = useState<'metric' | 'imperial'>('metric')
  const [currency, setCurrency] = useState('')
  const [loading, setLoading] = useState(true)
  const [loadingMore, setLoadingMore] = useState(false)
  const [nonce, setNonce] = useState(0)
  const reqId = useRef(0)
  const moreRef = useRef<HTMLDivElement>(null)
  const [apiShips, setApiShips] = useState('')
  const [apiBlocked, setApiBlocked] = useState(false)

  const load = useCallback(async (page: number) => {
    const id = ++reqId.current
    page === 1 ? setLoading(true) : setLoadingMore(true)
    try {
      const params = new URLSearchParams(qs)
      params.set('shop', shopId)
      if (!params.has('ships') && defaultShips) params.set('ships', defaultShips)
      params.set('page', String(page))
      params.set('limit', String(PAGE))
      const r = await fetch(`/api/shop-filters?${params}`)
      const d = await r.json()
      if (id !== reqId.current) return
      if (!d.available) { setAvailable(false); return }
      if (typeof d.ships === 'string') setApiShips(d.ships)
      setApiBlocked(!!d.shipBlocked)
      if (!d.available) { setAvailable(false); return }
      setAvailable(true)
      const items = (d.products || []).map(toPublic)
      setProducts(prev => (page === 1 ? items : [...prev, ...items]))
      setMeta({ total: d.total || 0, page: d.page || page, hasMore: !!d.hasMore })
      if (page === 1) {
        setFacets(Array.isArray(d.facets) ? d.facets : [])
        setActive(Array.isArray(d.facetActive) ? d.facetActive : [])
        if (d.units === 'imperial' || d.units === 'metric') setUnits(d.units)
        setCurrency(d.currency || '')
      }
    } catch {
      if (id === reqId.current && page === 1) setAvailable(false)
    } finally {
      if (id === reqId.current) { setLoading(false); setLoadingMore(false) }
    }
  }, [qs, shopId, defaultShips])

  useEffect(() => { setProducts([]); load(1) }, [load, nonce])

  useEffect(() => {
    if (!meta.hasMore || loading || loadingMore) return
    const el = moreRef.current
    if (!el) return
    const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) load(meta.page + 1) }, { rootMargin: '600px' })
    io.observe(el)
    return () => io.disconnect()
  }, [meta.hasMore, meta.page, loading, loadingMore, load])

  const update = (mut: (p: URLSearchParams) => void) => {
    const next = new URLSearchParams(sp.toString())
    mut(next)
    next.delete('page')
    const s = next.toString()
    router.replace(pathname + (s ? '?' + s : ''), { scroll: false })
  }
  const toggleFacet = (k: string, slug: string, on: boolean) => update(p => {
    const key = 'f_' + k
    const cur = new Set((p.get(key) || '').split(',').filter(Boolean))
    if (on) cur.delete(slug); else cur.add(slug)
    if (cur.size) p.set(key, [...cur].join(',')); else p.delete(key)
  })
  const clearFacets = () => update(p => { for (const k of [...p.keys()]) if (/^f_[a-z_]+$/.test(k)) p.delete(k) })

  if (available === false) {
    // Shop without precomputed facets: the server grid, unless the shop is known not to ship to the visitor country.
    if (apiBlocked) return null
    return <>{unavailableFallback ?? fallback}</>
  }
  if (available === null) return (
    <>
      <noscript>{fallback}</noscript>
      <ShopGridSkeleton />
    </>
  )

  const sort = sp.get('sort') || ''
  const oos = sp.get('oos') === '1'
  const sym = CUR_SYMBOL[currency] || (currency ? currency + ' ' : '')
  const ctl = 'h-9 rounded-md border bg-background px-2 text-sm text-foreground'
  const bar = (
    <div className="mb-4 flex flex-wrap items-center gap-2" data-shop-filter-bar>
      <select value={sort} onChange={e => update(p => { if (e.target.value) p.set('sort', e.target.value); else p.delete('sort') })}
        className={ctl} aria-label={t('sort')}>
        <option value="">{t('uiFeatured')}</option>
        <option value="price-asc">{t('sortPriceAsc')}</option>
        <option value="price-desc">{t('sortPriceDesc')}</option>
      </select>
      <form className="flex items-center gap-1" onSubmit={e => {
        e.preventDefault()
        const fd = new FormData(e.currentTarget)
        const mn = String(fd.get('min') || '').trim(), mx = String(fd.get('max') || '').trim()
        update(p => { if (mn) p.set('min', mn); else p.delete('min'); if (mx) p.set('max', mx); else p.delete('max') })
      }}>
        <input name="min" type="number" min="0" inputMode="decimal" defaultValue={sp.get('min') || ''} placeholder={`${t('uiMin')} ${sym}`.trim()}
          className={`${ctl} w-24`} aria-label={`${t('uiMin')} ${currency}`.trim()} key={'min' + (sp.get('min') || '')} />
        <span className="text-muted-foreground">–</span>
        <input name="max" type="number" min="0" inputMode="decimal" defaultValue={sp.get('max') || ''} placeholder={`${t('uiMax')} ${sym}`.trim()}
          className={`${ctl} w-24`} aria-label={`${t('uiMax')} ${currency}`.trim()} key={'max' + (sp.get('max') || '')} />
        <button type="submit" className="h-9 rounded-md border px-3 text-sm text-muted-foreground hover:text-foreground">{t('uiApply')}</button>
      </form>
      <BrowseShipFilter value={sp.has('ships') ? (sp.get('ships') || 'all') : (defaultShips || (apiShips && apiShips !== 'all' ? apiShips : '') || 'all')} className={`${ctl} max-w-[14rem]`} onPick={v => update(p => p.set('ships', v || 'all'))} />
      <label className="inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
        <input type="checkbox" checked={oos} className="h-3.5 w-3.5 accent-foreground"
          onChange={e => { const v = e.target.checked; update(p => { if (v) p.set('oos', '1'); else p.delete('oos') }) }} />
        <span>{t('uiIncludeOos')}</span>
      </label>
      <span className="ml-auto shrink-0 text-sm text-muted-foreground tabular-nums" data-shop-total>{loading && !products.length ? '' : meta.total.toLocaleString('en-US')}</span>
    </div>
  )
  const hasUnitFacet = facets.some(f => !!f.unit)
  const panel = facets.length > 0 || active.length > 0 ? (
    <SearchFacetPanel facets={facets} active={active} units={units} hasUnitFacet={hasUnitFacet}
      onToggle={toggleFacet} onClear={clearFacets} onUnits={() => setNonce(n => n + 1)} />
  ) : null

  if (available === null) return <>{fallback}</>

  return (
    <div className="min-w-0" data-shop-filters>
      {panel && <div className="mb-3 lg:hidden">{panel}</div>}
      <div className={panel ? 'lg:flex lg:items-start lg:gap-6' : ''}>
        {panel && <aside className="hidden lg:block lg:w-60 shrink-0">{panel}</aside>}
        <div className="min-w-0 flex-1">
          {bar}
          {loading && !products.length ? (
            <div className="flex justify-center py-16"><Loader2 className="h-6 w-6 animate-spin text-primary" /></div>
          ) : products.length > 0 ? (
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">
              {products.map((p, i) => <ProductCard key={(p.url || p.title) + i} p={p} />)}
            </div>
          ) : (
            <EmptyResults onClear={() => update(p => {
              for (const k of [...p.keys()]) if (/^f_[a-z_]+$/.test(k) || ['min', 'max', 'sort', 'oos', 'shipu'].includes(k)) p.delete(k)
              p.set('ships', 'all')
            })} />
          )}
          {(meta.hasMore || loadingMore) && (
            <div ref={moreRef} className="flex justify-center py-8">
              {loadingMore && <Loader2 className="h-6 w-6 animate-spin text-primary" />}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
