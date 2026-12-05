'use client'

import { useEffect, useRef, useState } from 'react'
import { useBackToClose } from '@/hooks/use-back-to-close'
import { useRouter, useSearchParams } from 'next/navigation'
import { ExternalLink, Loader2, X } from 'lucide-react'
import { useI18n } from '@/components/i18n-provider'
import { regionName } from '@/lib/i18n/region'
import { CatalogTabs } from '@/components/catalog-tabs'
import { GiftPrice } from '@/components/gift-price'
import { PaymentBadge } from '@/components/payment-badge'
import { formatPrice } from '@/lib/money'
import { CATEGORY_I18N, type GiftBrandDetail, type GiftIndexRow, type GiftMeta, type GiftOffer, type GiftPage } from '@/lib/giftcards-shared'
import { outboundRel } from '@/lib/affiliates'

function catLabel(t: (k: any) => string, cat: string) {
  const key = CATEGORY_I18N[cat]
  return key ? t(key) : cat
}

function paymentStatus(p?: string) {
  if (p === 'lightning') return 'PASS_LN'
  if (p === 'onchain') return 'PASS_ONCHAIN'
  return null
}

export function GiftCardExplorer({
  meta,
  initial,
  detectedCountry,
  heading,
  answer,
}: {
  meta: GiftMeta
  initial: GiftPage
  detectedCountry: string
  /** SEO overrides (English only): H1 text and the one-line data answer when no query is set. */
  heading?: string
  answer?: string
}) {
  const { t, locale } = useI18n()
  const router = useRouter()
  const sp = useSearchParams()
  const q = (sp.get('q') || '').trim()
  const payment = sp.get('payment') || 'all'
  const category = sp.get('category') || 'all'
  const sort = sp.get('sort') || 'popular'
  const inStockOnly = sp.get('stock') === 'in'
  const countryParam = sp.get('country')
  // No param: visitor's country. Explicit country=all: every country.
  const country = countryParam === null
    ? (detectedCountry || 'all')
    : countryParam
  const countryValue = !country || country.toLowerCase() === 'all' ? 'all' : country.toUpperCase()
  const [query, setQuery] = useState(q)

  useEffect(() => { setQuery(q) }, [q])

  const set = (patch: Record<string, string>) => {
    const next = new URLSearchParams(sp.toString())
    for (const [k, v] of Object.entries(patch)) {
      if (!v || (k !== 'country' && v === 'all')) next.delete(k)
      else next.set(k, v)
    }
    const qs = next.toString()
    router.replace('/gift-cards' + (qs ? '?' + qs : ''), { scroll: false })
  }

  const countries = (meta.countries || []).filter(c => c.code)
  const selectClass = 'h-9 w-full min-w-0 max-w-full rounded-full border border-border bg-card px-3 text-sm'

  return (
    <div className="mx-auto w-full min-w-0 max-w-6xl overflow-x-hidden px-4 py-8 sm:py-10">
      <CatalogTabs active="gift-cards" />
      <h1 className="mt-5 text-3xl sm:text-4xl font-bold tracking-tight">
        {!q && heading ? heading : q ? t('giftCards') : t('browseGiftCards')}
      </h1>
      <p className="mt-2 text-muted-foreground max-w-2xl">
        {!q && answer ? answer : t('giftCardsIntro')}
      </p>

      <form
        className="mt-6 max-w-3xl min-w-0"
        onSubmit={e => {
          e.preventDefault()
          set({ q: query.trim() })
        }}
      >
        <label className="block">
          <span className="sr-only">{t('searchGiftCards')}</span>
          <input
            type="search"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder={t('searchGiftCards')}
            className="h-12 w-full rounded-full border border-border bg-card px-5 text-base shadow-sm outline-none focus:border-primary/50 focus:ring-2 focus:ring-primary/20"
          />
        </label>
      </form>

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
            <select value={countryValue} onChange={e => set({ country: e.target.value })} className={selectClass}>
              <option value="all">{t('allCountries')}</option>
              {countries.map(c => (
                <option key={c.code} value={c.code}>{regionName(locale, c.code, c.name, t)}</option>
              ))}
            </select>
          </label>
          <label className="text-sm text-muted-foreground min-w-0">
            <span className="sr-only">{t('allCategories')}</span>
            <select value={category} onChange={e => set({ category: e.target.value })} className={selectClass}>
              <option value="all">{t('allCategories')}</option>
              {(meta.categories || []).map(c => (
                <option key={c} value={c}>{catLabel(t, c)}</option>
              ))}
            </select>
          </label>
          <label className="text-sm text-muted-foreground min-w-0 min-[360px]:col-span-2 sm:col-auto sm:ml-auto">
            <span className="sr-only">{t('sortPopular')}</span>
            <select value={sort} onChange={e => set({ sort: e.target.value })} className={selectClass}>
              <option value="popular">{t('sortPopular')}</option>
              <option value="name">{t('sortName')}</option>
              <option value="price-asc">{t('sortPriceAsc')}</option>
              <option value="price-desc">{t('sortPriceDesc')}</option>
              <option value="new">{t('sortNew')}</option>
            </select>
          </label>
        </div>
      </div>
      {countryValue !== 'all' && (
        <p className="mt-2 text-xs text-muted-foreground">{t('includesWorldwide')}</p>
      )}

      <div className="mt-6 min-w-0">
        <GiftResults
          q={q}
          country={countryValue}
          countryName={(() => { const c = countries.find(c => c.code === countryValue); return c ? regionName(locale, c.code, c.name, t) : countryValue })()}
          payment={payment}
          category={category}
          sort={sort}
          inStockOnly={inStockOnly}
          initial={initial}
          detectedCountry={detectedCountry}
          countryInUrl={!!countryParam}
        />
      </div>
    </div>
  )
}

function GiftResults({
  q, country, countryName, payment, category, sort, inStockOnly, initial, detectedCountry, countryInUrl,
}: {
  q: string; country: string; countryName: string; payment: string; category: string; sort: string
  inStockOnly: boolean
  initial: GiftPage; detectedCountry: string; countryInUrl: boolean
}) {
  const { t, locale } = useI18n()
  const defaultCountry = (detectedCountry || 'all').toUpperCase()
  const useInitial = !!(
    initial && !q && payment === 'all' && category === 'all' && sort === 'popular'
    && !inStockOnly
    && !countryInUrl && (country === defaultCountry || (!detectedCountry && country === 'ALL'))
  )
  const [items, setItems] = useState<GiftIndexRow[]>(useInitial ? initial.items : [])
  const [meta, setMeta] = useState({ total: useInitial ? initial.total : 0, page: useInitial ? initial.page : 1, hasMore: useInitial ? initial.hasMore : false })
  const [loading, setLoading] = useState(!useInitial)
  const [loadingMore, setLoadingMore] = useState(false)
  const [openId, setOpenId] = useState<string | null>(null)
  const reqId = useRef(0)
  const moreRef = useRef<HTMLDivElement>(null)

  const load = async (page: number) => {
    const id = ++reqId.current
    page === 1 ? setLoading(true) : setLoadingMore(true)
    try {
      const params = new URLSearchParams({
        q, country, payment, category, sort,
        page: String(page), limit: '40',
        includeGlobal: country && country !== 'ALL' ? '1' : '0',
      })
      if (inStockOnly) params.set('stock', 'in')
      const r = await fetch(`/api/giftcards?${params}`)
      const d = await r.json()
      if (id !== reqId.current) return
      const next = (d.items || []) as GiftIndexRow[]
      setItems(prev => page === 1 ? next : [...prev, ...next])
      setMeta({ total: d.total || 0, page: d.page || page, hasMore: !!d.hasMore })
    } finally {
      if (id === reqId.current) { setLoading(false); setLoadingMore(false) }
    }
  }

  useEffect(() => {
    if (useInitial) {
      setItems(initial.items)
      setMeta({ total: initial.total, page: initial.page, hasMore: initial.hasMore })
      setLoading(false)
      return
    }
    setItems([]); load(1)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, country, payment, category, sort, inStockOnly])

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
  }, [meta.hasMore, meta.page, loading, loadingMore, q, country, payment, category, sort, inStockOnly])

  if (loading) {
    return (
      <div className="flex justify-center py-20" role="status" aria-live="polite">
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
        <span className="sr-only">{t('loadingEllipsis')}</span>
      </div>
    )
  }

  const countLabel = q
    ? (meta.total ? t('giftCardsFor', { n: meta.total.toLocaleString(), q }) : t('noGiftCards'))
    : !meta.total
      ? t('noGiftCards')
      : (country && country !== 'all' && country !== 'ALL' && countryName)
        ? t('giftCardsToBrowseInCountry', { n: meta.total.toLocaleString(), country: countryName })
        : t('giftCardsToBrowse', { n: meta.total.toLocaleString() })

  return (
    <div className="min-w-0">
      <p className="text-sm text-muted-foreground mb-4">{countLabel}</p>
      {items.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2 min-[390px]:gap-3 sm:gap-4">
          {items.map(row => (
            <GiftBrandCard key={row.id} row={row} onOpen={() => setOpenId(row.id)} />
          ))}
        </div>
      )}
      {meta.hasMore && (
        <div ref={moreRef} className="flex justify-center py-8">
          {loadingMore && <Loader2 className="h-6 w-6 animate-spin text-primary" />}
        </div>
      )}
      {openId && (
        <CompareSheet id={openId} preview={items.find(x => x.id === openId)} onClose={() => setOpenId(null)} />
      )}
    </div>
  )
}


const CAT_TILE: Record<string, string> = {
  Shopping: '#1E3A8A',
  'Food & Dining': '#9A3412',
  Gaming: '#5B21B6',
  'Entertainment & Streaming': '#9F1239',
  Travel: '#0F766E',
  'Mobile top-up': '#1D4ED8',
  Fashion: '#9D174D',
  Electronics: '#3730A3',
  Home: '#3F6212',
  Other: '#334155',
}

function BrandTile({ brand, category }: { brand: string; category: string }) {
  const initial = (brand.trim().charAt(0) || '?').toUpperCase()
  return (
    <div
      className="absolute inset-0 flex flex-col items-center justify-center gap-2 p-3 text-white"
      style={{ background: CAT_TILE[category] || CAT_TILE.Other }}
      aria-hidden="true"
    >
      <span className="text-3xl sm:text-4xl font-bold leading-none">{initial}</span>
      <span className="text-xs font-medium text-center line-clamp-2 opacity-95">{brand}</span>
    </div>
  )
}

function BrandArt({ image, images, brand, category }: { image?: string; images?: string[]; brand: string; category: string }) {
  const urls = (images && images.length ? images : image ? [image] : []).filter(Boolean)
  const [idx, setIdx] = useState(0)
  useEffect(() => { setIdx(0) }, [urls.join('|')])
  if (!urls.length || idx >= urls.length) {
    return <BrandTile brand={brand} category={category} />
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={urls[idx]}
      alt=""
      width={600}
      height={600}
      loading="lazy"
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => setIdx(i => i + 1)}
      className="absolute inset-0 h-full w-full object-contain p-4 transition-transform duration-200 group-hover:scale-[1.03]"
    />
  )
}

function SoldOutBadge({ className = '' }: { className?: string }) {
  const { t, locale } = useI18n()
  return (
    <span
      className={`inline-flex items-center rounded-full border border-red-800 bg-red-50 px-2 py-0.5 text-xs font-semibold text-red-800 ${className}`}
    >
      {t('soldOut')}
    </span>
  )
}

function GiftBrandCard({ row, onOpen }: { row: GiftIndexRow; onOpen: () => void }) {
  const { t, locale } = useI18n()
  const hasPrice = row.priceMin != null || row.priceMax != null
  return (
    <article className="group flex min-w-0 flex-col rounded-2xl border border-border bg-card overflow-hidden shadow-sm hover:border-primary/40 hover:shadow-md transition">
      <button type="button" onClick={onOpen} className="text-left flex flex-col flex-1 min-w-0">
        <div className="relative aspect-square w-full bg-background">
          <BrandArt image={row.image} images={row.images} brand={row.brand} category={row.category} />
          {row.stock === 'out' && (
            <span className="absolute top-2 left-2 z-10">
              <SoldOutBadge />
            </span>
          )}
        </div>
        <div className="p-3 flex flex-col gap-1 flex-1">
          <span className="text-sm font-medium leading-snug line-clamp-2 group-hover:text-primary">{row.brand}</span>
          {row.stock === 'out' && <SoldOutBadge />}
          <span className="text-xs text-muted-foreground line-clamp-1">{catLabel(t, row.category)}{row.country ? ` · ${regionName(locale, row.countryCode, row.country, t)}` : ''}</span>
          {hasPrice ? (
            <GiftPrice priceMin={row.priceMin} priceMax={row.priceMax} currency={row.currency} />
          ) : (
            <span className="text-xs text-muted-foreground">{t('noPriceListed')}</span>
          )}
          <div className="mt-auto pt-1 flex items-center gap-1.5 min-w-0 flex-wrap">
            <span className="text-xs text-muted-foreground">{t('shopsCount', { n: row.shopCount })}</span>
            {row.payments.includes('lightning') && <PaymentBadge status="PASS_LN" className="flex-shrink-0 scale-90 origin-left" />}
            {row.payments.includes('onchain') && <PaymentBadge status="PASS_ONCHAIN" className="flex-shrink-0 scale-90 origin-left" />}
          </div>
        </div>
      </button>
    </article>
  )
}

function CompareSheet({ id, preview, onClose }: { id: string; preview?: GiftIndexRow; onClose: () => void }) {
  const { t, locale } = useI18n()
  const [detail, setDetail] = useState<GiftBrandDetail | null>(null)
  const [err, setErr] = useState(false)
  const [liveStock, setLiveStock] = useState<Record<string, string>>({})

  useEffect(() => {
    let alive = true
    setDetail(null); setErr(false); setLiveStock({})
    fetch(`/api/giftcards/${encodeURIComponent(id)}`)
      .then(r => { if (!r.ok) throw new Error('missing'); return r.json() })
      .then(d => { if (alive) setDetail(d) })
      .catch(() => { if (alive) setErr(true) })
    fetch(`/api/live-gift-stock?id=${encodeURIComponent(id)}`)
      .then(r => { if (!r.ok) throw new Error('missing'); return r.json() })
      .then(d => {
        if (!alive) return
        const map: Record<string, string> = {}
        for (const o of d.offers || []) {
          if (o && o.productUrl && (o.stock === 'in' || o.stock === 'out' || o.stock === 'preorder')) {
            map[o.productUrl] = o.stock
          }
        }
        setLiveStock(map)
      })
      .catch(() => { /* keep crawled stock */ })
    return () => { alive = false }
  }, [id])

  const dismiss = useBackToClose(true, onClose, id)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') dismiss() }
    window.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = prev }
  }, [dismiss])

  const brand = detail?.brand || preview?.brand || ''
  const country = detail?.country || preview?.country || ''
  const offers: GiftOffer[] = (detail?.offers || []).slice().sort((a, b) => {
    const as = liveStock[a.productUrl] || a.stock || ''
    const bs = liveStock[b.productUrl] || b.stock || ''
    return Number(as === 'out') - Number(bs === 'out')
  })

  return (
    <div className="fixed inset-0 z-50" role="dialog" aria-modal="true" aria-labelledby="gift-compare-title">
      <button type="button" className="absolute inset-0 bg-black/50" aria-label={t('close')} onClick={dismiss} />
      <div className="absolute inset-x-0 bottom-0 sm:inset-auto sm:top-1/2 sm:left-1/2 sm:-translate-x-1/2 sm:-translate-y-1/2 w-full sm:max-w-lg max-h-[88vh] overflow-y-auto rounded-t-2xl sm:rounded-2xl border border-border bg-background shadow-xl">
        <div className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-border bg-background/95 px-4 py-3 backdrop-blur">
          <div className="min-w-0">
            <h2 id="gift-compare-title" className="text-lg font-semibold tracking-tight truncate">
              {t('compareTitle', { brand, country: country || '—' })}
            </h2>
            {detail?.category && (
              <p className="text-xs text-muted-foreground mt-0.5">{catLabel(t, detail.category)}</p>
            )}
          </div>
          <button type="button" onClick={dismiss} className="rounded-full p-2 hover:bg-muted" aria-label={t('close')}>
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="p-4 space-y-3">
          {!detail && !err && (
            <div className="flex justify-center py-10">
              <Loader2 className="h-6 w-6 animate-spin text-primary" />
            </div>
          )}
          {err && <p className="text-sm text-muted-foreground">{t('noGiftCards')}</p>}
          {offers.map((o, i) => (
            <article key={(o.productUrl || o.shopId) + i} className="rounded-2xl border border-border bg-card p-3 flex flex-col gap-2">
              <div className="flex items-center justify-between gap-2 min-w-0">
                <span className="font-medium truncate">{o.shopName}</span>
                <span className="flex items-center gap-2 shrink-0">
                  {(liveStock[o.productUrl] || o.stock) === 'out' && <SoldOutBadge />}
                  <PaymentBadge status={paymentStatus(o.payment)} />
                </span>
              </div>
              {(o.priceMin != null || o.priceMax != null || (o.denominations || []).length > 0) ? (
                <GiftPrice priceMin={o.priceMin} priceMax={o.priceMax} currency={o.currency} denominations={o.denominations} />
              ) : (
                <span className="text-xs text-muted-foreground">{t('noPriceListed')}</span>
              )}
              {o.denominations && o.denominations.length > 1 && (
                <p className="text-xs text-muted-foreground tabular-nums">
                  {o.denominations.map(n => formatPlain(n, o.currency)).join(' · ')}
                </p>
              )}
              {o.productUrl && (
                <a
                  href={o.productUrl}
                  target="_blank"
                  rel={outboundRel(o.shopId, o.productUrl)}
                  className="inline-flex items-center gap-1.5 text-sm font-medium text-primary hover:underline"
                >
                  {t('openOnShop', { shop: o.shopName })}
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                </a>
              )}
            </article>
          ))}
        </div>
      </div>
    </div>
  )
}

function formatPlain(n: number, currency?: string) {
  return formatPrice(String(n), currency)
}
