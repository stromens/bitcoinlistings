'use client'

import { useEffect, useRef, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { Loader2 } from 'lucide-react'
import { SearchSuggest } from '@/components/search-suggest'
import { ProductCard } from '@/components/product-card'
import { ProductQuickView } from '@/components/product-quick-view'
import { useI18n } from '@/components/i18n-provider'
import { SHIP_REGIONS } from '@/lib/ships'
import { ShipCountryPicker } from '@/components/ship-country-picker'
import type { PublicProduct, CatalogPage } from '@/lib/products'
import { trackSearch } from '@/lib/track-client'
import { saveShipChoice } from '@/lib/visitor-ship-client'
import { SearchFacetPanel, type SearchFacetView, type SearchFacetActive } from '@/components/search-facets'
import { EmptyResults } from '@/components/empty-results'

type Country = { id: string; name: string; code: string; flagUrl: string }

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
    shop: {
      id: p.shop.id,
      name: p.shop.name,
      fav: p.shop.fav,
      vetStatus: p.shop.vetStatus || null,
      country: p.shop.country || null,
      category: p.shop.category,
      shipsTo: p.shop.shipsTo,
      createdAt: p.shop.createdAt,
      ...(p.shop.shipMatch ? { shipMatch: p.shop.shipMatch } : {}),
    },
  }
}

const REGION_KEYS: Record<string, 'shipsEuCh' | 'shipsUs' | 'shipsUkIe' | 'shipsCa' | 'shipsAuNz' | 'shipsWorldwide'> = {
  'eu-ch': 'shipsEuCh',
  us: 'shipsUs',
  'uk-ie': 'shipsUkIe',
  ca: 'shipsCa',
  'au-nz': 'shipsAuNz',
  worldwide: 'shipsWorldwide',
}

export function SearchExplorer({
  countries,
  categories,
  initial,
  store = 'products',
  heading,
  answer,
  defaultShips = '',
}: {
  countries: Country[]
  categories: { value: string; label: string }[]
  initial?: CatalogPage
  store?: 'products' | 'esim'
  /** SEO overrides (English only): H1 text and the one-line data answer when no query is set. */
  heading?: string
  answer?: string
  /** Visitor default ships-to country (cookie > IP), '' = any country. Used when the URL has no ships param. */
  defaultShips?: string
}) {
  const { t, locale } = useI18n()
  const isEsim = store === 'esim'
  const router = useRouter()
  const sp = useSearchParams()
  const q = (sp.get('q') || '').trim()
  const payment = sp.get('payment') || 'all'
  const country = sp.get('country') || 'all'
  const category = sp.get('category') || 'all'
  const ships = sp.has('ships') ? (sp.get('ships') || 'all') : (defaultShips || 'all')
  const shipu = sp.get('shipu') === '0' ? '0' : ''
  const sort = sp.get('sort') || 'relevance'
  const inStockOnly = sp.get('stock') !== 'all'
  const [min, setMin] = useState(sp.get('min') || '')
  const [max, setMax] = useState(sp.get('max') || '')
  const [query, setQuery] = useState(q)

  useEffect(() => { setQuery(q) }, [q])

  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(sp.toString())
    for (const [k, v] of Object.entries(patch)) {
      // ships=all stays in the URL: it is the visitor's explicit "any country" (overrides the IP default)
      if (k === 'ships' && v === 'all') next.set(k, 'all')
      else if (!v || v === 'all') next.delete(k)
      else next.set(k, v)
    }
    const qs = next.toString()
    router.replace((isEsim ? '/esims' : '/search') + (qs ? '?' + qs : ''), { scroll: false })
  }

  const selectClass = 'h-9 w-full min-w-0 max-w-full rounded-full border border-border bg-card px-3 text-sm'

  return (
    <div className="mx-auto w-full min-w-0 max-w-6xl overflow-x-hidden px-4 py-8 sm:py-10">
      <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">
        {!q && heading ? heading : isEsim ? (q ? t('esims') : t('browseEsims')) : (q ? t('resultsTitle') : t('browseTitle'))}
      </h1>
      <p className="mt-2 text-muted-foreground max-w-2xl">
        {!q && answer ? answer : isEsim ? t('esimsIntro') : t('productsIntro')}
      </p>
      <div className="mt-6 max-w-3xl min-w-0">
        <SearchSuggest
          value={query}
          onChange={setQuery}
          onSubmit={v => {
            const term = (typeof v === 'string' ? v : query).trim()
            set({ q: term })
          }}
          filters={{ country, category, payment }}
          size="hero"
          {...(isEsim ? { noSuggest: true, placeholder: t('searchEsims') } : {})}
        />
      </div>

      <div className="mt-5 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          {(['all', 'lightning', 'onchain'] as const).map(v => (
            <button
              key={v}
              type="button"
              onClick={() => set({ payment: v })}
              className={`rounded-full px-3 py-1.5 text-sm border ${payment === v ? 'bg-primary text-primary-foreground border-primary' : 'border-border bg-card hover:border-primary/40'}`}
            >
              {v === 'all' ? t('allPayments') : v === 'lightning' ? t('lightning') : t('onchain')}
            </button>
          ))}
          <button
            type="button"
            onClick={() => set({ stock: inStockOnly ? 'all' : 'in' })}
            className={`rounded-full px-3 py-1.5 text-sm border ${inStockOnly ? 'bg-primary text-primary-foreground border-primary' : 'border-border bg-card hover:border-primary/40'}`}
            aria-pressed={inStockOnly}
          >
            {t('inStockOnly')}
          </button>
        </div>
        <div className="grid grid-cols-1 min-[360px]:grid-cols-2 gap-2 w-full min-w-0 max-w-full sm:contents">
          <label className="text-sm text-muted-foreground min-w-0">
            <span className="sr-only">{t('countries')}</span>
            <select value={country} onChange={e => set({ country: e.target.value })} className={selectClass}>
              <option value="all">{t('allCountries')}</option>
              <option value="none">{t('noCountry')}</option>
              {countries.map(c => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
          </label>
          {!isEsim && <label className="text-sm text-muted-foreground min-w-0">
            <span className="sr-only">{t('allCategories')}</span>
            <select value={category} onChange={e => set({ category: e.target.value })} className={selectClass}>
              <option value="all">{t('allCategories')}</option>
              {categories.map(c => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
          </label>}
          {!isEsim && <ShipCountryPicker
            value={ships}
            onChange={v => { saveShipChoice(v); set({ ships: v || 'all' }) }}
            locale={locale}
            groups={SHIP_REGIONS.filter(r => r.id !== 'us' && r.id !== 'ca').map(r => ({ id: r.id, label: t(REGION_KEYS[r.id]) }))}
          />}
          {!isEsim && ships !== 'all' && (
            <label className="inline-flex h-9 cursor-pointer items-center gap-1.5 text-xs text-muted-foreground min-w-0">
              <input type="checkbox" checked={shipu !== '0'} onChange={e => set({ shipu: e.target.checked ? '' : '0' })} className="h-3.5 w-3.5" />
              <span>{t('uiIncludeUnknownLong')}</span>
            </label>
          )}
          <label className="text-sm text-muted-foreground inline-flex items-center gap-1 min-w-0 max-w-full min-[360px]:col-span-2">
            <span>{t('price')}</span>
            <input inputMode="decimal" placeholder={t('min')} value={min} onChange={e => setMin(e.target.value)} onBlur={() => set({ min, max })} className="h-9 w-16 min-w-0 rounded-full border border-border bg-card px-2 text-sm tabular-nums" aria-label={t('min')} />
            <span>–</span>
            <input inputMode="decimal" placeholder={t('max')} value={max} onChange={e => setMax(e.target.value)} onBlur={() => set({ min, max })} className="h-9 w-16 min-w-0 rounded-full border border-border bg-card px-2 text-sm tabular-nums" aria-label={t('max')} />
            <span className="text-xs">USD</span>
          </label>
          <label className="text-sm text-muted-foreground min-w-0 min-[360px]:col-span-2 sm:col-auto sm:ml-auto">
            <span className="sr-only">{t('sortRelevance')}</span>
            <select value={sort} onChange={e => set({ sort: e.target.value })} className={selectClass}>
              <option value="relevance">{t('sortRelevance')}</option>
              <option value="new">{t('sortNew')}</option>
              <option value="price-asc">{t('sortPriceAsc')}</option>
              <option value="price-desc">{t('sortPriceDesc')}</option>
              <option value="name">{t('sortName')}</option>
            </select>
          </label>
        </div>
      </div>
      <p className="mt-2 text-xs text-muted-foreground">{t('priceFilterNote')}</p>

      <div className="mt-6 min-w-0">
        <ProductResults
          inStockOnly={inStockOnly}
          q={q}
          country={country}
          payment={payment}
          category={category}
          ships={ships}
          shipu={shipu}
          defaultShips={defaultShips}
          sort={sort}
          min={sp.get('min') || ''}
          max={sp.get('max') || ''}
          initial={initial}
          store={store}
        />
      </div>
    </div>
  )
}

// eSIM data plans live in their own section (/esims); point eSIM searches on /search there.
const ESIM_Q = /\b(e-?sims?|e sims?|data ?plans?|travel ?sim|roaming)\b/i
export function EsimHint({ q }: { q: string }) {
  const { t } = useI18n()
  if (!q || !ESIM_Q.test(q)) return null
  return (
    <p className="mb-4 rounded-xl border border-primary/30 bg-primary/5 px-4 py-3 text-sm">
      <a href={`/esims?q=${encodeURIComponent(q.replace(/\b(e-?sims?|e sims?)\b/ig, '').trim())}`} className="font-medium text-primary hover:underline">
        {t('esimsHint')}
      </a>
    </p>
  )
}

function ProductResults({ q, country, payment, category, ships, shipu = '', sort, min, max, inStockOnly, initial, store = 'products', defaultShips = '' }: {
  q: string; country: string; payment: string; category: string; ships: string; shipu?: string; defaultShips?: string; sort: string; min: string; max: string; inStockOnly?: boolean; initial?: CatalogPage; store?: 'products' | 'esim'
}) {
  const isEsim = store === 'esim'
  const { t, locale } = useI18n()
  const spAll = useSearchParams()
  const facetQS = [...spAll.entries()].filter(([k]) => /^f_[a-z_]+$/.test(k) && spAll.get(k)).sort(([a], [b]) => a.localeCompare(b)).map(([k, v]) => `${k}=${v}`).join('&')
  const [facets, setFacets] = useState<SearchFacetView[]>([])
  const [facetActive, setFacetActive] = useState<SearchFacetActive[]>([])
  const [units, setUnits] = useState<'metric' | 'imperial'>('metric')
  const [unitsNonce, setUnitsNonce] = useState(0)
  const router2 = useRouter()
  const useInitial = !!(initial && !q && country === 'all' && payment === 'all' && category === 'all' && ships === (defaultShips || 'all') && shipu !== '0' && sort === 'relevance' && !min && !max && !inStockOnly && !facetQS)
  const [products, setProducts] = useState<PublicProduct[]>(useInitial ? initial!.products : [])
  const [meta, setMeta] = useState({ total: useInitial ? initial!.total : 0, page: useInitial ? initial!.page : 1, hasMore: useInitial ? initial!.hasMore : false })
  const [loading, setLoading] = useState(!useInitial)
  const [loadingMore, setLoadingMore] = useState(false)
  const [quick, setQuick] = useState<PublicProduct | null>(null)
  const reqId = useRef(0)
  const moreRef = useRef<HTMLDivElement>(null)
  const seedRef = useRef<number | undefined>(useInitial ? initial!.seed : undefined)

  const load = async (page: number) => {
    const id = ++reqId.current
    page === 1 ? setLoading(true) : setLoadingMore(true)
    try {
      const params = new URLSearchParams({ mode: 'products', q, country, payment, category, ships, ...(shipu === '0' ? { shipu } : {}), sort, min, max, page: String(page), limit: '40' })
      if (inStockOnly) params.set('stock', 'in')
      if (isEsim) params.set('store', 'esim')
      if (q && locale) params.set('hl', locale)
      if (!isEsim) {
        params.set('facets', '1')
        for (const kv of facetQS.split('&').filter(Boolean)) { const [k, v] = kv.split('='); params.set(k, decodeURIComponent(v)) }
      }
      if (!q && sort === 'relevance' && seedRef.current != null) params.set('seed', String(seedRef.current))
      const r = await fetch(`/api/search?${params}`)
      const d = await r.json()
      if (id !== reqId.current) return
      if (typeof d.seed === 'number' && Number.isFinite(d.seed)) seedRef.current = d.seed
      const items = (d.products || []).map(toPublic)
      setProducts(prev => {
        if (page === 1) return items
        const seen = new Set(prev.map((x: PublicProduct) => x.url || x.title))
        return [...prev, ...items.filter((x: PublicProduct) => !seen.has(x.url || x.title))]
      })
      setMeta({ total: d.total || 0, page: d.page || page, hasMore: !!d.hasMore })
      if (page === 1 && !isEsim) {
        setFacets(Array.isArray(d.facets) ? d.facets : [])
        setFacetActive(Array.isArray(d.facetActive) ? d.facetActive : [])
        if (d.units === 'imperial' || d.units === 'metric') setUnits(d.units)
      }
      if (page === 1 && q) trackSearch(q, d.total || 0)
    } finally {
      if (id === reqId.current) { setLoading(false); setLoadingMore(false) }
    }
  }

  useEffect(() => {
    if (useInitial) {
      seedRef.current = initial!.seed
      setProducts(initial!.products)
      setMeta({ total: initial!.total, page: initial!.page, hasMore: initial!.hasMore })
      setLoading(false)
      return
    }
    seedRef.current = undefined
    setProducts([]); load(1)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, country, payment, category, ships, shipu, sort, min, max, inStockOnly, facetQS, unitsNonce])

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
  }, [meta.hasMore, meta.page, loading, loadingMore, q, country, payment, category, ships, sort, min, max, inStockOnly])

  const toggleFacet = (k: string, slug: string, on: boolean) => {
    const next = new URLSearchParams(spAll.toString())
    const key = 'f_' + k
    const cur = new Set((next.get(key) || '').split(',').filter(Boolean))
    if (on) cur.delete(slug); else cur.add(slug)
    if (cur.size) next.set(key, [...cur].join(',')); else next.delete(key)
    next.delete('page')
    const qs = next.toString()
    router2.replace((isEsim ? '/esims' : '/search') + (qs ? '?' + qs : ''), { scroll: false })
  }
  const clearFacets = () => {
    const next = new URLSearchParams(spAll.toString())
    for (const k of [...next.keys()]) if (/^f_[a-z_]+$/.test(k)) next.delete(k)
    const qs = next.toString()
    router2.replace((isEsim ? '/esims' : '/search') + (qs ? '?' + qs : ''), { scroll: false })
  }
  const hasUnitFacet = facets.some(f => !!f.unit)
  const facetPanel = !isEsim && (facets.length > 0 || facetActive.length > 0) ? (
    <SearchFacetPanel facets={facets} active={facetActive} units={units} hasUnitFacet={hasUnitFacet}
      onToggle={toggleFacet} onClear={clearFacets} onUnits={() => setUnitsNonce(n => n + 1)} />
  ) : null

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

  const countLabel = isEsim
    ? (q
      ? (meta.total ? t('esimsFor', { n: meta.total.toLocaleString(), q }) : t('noEsims', { q }))
      : t('esimsToBrowse', { n: meta.total.toLocaleString() }))
    : q
      ? (meta.total
        ? t('productsFor', { n: meta.total.toLocaleString(), q })
        : t('noProducts', { q }))
      : t('productsToBrowse', { n: meta.total.toLocaleString() })

  return (
    <div className="min-w-0">
      {!isEsim && <EsimHint q={q} />}
      {facetPanel && <div className="mb-3 lg:hidden">{facetPanel}</div>}
      <div className={facetPanel ? 'lg:flex lg:items-start lg:gap-6' : ''}>
      {facetPanel && <aside className="hidden lg:block lg:w-60 shrink-0">{facetPanel}</aside>}
      <div className="min-w-0 flex-1">
      <p className="text-sm text-muted-foreground mb-4">{countLabel}</p>
      {products.length === 0 && !loading && (
        <EmptyResults onClear={() => {
          const next = new URLSearchParams()
          if (q) next.set('q', q)
          next.set('ships', 'all')
          router2.replace((isEsim ? '/esims' : '/search') + '?' + next.toString(), { scroll: false })
        }} />
      )}
      {products.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2 min-[390px]:gap-3 sm:gap-4">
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
      {quick && (
        <ProductQuickView product={quick} related={relatedFor(quick)} onClose={() => setQuick(null)} onQuickView={setQuick} />
      )}
      </div>
      </div>
    </div>
  )
}
