import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { StaticProductGrid } from '@/components/static-product-grid'
import { InfiniteMore } from '@/components/infinite-more'
import { EmptyResults } from '@/components/empty-results'
import { loadTree, children, nodeItems, tileImages, type BrowseTree, type BrowseNode, type BrowseItem } from '@/lib/browse'
import { BrowseTiles } from '@/components/browse-tiles'
import { loadMeta, productsByIds } from '@/lib/search/product-store'
import { fetchPriceRates } from '@/lib/price-rates'
import { getVet, acceptsLightning, acceptsOnchain } from '@/lib/vet'
import { fmtN } from '@/lib/seo'
import { loadFacets, indexFacets, resolveUnits, UNITS_COOKIE } from '@/lib/browse-facets'
import { BrowseFacetPanel, type FacetView, type ActiveChip } from '@/components/browse-facets'
import { BrowseShipFilter, BrowseShipUnknownToggle, BrowseOosToggle } from '@/components/browse-ship-filter'
import { shipKeeps, isShipCountry, type ShipState } from '@/lib/shipto'
import { visitorShipState, shipTier, orderByShipTier } from '@/lib/visitor-ship'
import { serverShipChoice } from '@/lib/visitor-ship-server'
import { headers, cookies } from 'next/headers'
import { getT } from '@/lib/i18n/get-locale'
import { catLabel } from '@/lib/i18n/browse-labels'

export const dynamic = 'force-dynamic'
export const metadata: Metadata = { title: 'Browse' }

const PAGE = 48
type SP = { sort?: string; min?: string; max?: string; shop?: string; pay?: string; page?: string } & Record<string, string | undefined>
const FIXED_KEYS = ['sort', 'min', 'max', 'shop', 'pay', 'ship', 'shipu', 'oos', 'page']
const isFacetKey = (k: string) => /^f_[a-z_]+$/.test(k)
const SORTS: [string, 'uiFeatured' | 'sortPriceAsc' | 'sortPriceDesc' | 'recentlyAdded'][] = [['', 'uiFeatured'], ['price-asc', 'sortPriceAsc'], ['price-desc', 'sortPriceDesc'], ['recent', 'recentlyAdded']]

function qs(base: SP, over: Partial<SP>): string {
  const m = { ...base, ...over } as Record<string, string | undefined>
  const u = new URLSearchParams()
  for (const k of [...FIXED_KEYS, ...Object.keys(m).filter(isFacetKey).sort()]) { const v = m[k]; if (v && !(k === 'page' && v === '1')) u.set(k, v) }
  const s = u.toString()
  return s ? '?' + s : ''
}
const href = (key: string) => '/browse' + (key ? '/' + key : '')

function Nav({ tree, cur: key }: { tree: BrowseTree; cur: string }) {
  const open = new Set<string>()
  key.split('/').reduce((acc, part) => { const k = acc ? acc + '/' + part : part; open.add(k); return k }, '')
  const render = (parent: string, depth: number): React.ReactNode => (
    <ul className={depth ? 'ml-3 border-l pl-2' : ''}>
      {children(tree, parent).map(n => (
        <li key={n.k}>
          <Link href={href(n.k)} className={`flex justify-between gap-2 py-1 text-sm hover:text-foreground ${n.k === key ? 'font-semibold text-foreground' : 'text-muted-foreground'}`}>
            <span>{catLabel(getT().locale, n.k, n.l)}</span><span className="tabular-nums text-xs">{fmtN(n.n)}</span>
          </Link>
          {open.has(n.k) && depth < 2 && children(tree, n.k).length > 0 && render(n.k, depth + 1)}
        </li>
      ))}
    </ul>
  )
  const { t } = getT()
  return <nav aria-label={t('uiCategories')}>{render('', 0)}</nav>
}

export default async function BrowsePage({ params, searchParams }: { params: { path?: string[] }; searchParams?: SP }) {
  const { t } = getT()
  const tree = await loadTree()
  if (!tree) notFound()
  const key = (params.path || []).map(decodeURIComponent).join('/')
  const node = key ? tree.nodes.find(n => n.k === key) : null
  if (key && !node) notFound()
  let sp: SP = searchParams || {}
  const crumbs: BrowseNode[] = []
  if (node) {
    let cur: BrowseNode | undefined = node
    while (cur) { crumbs.unshift(cur); const p: string | null = cur.p; cur = p ? tree.nodes.find(n => n.k === p) : undefined }
  }

  if (!node) {
    const depts = children(tree, '')
    return (
      <SiteShell>
        <div className="mx-auto max-w-6xl px-4 py-8">
          <h1 className="text-2xl font-semibold mb-6">{t('uiBrowse')}</h1>
          <BrowseTiles nodes={depts} imgs={await tileImages(depts)} hrefOf={href} size="lg" />
        </div>
      </SiteShell>
    )
  }

  const [meta, ratesR] = await Promise.all([loadMeta(), fetchPriceRates()])
  const rates = ratesR?.rates || null
  let items: BrowseItem[] = await nodeItems(tree, key)
  // shop options from this node, biggest first
  const shopCount = new Map<number, number>()
  for (const it of items) shopCount.set(it.s, (shopCount.get(it.s) || 0) + 1)
  const shopOpts = [...shopCount.entries()].sort((a, b) => b[1] - a[1]).slice(0, 80)
    .map(([si, n]) => ({ si, n, id: meta.shops[si]?.id || '', name: (meta.shops[si]?.name || '').trim() })).filter(s => s.id)
    .sort((a, b) => a.name.localeCompare(b.name))
  const shopSi = sp.shop ? meta.shops.findIndex(s => s.id === sp.shop) : -1
  if (shopSi >= 0) items = items.filter(it => it.s === shopSi)
  if (sp.pay === 'lightning' || sp.pay === 'onchain') {
    const okPay = new Map<number, boolean>()
    items = items.filter(it => {
      let v = okPay.get(it.s)
      if (v === undefined) {
        const st = getVet(meta.shops[it.s]?.id || '')?.status
        v = sp.pay === 'lightning' ? acceptsLightning(st) : acceptsOnchain(st)
        okPay.set(it.s, v)
      }
      return v
    })
  }
  const usd = (it: BrowseItem): number | null => {
    if (it.p == null) return null
    if (!rates) return it.cur === 'USD' ? it.p : null
    const per = rates[it.cur], u = rates.USD
    return per && u ? (it.p / per) * u : null
  }
  const lo = sp.min ? parseFloat(sp.min) : NaN, hi = sp.max ? parseFloat(sp.max) : NaN
  if (!isNaN(lo) || !isNaN(hi)) items = items.filter(it => { const u = usd(it); return u != null && (isNaN(lo) || u >= lo) && (isNaN(hi) || u <= hi) })
  // "Ships to" country filter (tools/build_shipto.py -> app/data/shipto.json). yes = known to ship there;
  // no = known not to; unknown = no checkout / shipping-zone data (or a sampled probe never tested the country).
  // Unknown shops never count as shipping there; the low-key toggle (shipu=0 turns it off, default on) includes them.
  const includeUnknown = sp.shipu !== '0'
  const shipRaw = (sp.ship || '').toUpperCase()
  let shipCC = ''
  const shipStateOf = new Map<number, ShipState>()
  const stateFor = (si: number, cc: string): ShipState => {
    let v = shipStateOf.get(si)
    if (v === undefined) { v = visitorShipState(meta.shops[si]?.id || '', cc); shipStateOf.set(si, v) }
    return v
  }
  // Default = visitor country (URL > cookie bls_ship > IP), unless the visitor chose "all" (any country).
  const choice = serverShipChoice(sp.ship)
  if (isShipCountry(choice.cc)) shipCC = choice.cc
  else if (isShipCountry(shipRaw)) shipCC = shipRaw
  if (shipCC) {
    shipStateOf.clear()
    items = items.filter(it => shipKeeps(stateFor(it.s, shipCC), includeUnknown))
  }
  // Default: hide only explicitly sold-out items (o >= 3). Unknown / preorder stay visible. oos=1 includes sold out.
  const includeOos = sp.oos === '1'
  if (!includeOos) items = items.filter(it => it.o < 3)
  // category facets (precomputed by tools/build_facets.py): OR within a facet, AND across facets.
  // Unit-switchable facets (length / weight / volume) carry a second set of imperial buckets ("i-" slugs);
  // a selection filters by the bucket system it was chosen in, so switching units never changes results.
  const fIdx = indexFacets(await loadFacets(key))
  let units: 'metric' | 'imperial' = 'metric'
  {
    let ck = ''
    let geo = ''
    try { ck = cookies().get(UNITS_COOKIE)?.value || '' } catch { /* no request */ }
    try { geo = (headers().get('x-vercel-ip-country') || '').toUpperCase() } catch { /* no request */ }
    units = resolveUnits(ck, geo)
  }
  const selected = new Map<string, Set<string>>()   // facet key -> selected value slugs (either system)
  const facetViews: FacetView[] = []
  const activeChips: ActiveChip[] = []
  let hasUnitFacet = false
  if (fIdx) {
    for (const f of fIdx.facets) {
      const raw = sp['f_' + f.k]
      if (!raw) continue
      const want = new Set(String(raw).split(',').filter(Boolean))
      const all = [...f.vals, ...(f.imp || [])]
      const ok = new Set(all.filter(v => want.has(v.slug)).map(v => v.slug))
      if (ok.size) selected.set(f.k, ok)
    }
    const bitsOf = (list: { slug: string }[] | undefined, slugs: Set<string>) => {
      let m = 0
      ;(list || []).forEach((v, i) => { if (slugs.has(v.slug)) m |= 1 << i })
      return m
    }
    const matches = (g: number, except?: string) => {
      for (const [fk, slugs] of selected) {
        if (fk === except) continue
        const f = fIdx.facets.find(x => x.k === fk)!
        const mMask = bitsOf(f.vals, slugs)
        const iMask = bitsOf(f.imp, slugs)
        const gm = fIdx.byGid.get(fk)?.get(g) || 0
        const gi = fIdx.byGidImp.get(fk)?.get(g) || 0
        if (!((gm & mMask) || (gi & iMask))) return false
      }
      return true
    }
    const base = items
    if (selected.size) items = items.filter(it => matches(it.g))
    const withSel = (fk: string, slugs: Set<string>): Record<string, string | undefined> => {
      const o: Record<string, string | undefined> = { ...sp, page: undefined }
      o['f_' + fk] = slugs.size ? [...slugs].join(',') : undefined
      return o
    }
    for (const f of fIdx.facets) {
      const sel = selected.get(f.k) || new Set<string>()
      const useImp = units === 'imperial' && !!f.imp
      if (f.imp) hasUnitFacet = true
      const shown = useImp ? f.imp! : f.vals
      const gidMap = (useImp ? fIdx.byGidImp.get(f.k) : fIdx.byGid.get(f.k)) || new Map<number, number>()
      const counts = new Array(shown.length).fill(0)
      for (const it of base) {
        if (!matches(it.g, f.k)) continue
        const mask = gidMap.get(it.g) || 0
        if (!mask) continue
        for (let i = 0; i < shown.length; i++) if (mask & (1 << i)) counts[i]++
      }
      const values = shown.map((v, i) => {
        const on = sel.has(v.slug)
        const next = new Set(sel)
        if (on) next.delete(v.slug); else next.add(v.slug)
        return { slug: v.slug, label: v.label, n: counts[i], on, href: href(key) + qs(sp, withSel(f.k, next) as Partial<SP>) }
      }).filter(v => v.n > 0 || v.on)
      if (values.length) facetViews.push({ k: f.k, l: f.l, values })
      // active chips: shown-system selections here; selections from the other system too (with their own label)
      const other = useImp ? f.vals : (f.imp || [])
      for (const v of [...shown, ...other]) if (sel.has(v.slug)) {
        const next = new Set(sel); next.delete(v.slug)
        activeChips.push({ label: `${f.l}: ${v.label}`, href: href(key) + qs(sp, withSel(f.k, next) as Partial<SP>), slug: v.slug, k: f.k })
      }
    }
  }
  const clearFacets: Record<string, string | undefined> = { ...sp, page: undefined }
  for (const k of Object.keys(clearFacets)) if (isFacetKey(k)) clearFacets[k] = undefined

  if (sp.sort === 'price-asc' || sp.sort === 'price-desc') {
    const dir = sp.sort === 'price-asc' ? 1 : -1
    const withU = items.map(it => ({ it, u: usd(it) }))
    withU.sort((a, b) => (a.u == null ? 1 : 0) - (b.u == null ? 1 : 0) || (a.it.o >= 3 ? 1 : 0) - (b.it.o >= 3 ? 1 : 0) || ((a.u ?? 0) - (b.u ?? 0)) * dir)
    items = withU.map(x => x.it)
  } else if (sp.sort === 'recent') {
    const ts = (si: number) => Date.parse(meta.shops[si]?.createdAt || '') || 0
    items = items.map((it, i) => ({ it, i, t: ts(it.s) })).sort((a, b) => b.t - a.t || a.i - b.i).map(x => x.it)
  }
  // Default order with a ships-to country: known-yes first, unknown after; EU visitors see EU-based shops first within each.
  if (shipCC && !sp.sort) {
    items = orderByShipTier(items, it => shipTier(shipCC, stateFor(it.s, shipCC), meta.shops[it.s]?.countryCode))
  }
  const total = items.length
  const pages = Math.max(1, Math.ceil(total / PAGE))
  const page = Math.min(pages, Math.max(1, parseInt(sp.page || '1', 10) || 1))
  const products = await productsByIds(items.slice((page - 1) * PAGE, page * PAGE).map(it => it.g))
  const labels = { inStock: t('inStock'), soldOut: t('soldOut'), preorder: t('preorder'), lightning: t('lightning'), onchain: t('onchain') }
  const subs = children(tree, key)
  const subImgs = await tileImages(subs)
  const sel = 'h-9 rounded-md border bg-background px-2 text-sm lg:px-1.5'

  return (
    <SiteShell>
      <div className="mx-auto max-w-7xl px-4 py-6">
        <nav aria-label={t('uiBreadcrumb')} className="mb-3 flex flex-wrap items-center gap-1 text-sm text-muted-foreground">
          <Link href={href('')} className="hover:text-foreground">{t('uiBrowse')}</Link>
          {crumbs.map(c => (
            <span key={c.k} className="flex items-center gap-1"><span aria-hidden>›</span>
              {c.k === key ? <span className="text-foreground">{catLabel(getT().locale, c.k, c.l)}</span> : <Link href={href(c.k)} className="hover:text-foreground">{catLabel(getT().locale, c.k, c.l)}</Link>}
            </span>
          ))}
        </nav>
        <h1 className="text-2xl font-semibold mb-4">{catLabel(getT().locale, node.k, node.l)} <span className="text-base font-normal text-muted-foreground tabular-nums">{fmtN(node.n)}</span></h1>
        <div className="flex flex-col lg:flex-row gap-6">
          <details className="lg:hidden rounded-md border px-3 py-2"><summary className="text-sm font-medium">{t('uiCategories')}</summary><div className="mt-2"><Nav tree={tree} cur={key} /></div></details>
          <aside className="lg:w-60 shrink-0 hidden lg:block space-y-6">
            <BrowseFacetPanel facets={facetViews} active={activeChips} clearHref={href(key) + qs(sp, clearFacets as Partial<SP>)} units={hasUnitFacet ? units : undefined} />
            <Nav tree={tree} cur={key} />
          </aside>
          <div className="min-w-0 flex-1">
            {subs.length > 0 && <div className="mb-6"><BrowseTiles nodes={subs} imgs={subImgs} hrefOf={href} /></div>}
            {facetViews.length > 0 && (
              <div className="mb-3 lg:hidden"><BrowseFacetPanel facets={facetViews} active={activeChips} clearHref={href(key) + qs(sp, clearFacets as Partial<SP>)} units={hasUnitFacet ? units : undefined} /></div>
            )}
            <form method="get" className={`mb-4 flex flex-wrap items-end gap-2 lg:items-center lg:gap-1.5 ${shipCC ? '' : 'lg:flex-nowrap'}`}>
              {Object.entries(sp).filter(([k, v]) => isFacetKey(k) && v).map(([k, v]) => <input key={k} type="hidden" name={k} value={v} />)}
              <select name="sort" defaultValue={sp.sort || ''} className={`${sel} lg:max-w-[8rem]`} aria-label={t('sort')}>
                {SORTS.map(([v, l]) => <option key={v} value={v}>{t(l)}</option>)}
              </select>
              <select name="pay" defaultValue={sp.pay || ''} className={`${sel} lg:max-w-[10.5rem]`} aria-label={t('allPayments')}>
                <option value="">{t('uiLightningOrOnchain')}</option><option value="lightning">{t('lightning')}</option><option value="onchain">{t('onchain')}</option>
              </select>
              <select name="shop" defaultValue={sp.shop || ''} className={`${sel} max-w-[12rem] lg:max-w-[8rem]`} aria-label={t('shops')}>
                <option value="">{t('allShopsNav')}</option>
                {shopOpts.map(s => <option key={s.id} value={s.id}>{s.name} ({fmtN(s.n)})</option>)}
              </select>
              <BrowseShipFilter value={shipCC || (sp.ship === 'all' ? 'all' : '')} className={`${sel} max-w-[14rem] lg:max-w-[9rem]`} />
              {shipCC && <BrowseShipUnknownToggle checked={includeUnknown} />}
              <BrowseOosToggle checked={includeOos} />
              <input name="min" type="number" min="0" inputMode="decimal" defaultValue={sp.min || ''} placeholder={`${t('uiMin')} $`} className={`${sel} w-24 lg:w-[4.5rem]`} aria-label={`${t('uiMin')} $`} />
              <input name="max" type="number" min="0" inputMode="decimal" defaultValue={sp.max || ''} placeholder={`${t('uiMax')} $`} className={`${sel} w-24 lg:w-[4.5rem]`} aria-label={`${t('uiMax')} $`} />
              <button type="submit" className="h-9 shrink-0 rounded-md bg-primary px-4 text-sm text-primary-foreground lg:px-3">{t('uiApply')}</button>
              <span className="ml-auto shrink-0 text-sm text-muted-foreground tabular-nums">{fmtN(total)}</span>
            </form>
            {total === 0
              ? <EmptyResults clearHref={href(key) + '?ship=all'} />
              : (
                <div data-infinite-grid="">
                  <StaticProductGrid products={products} labels={labels} rates={rates} eager={4} />
                  <InfiniteMore
                    nextHref={page < pages ? href(key) + qs(sp, { page: String(page + 1) }) : null}
                    prevHref={page > 1 ? href(key) + qs(sp, { page: String(page - 1) }) : null}
                  />
                </div>
              )}
          </div>
        </div>
      </div>
    </SiteShell>
  )
}
