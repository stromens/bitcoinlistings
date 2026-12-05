import Link from 'next/link'
import { HomeSearch } from '@/components/home-search'
import { HomeMockupCard } from '@/components/home-mockup-card'
import { StaticShopIcon } from '@/components/static-shop-icon'
import { StaticPaymentBadge } from '@/components/static-payment-badge'
import { HomeAdSlot } from '@/components/home-ad-slot'
import { loadTree, children, tileImages, tileSrcs } from '@/lib/browse'
import { loadMeta } from '@/lib/search/product-store'
import { fetchPriceRates } from '@/lib/price-rates'
import { getDoc } from '@/lib/listings'
import { getVet } from '@/lib/vet'
import { shopPath } from '@/lib/shop-slug'
import { getT } from '@/lib/i18n/get-locale'
import { catLabel } from '@/lib/i18n/browse-labels'
import { siteStats, fmtN } from '@/lib/seo'
import { HOME_ROWS, TILE_PICKS, resolvePicks } from '@/lib/home-mockup'
import type { PublicProduct } from '@/lib/products'
import fallbackData from '@/data/home-v3-fallback.json'

// Snapshot written by the pipeline (tools/); empty in a fresh checkout.
type HomeFallback = {
  depts: Array<{ k: string; l: string; img?: string; imgFallback?: string }>
  rows: Array<{ dept: string; products: unknown[] }>
}
const fallback = fallbackData as unknown as HomeFallback
import { shipState } from '@/lib/shipto'
import { shipTier, orderByShipTier, isInRegion, isEuroRegionVisitor } from '@/lib/visitor-ship'
import { serverShipChoice } from '@/lib/visitor-ship-server'
import { refillHomeRow } from '@/lib/home-ship-refill'
import { euPoolRefill, ROW_POOL_BUCKETS } from '@/lib/home-eu-pool'
import { dedupeFamilies, homeRowFitsDept, isCollageItem } from '@/lib/home-row-quality'

/** EU visitors: a Top picks row is EU-only when it can hold at least this many EU-based items. */
const EU_ONLY_MIN = 4
const EU_ONLY_TARGET = 8

/** Shipped snapshot used when browse leaves (public/ps/c) are missing from the prod build. */

/** Homepage v3 body (live hero, ad slot, department tiles, "Top picks" rows, Recently added).
 *  Used by the public homepage (/) and the admin mockup (/admin/browse/home).
 *  `deptHref` builds department links: admin browse on the mockup, public /search on the live homepage
 *  (the /admin/browse pages are admin-only on bitcoinlistings.org). */
export async function HomeV3({ deptHref }: { deptHref: (key: string, label: string) => string }) {
  const tree = await loadTree()
  const { t, locale } = getT()
  const depts = tree ? children(tree, '').filter(n => n.k !== 'other') : []
  const [imgs, ratesR, meta, st, ...rowLists] = await Promise.all([
    tileImages(depts),
    fetchPriceRates(),
    loadMeta(),
    siteStats(),
    ...HOME_ROWS.map(r => resolvePicks(r.picks, { limit: 8, dept: r.dept })),
  ])
  const tileOverrides = await Promise.all(depts.map(d => TILE_PICKS[d.k] ? resolvePicks([TILE_PICKS[d.k]], { onePerShop: false }) : Promise.resolve([])))
  const rates = ratesR?.rates || null
  type DeptTile = { k: string; l: string; img?: string; fb?: string }
  let tiles: DeptTile[] = depts.map((n, i) => {
    const ov = tileOverrides[i]?.[0]
    const srcs = ov?.img ? [ov.img, ov.imgFallback].filter(Boolean) as string[] : tileSrcs(n, imgs)
    return { k: n.k, l: n.l, img: srcs[0], fb: srcs.slice(1).join('|') || undefined }
  })
  if (tiles.length === 0) {
    tiles = fallback.depts.map(d => ({ k: d.k, l: d.l, img: d.img || undefined, fb: d.imgFallback || undefined }))
  }
  let lists: PublicProduct[][] = HOME_ROWS.map((r, ri) => {
    const live = rowLists[ri] || []
    if (live.length >= 3) return live
    const snap = fallback.rows.find(x => x.dept === r.dept)?.products || []
    return snap as PublicProduct[]
  })
  // Visitor "Ships to" default (cookie bls_ship > IP country): hide only products whose shop is known not to ship there;
  // unknown stays, after known-yes. EU visitors: EU-based shops first within each. Rows keep their curated order otherwise.
  const shipCC = serverShipChoice(undefined).cc
  const fits = (dept: string, p: PublicProduct) => homeRowFitsDept(dept, p.title) && !isCollageItem(p)
  lists = lists.map((row, i) => dedupeFamilies(row.filter(p => fits(HOME_ROWS[i].dept, p))))
  if (shipCC) {

    const ccOf = new Map(meta.shops.map(sh => [sh.id, sh.countryCode]))
    const shopCC = (p: PublicProduct) => ccOf.get(p.shop.id) || p.shop.country?.code
    const tier = (p: PublicProduct) => shipTier(shipCC, shipState(p.shop.id, shipCC), shopCC(p))
    for (let i = 0; i < lists.length; i++) {
      lists[i] = orderByShipTier(lists[i].filter(p => shipState(p.shop.id, shipCC) !== 'no'), tier)
    }
    // A row the filter cut below 3 is refilled from its department (known-yes first, then unknown-ships; known-no never),
    // so Top picks rows don't disappear for visitors whose country few curated picks ship to.
    for (let i = 0; i < lists.length; i++) {
      if (lists[i].length < 3) lists[i] = await refillHomeRow(tree, HOME_ROWS[i].dept, lists[i], shipCC)
      lists[i] = dedupeFamilies(lists[i])
      if (lists[i].length < 3) lists[i] = dedupeFamilies(await refillHomeRow(tree, HOME_ROWS[i].dept, lists[i], shipCC))
    }
    // Region visitor (ships-to country in EU27 + CH/NO/IS/LI): a row shows only products from shops based in
    // that region when at least EU_ONLY_MIN of its items are. If the curated row has fewer, Tech / Fashion /
    // Jewelry are topped up only from the quality-scored featured pool (+ region reserve), matched by pool bucket.
    // Still fewer than EU_ONLY_MIN: the row stays mixed, in-region first (and own-country first for CH/NO/IS/LI).
    if (isEuroRegionVisitor(shipCC)) {
      for (let i = 0; i < lists.length; i++) {
        const eu = dedupeFamilies(lists[i].filter(p => isInRegion(shopCC(p))))
        if (eu.length >= EU_ONLY_MIN) { lists[i] = eu; continue }
        const dept = HOME_ROWS[i].dept
        if (!ROW_POOL_BUCKETS[dept]) { lists[i] = dedupeFamilies(lists[i]); continue }
        const filled = dedupeFamilies(euPoolRefill(dept, eu, shipCC, { target: EU_ONLY_TARGET }))
        if (filled.length >= EU_ONLY_MIN) lists[i] = filled
        else lists[i] = dedupeFamilies(lists[i])
      }
    }
    // Re-rank after refill / in-region filter so own-country (CH/NO/IS/LI) and in-region shops stay first.
    for (let i = 0; i < lists.length; i++) lists[i] = orderByShipTier(lists[i].filter(p => fits(HOME_ROWS[i].dept, p)), tier)
  }
  const recent = [...meta.shops]
    .filter(s => s.count > 0 && !s.adult)
    .sort((a, b) => (Date.parse(b.createdAt || '') || 0) - (Date.parse(a.createdAt || '') || 0))
    .map(s => ({ s, d: getDoc(s.id) }))
    .filter(x => x.d && x.d.siteStatus !== 'dead' && getVet(x.s.id)?.status)
    .slice(0, 12)
  const seeAll = `${t('seeAll')} →`

  return (
    <>
      {/* Hero: same as the live homepage */}
      <section className="hero-glow px-4 pt-10 pb-8 sm:pt-16 sm:pb-14">
        <div className="mx-auto max-w-3xl text-center">
          <p className="mb-3 text-xs font-medium tracking-wide text-primary">{t('tagline')}</p>
          <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-balance">{t('heroTitle')}</h1>
          <div className="mt-8 text-left">
            <HomeSearch />
          </div>
          {locale === 'en' && st.products > 0 && (
            <p className="mt-3 text-xs text-muted-foreground">
              {fmtN(st.products)} products · {fmtN(st.shops)} shops · {fmtN(st.lightning)} accept Lightning
            </p>
          )}
          <div className="mt-5 flex flex-wrap items-center justify-center gap-2">
            <Link href="/lightning" className="inline-flex items-center gap-1.5 rounded-full bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90">
              {t('payLightning')}
            </Link>
            <Link href="/search" className="inline-flex items-center rounded-full border border-border bg-card px-4 py-2 text-sm font-medium hover:border-primary/40">
              {t('browseProducts')}
            </Link>
            <Link href="/gift-cards" className="inline-flex items-center rounded-full border border-border bg-card px-4 py-2 text-sm font-medium hover:border-primary/40">
              {t('browseGiftCards')}
            </Link>
            <Link href="/esims" className="inline-flex items-center rounded-full border border-border bg-card px-4 py-2 text-sm font-medium hover:border-primary/40">
              {t('browseEsims')}
            </Link>
            <Link href="/shops" className="inline-flex items-center rounded-full border border-border bg-card px-4 py-2 text-sm font-medium hover:border-primary/40">
              {t('allShopsCount', { n: st.shops })}
            </Link>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        {/* Ad slot */}
        <HomeAdSlot title={t('adWantHere')} cta={t('adContact')} adLabel={t('uiAd')} />

        {/* Departments */}
        {tiles.length > 0 && (
          <section className="mt-10 sm:mt-14">
            <div className="-mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-1 sm:-mx-6 sm:px-6 lg:mx-0 lg:grid lg:grid-cols-7 lg:gap-4 lg:overflow-visible lg:px-0">
              {tiles.map((n) => {
                const img = n.img, fb = n.fb
                return (
                  <Link key={n.k} href={deptHref(n.k, n.l)} className="group flex w-[104px] shrink-0 snap-start flex-col items-center gap-2.5 sm:w-[120px] lg:w-auto">
                    <div className="relative aspect-square w-full overflow-hidden rounded-2xl bg-white ring-1 ring-black/[0.06] transition-shadow group-hover:shadow-[0_8px_24px_-12px_rgba(0,0,0,0.2)] dark:ring-white/10">
                      {img ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={img} data-fb={fb} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-contain p-3 transition-transform duration-300 group-hover:scale-[1.04] sm:p-4" />
                      ) : (
                        <span className="absolute inset-0 flex items-center justify-center text-2xl font-semibold text-muted-foreground">{n.l.slice(0, 1)}</span>
                      )}
                    </div>
                    <span className="text-center text-[13px] font-medium leading-tight text-foreground/90 sm:text-sm">{catLabel(locale, n.k, n.l)}</span>
                  </Link>
                )
              })}
            </div>
          </section>
        )}

        {/* Top picks rows */}
        <div className="mt-12 space-y-12 sm:mt-16 sm:space-y-16" data-home-mix>
          {HOME_ROWS.map((r, ri) => {
            const list = lists[ri] || []
            if (list.length < 3) return null
            return (
              <section key={r.dept}>
                <div className="mb-4 flex items-baseline justify-between gap-4 sm:mb-5">
                  <h2 className="text-xl font-semibold tracking-tight sm:text-2xl">{t('uiTopPicksIn', { dept: catLabel(locale, r.dept, r.label) })}</h2>
                  <Link href={deptHref(r.dept, r.label)} className="shrink-0 text-sm text-muted-foreground hover:text-foreground">{seeAll}</Link>
                </div>
                <div className="-mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto px-4 pb-2 sm:-mx-6 sm:gap-5 sm:px-6 lg:mx-0 lg:px-0 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
                  {list.map((p, i) => (
                    <div key={(p.url || p.title) + i} className="w-[64%] shrink-0 snap-start sm:w-[38%] md:w-[29%] lg:w-[calc((100%-3*1.25rem)/4)]">
                      <HomeMockupCard p={p} rates={rates} eager={ri === 0 && i < 4} />
                    </div>
                  ))}
                </div>
              </section>
            )
          })}
        </div>

        {/* Recently added */}
        <section className="mb-14 mt-14 sm:mb-20 sm:mt-20">
          <div className="mb-4 flex items-baseline justify-between gap-4 sm:mb-5">
            <h2 className="text-xl font-semibold tracking-tight sm:text-2xl">{t('recentlyAdded')}</h2>
            <Link href="/recently-added" className="shrink-0 text-sm text-muted-foreground hover:text-foreground">{seeAll}</Link>
          </div>
          <div className="-mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-1 sm:-mx-6 sm:px-6 lg:mx-0 lg:grid lg:grid-cols-6 lg:px-0">
            {recent.map(({ s, d }) => (
              <Link key={s.id} href={shopPath(s.id)} className="flex w-[190px] shrink-0 snap-start flex-col gap-2.5 rounded-2xl bg-card p-3.5 ring-1 ring-black/[0.06] transition-shadow hover:shadow-[0_8px_24px_-12px_rgba(0,0,0,0.2)] dark:ring-white/10 lg:w-auto">
                <div className="flex min-w-0 items-start gap-2">
                  <StaticShopIcon fav={d!.fav} name={d!.name} size={22} className="mt-px" lazy={false} />
                  <span className="min-w-0 break-words text-sm font-semibold leading-tight">{d!.name.trim()}</span>
                </div>
                <div className="text-xs tabular-nums text-muted-foreground">{t('uiProductsCount', { n: s.count.toLocaleString(locale === 'pcm' ? 'en' : locale) })}</div>
                <StaticPaymentBadge status={getVet(s.id)?.status} />
              </Link>
            ))}
          </div>
        </section>
      </div>
    </>
  )
}
