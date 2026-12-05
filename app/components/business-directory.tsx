'use client'

import { useState, useEffect, useCallback, useRef } from 'react'
import { usePathname, useRouter, useSearchParams } from 'next/navigation'
import { BusinessCard, type DirectoryBusiness } from '@/components/business-card'
import { BusinessFilters, type Filters } from '@/components/business-filters'
import { SearchSuggest } from '@/components/search-suggest'
import { ProductGrid } from '@/components/product-grid'
import { Loader2, Store, Zap } from 'lucide-react'
import { useIntersectionObserver } from '@/hooks/use-intersection-observer'
import { useI18n } from '@/components/i18n-provider'

interface Country {
  id: string
  name: string
  code: string
  flagUrl: string
}

interface PaginationInfo {
  page: number
  limit: number
  totalCount: number
  totalPages: number
  hasMore: boolean
}

export interface DirectoryStats {
  total: number
  lightning: number
  onchain: number
  unverified: number
}

const DEFAULT_FILTERS: Filters = {
  country: 'all',
  payment: 'all',
  category: 'all',
  search: '',
  sort: 'name',
}

function filtersFromParams(sp: URLSearchParams): Filters {
  const search = sp.get('q') || sp.get('search') || ''
  const payment = sp.get('payment') || 'all'
  const sortParam = sp.get('sort') || ''
  const sort = sortParam || (search.trim() ? 'relevance' : 'name')
  return {
    country: sp.get('country') || 'all',
    payment: ['all', 'lightning', 'onchain'].includes(payment) ? payment : 'all',
    category: sp.get('category') || 'all',
    search,
    sort,
  }
}

function paramsFromFilters(f: Filters): string {
  const p = new URLSearchParams()
  if (f.search.trim()) p.set('q', f.search.trim())
  if (f.category !== 'all') p.set('category', f.category)
  if (f.country !== 'all') p.set('country', f.country)
  if (f.payment !== 'all') p.set('payment', f.payment)
  if (f.sort && f.sort !== (f.search.trim() ? 'relevance' : 'name')) p.set('sort', f.sort)
  const s = p.toString()
  return s ? `?${s}` : ''
}

export function BusinessDirectory({
  stats,
  categories,
  countries,
  initialBusinesses,
  initialTotal,
  showHero = false,
  showSearch = true,
  categoryLabels = {},
  heading,
  answer,
}: {
  stats: DirectoryStats
  categories: { name: string; count: number; label?: string }[]
  countries: Country[]
  initialBusinesses: DirectoryBusiness[]
  initialTotal: number
  showHero?: boolean
  showSearch?: boolean
  categoryLabels?: Record<string, string>
  /** SEO overrides (English only): H1 text and the one-line data answer under it. */
  heading?: string
  answer?: string
}) {
  const { t, locale } = useI18n()
  const router = useRouter()
  const pathname = usePathname()
  const searchParams = useSearchParams()
  const [filters, setFilters] = useState<Filters>(() => filtersFromParams(searchParams))
  const [debouncedFilters, setDebouncedFilters] = useState<Filters>(() => filtersFromParams(searchParams))
  const urlIsDefault = !searchParams.toString()
  const [businesses, setBusinesses] = useState<DirectoryBusiness[]>(urlIsDefault ? initialBusinesses : [])
  const [loading, setLoading] = useState(!urlIsDefault)
  const [loadingMore, setLoadingMore] = useState(false)
  const isLoadingRef = useRef(false)
  const [pagination, setPagination] = useState<PaginationInfo>({
    page: 1,
    limit: 50,
    totalCount: urlIsDefault ? initialTotal : 0,
    totalPages: urlIsDefault ? Math.ceil(initialTotal / 50) : 0,
    hasMore: urlIsDefault ? initialBusinesses.length < initialTotal : true,
  })

  const loadMoreRef = useRef<HTMLDivElement>(null)
  const isLoadMoreVisible = useIntersectionObserver(loadMoreRef, { threshold: 0, rootMargin: '200px' })
  const resultsRef = useRef<HTMLDivElement>(null)

  // Debounce search; apply other filters immediately
  useEffect(() => {
    const t = setTimeout(() => {
      setDebouncedFilters(prev => {
        let next = filters
        if (next.search.trim() && next.sort === 'name') next = { ...next, sort: 'relevance' }
        if (!next.search.trim() && next.sort === 'relevance') next = { ...next, sort: 'name' }
        return next
      })
    }, 250)
    return () => clearTimeout(t)
  }, [filters])

  const handleSearchSubmit = useCallback((v?: string) => {
    let next = typeof v === 'string' ? { ...filters, search: v } : { ...filters }
    if (next.search.trim() && next.sort === 'name') next = { ...next, sort: 'relevance' }
    if (!next.search.trim() && next.sort === 'relevance') next = { ...next, sort: 'name' }
    setFilters(next)
    setDebouncedFilters(next)
  }, [filters])

  const handleClearFilters = useCallback(() => {
    setFilters(DEFAULT_FILTERS)
    setDebouncedFilters(DEFAULT_FILTERS)
  }, [])

  const applyCategory = (name: string) => {
    const next = { ...filters, category: filters.category === name ? 'all' : name }
    setFilters(next)
    setDebouncedFilters(next)
    resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  // Keep the URL in sync so filters are shareable
  useEffect(() => {
    const next = paramsFromFilters(debouncedFilters)
    const current = searchParams.toString() ? `?${searchParams.toString()}` : ''
    if (next !== current) router.replace(`${pathname}${next}`, { scroll: false })
  }, [debouncedFilters])

  const fetchBusinesses = useCallback(async (page: number, reset: boolean = false) => {
    if (isLoadingRef.current) return
    try {
      isLoadingRef.current = true
      if (page === 1 && reset) setLoading(true)
      else setLoadingMore(true)

      const params = new URLSearchParams({
        page: page.toString(),
        limit: '50',
        country: debouncedFilters.country,
        payment: debouncedFilters.payment,
        lightning: 'all',
        category: debouncedFilters.category,
        search: debouncedFilters.search,
        sort: debouncedFilters.sort,
      })
      if (locale !== 'en') params.set('lang', locale)
      const response = await fetch(`/api/businesses?${params.toString()}`)
      if (response.ok) {
        const data = await response.json()
        if (reset || page === 1) setBusinesses(data.businesses || [])
        else setBusinesses(prev => [...prev, ...(data.businesses || [])])
        setPagination(data.pagination || { page: 1, limit: 50, totalCount: 0, totalPages: 0, hasMore: false })
      }
    } catch (error) {
      console.error('Error fetching businesses:', error)
    } finally {
      setLoading(false)
      setLoadingMore(false)
      isLoadingRef.current = false
    }
  }, [debouncedFilters])

  useEffect(() => {
    const isDefault =
      debouncedFilters.country === 'all' &&
      debouncedFilters.payment === 'all' &&
      debouncedFilters.category === 'all' &&
      !debouncedFilters.search.trim() &&
      debouncedFilters.sort === 'name'
    if (isDefault && initialBusinesses.length) {
      setBusinesses(initialBusinesses)
      setPagination({
        page: 1,
        limit: 50,
        totalCount: initialTotal,
        totalPages: Math.ceil(initialTotal / 50),
        hasMore: initialBusinesses.length < initialTotal,
      })
      setLoading(false)
      return
    }
    setBusinesses([])
    setPagination(prev => ({ ...prev, page: 1, hasMore: true }))
    fetchBusinesses(1, true)
  }, [debouncedFilters])

  useEffect(() => {
    if (isLoadMoreVisible && !loadingMore && pagination.hasMore) {
      fetchBusinesses(pagination.page + 1, false)
    }
  }, [isLoadMoreVisible])

  const hasQuery = !!debouncedFilters.search.trim()

  return (
    <div>
{showHero && (
      <section className="hero-glow px-4 pt-10 pb-8 sm:pt-16 sm:pb-12">
        <div className="mx-auto max-w-3xl text-center">
          <p className="mb-3 text-xs font-medium tracking-wide text-primary">
            {t('dirHeroKicker')}
          </p>
          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-balance">
            {t('dirHeroTitle')}
          </h1>
          <p className="mt-4 text-base sm:text-lg text-muted-foreground text-balance">
            {t('dirHeroSub')}
          </p>
          <div className="mt-8 text-left">
            <SearchSuggest
              value={filters.search}
              onChange={(v) => setFilters({ ...filters, search: v })}
              onSubmit={handleSearchSubmit}
              filters={{ country: filters.country, category: filters.category, payment: filters.payment }}
              size="hero"
              autoFocus={false}
            />
          </div>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
            <StatChip icon={<Store className="h-3.5 w-3.5" />} label={t('shopsCount', { n: stats.total })} />
            <StatChip icon={<Zap className="h-3.5 w-3.5 fill-current" />} label={t('nLightning', { n: stats.lightning })} />
            <StatChip icon={<OnchainIcon />} label={t('nOnchain', { n: stats.onchain })} />
          </div>
        </div>
      </section>

)}
      {!showHero && (
        <section className="px-4 pt-8 pb-4">
          <div className="mx-auto max-w-6xl">
            <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{heading || t('allShopsNav')}</h1>
            <p className="mt-2 text-muted-foreground">{answer || t('dirIntro', { n: stats.total })}</p>
          </div>
        </section>
      )}
      <section className="px-4 pb-6">
        <div className="mx-auto max-w-6xl">
          <h2 className="text-sm font-semibold text-muted-foreground mb-3">{t('browseByCategory')}</h2>
          <div className="flex gap-2 overflow-x-auto pb-1 -mx-1 px-1 sm:flex-wrap sm:overflow-visible">
            {categories.map(c => {
              const active = filters.category === c.name
              return (
                <button
                  key={c.name}
                  type="button"
                  onClick={() => applyCategory(c.name)}
                  className={`flex-shrink-0 rounded-full border px-3 py-1.5 text-sm transition ${
                    active
                      ? 'border-primary bg-primary text-primary-foreground'
                      : 'border-border bg-card hover:border-primary/40'
                  }`}
                >
                  {c.label || c.name}
                  <span className={`ml-1.5 text-xs ${active ? 'text-primary-foreground/80' : 'text-muted-foreground'}`}>
                    {c.count}
                  </span>
                </button>
              )
            })}
          </div>
        </div>
      </section>

      <section className="px-4 pb-16" id="directory" ref={resultsRef}>
        <div className="mx-auto max-w-6xl">
          <BusinessFilters
            countries={countries}
            filters={filters}
            onFiltersChange={setFilters}
            onSearchSubmit={handleSearchSubmit}
            onClearFilters={handleClearFilters}
            showSearch={showSearch || !showHero}
            categoryLabels={categoryLabels}
          />

          <div className="mt-5 mb-4 text-sm text-muted-foreground">
            {loading && businesses.length === 0 ? (
              <span>{t('searching')}</span>
            ) : hasQuery ? (
              <>{t(pagination.totalCount === 1 ? 'showingOneShopFor' : 'showingShopsFor', { n: pagination.totalCount, q: debouncedFilters.search.trim() })}</>
            ) : (
              <>{t(pagination.totalCount === 1 ? 'showingOneShop' : 'showingShops', { n: pagination.totalCount })}</>
            )}
          </div>

          {loading && businesses.length === 0 ? (
            <div className="flex justify-center items-center py-20">
              <Loader2 className="h-8 w-8 animate-spin text-primary" />
            </div>
          ) : businesses.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-border bg-card/50 px-6 py-16 text-center">
              <p className="text-lg font-medium">{t('noShopsMatch')}</p>
              <p className="mt-2 text-sm text-muted-foreground max-w-md mx-auto">
                {t('noShopsMatchHint')}
              </p>
              <button
                type="button"
                onClick={handleClearFilters}
                className="mt-5 inline-flex rounded-full bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
              >
                {t('clearFilters')}
              </button>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 sm:gap-5">
                {businesses.map((business) => (
                  <BusinessCard key={business.id} business={business} />
                ))}
              </div>

              {hasQuery && (
                <div className="mt-12">
                  <h3 className="text-lg font-semibold mb-4">{t('matchingProducts')}</h3>
                  <ProductGrid
                    q={debouncedFilters.search.trim()}
                    country={debouncedFilters.country}
                    lightning={debouncedFilters.payment === 'all' ? 'all' : debouncedFilters.payment}
                    category={debouncedFilters.category}
                  />
                </div>
              )}

              {pagination.hasMore && !loadingMore && (
                <div ref={loadMoreRef} className="h-8 w-full" style={{ marginTop: 40 }} />
              )}

              {pagination.hasMore && (
                <div className="flex flex-col items-center py-8 mt-4 gap-3">
                  {loadingMore ? (
                    <div className="flex items-center gap-2 text-muted-foreground">
                      <Loader2 className="h-5 w-5 animate-spin text-primary" />
                      {t('loadingMoreShops')}
                    </div>
                  ) : (
                    <button
                      onClick={() => fetchBusinesses(pagination.page + 1, false)}
                      className="px-5 py-2 rounded-full bg-primary text-primary-foreground text-sm font-medium hover:bg-primary/90"
                    >
                      {t('loadMore')}
                    </button>
                  )}
                </div>
              )}

              {!pagination.hasMore && businesses.length > 0 && (
                <p className="text-center text-sm text-muted-foreground py-8">
                  {t('allMatchingShown', { n: pagination.totalCount })}
                </p>
              )}
            </>
          )}
        </div>
      </section>
    </div>
  )
}

function StatChip({ icon, label }: { icon: React.ReactNode; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card/80 px-3 py-1 text-xs font-medium text-foreground/80">
      {icon}
      {label}
    </span>
  )
}

function OnchainIcon() {
  return (
    <svg viewBox="0 0 24 24" className="h-3.5 w-3.5" aria-hidden="true" fill="currentColor">
      <path d="M17.06 10.37c.74-1.06.5-2.66-.8-3.35.6-1.42.14-2.36-.5-2.86l-.9 2.05c-.22-.08-.46-.16-.72-.22l.88-2.02c-.27-.05-.55-.08-.86-.08h-.02l-1.23 2.83c-.3-.05-.61-.08-.91-.08-.32 0-.64.03-.95.08L10.6 3.8c-.3.02-.59.06-.86.12l.9 2.06c-.3.08-.58.17-.85.28L8 4.2c-.66.55-1.1 1.5-.46 2.9-1.27.73-1.46 2.32-.7 3.37-1.1 1.5-.5 3.04 1.16 3.54l-.92 2.1c.28.08.58.13.88.16l.94-2.16c.3.06.6.1.91.1.3 0 .6-.03.89-.08l-.96 2.2c.3.04.6.06.91.06.24 0 .48-.02.72-.05l.94-2.17c2.18.16 3.86-.66 4.46-2.58.46-1.5-.2-2.4-1.1-2.82zm-2.3-2.4c.42.16 1.3.8.74 2.18-1.18-.28-2.2-.33-3.28-.2l.48-1.1c.66-.18 1.42-.12 2.06.12zM12.1 14.4c-.74.18-1.56.16-2.84-.12.4-1.46 1.36-1.9 2.7-2.22.2-.05 1.4-.3 2.2.16.92.52.3 1.94-2.06 2.18z" />
    </svg>
  )
}
