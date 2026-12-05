/** eSIM country/region coverage loaded from the deterministic index (tools/esim_coverage.py). */
import fs from 'fs'
import path from 'path'
import coverage from '@/data/esim-coverage.json'
import { DOCS, outboundProductUrl, bigImg, thumbUrl } from '@/lib/listings'
import { getVet } from '@/lib/vet'
import type { PublicProduct } from '@/lib/products'
import type { SearchDoc } from '@/lib/search/engine'
import { countryLabel } from '@/lib/i18n/shop-text'
import { regionName } from '@/lib/i18n/region'
import type { EsimPlan } from '@/lib/esim-plan'
export type { EsimPlan, EsimSort } from '@/lib/esim-plan'
export { sortEsimPlans } from '@/lib/esim-plan'

export type EsimPlaceKind = 'country' | 'region' | 'other'

export type EsimPlace = {
  slug: string
  code: string
  kind: EsimPlaceKind
  name: string
  n: number
  ids: number[]
  flag: string
}

type Rec = [string, string, string, string, string, string, number, number, number]
type ShopMeta = {
  id: string
  name: string
  base: string
  imgp: string
  start: number
  count: number
  priceCheckedAt: string
  catalogSrc: string
  fav: string
  category: string
  shipsTo: string
  createdAt: string
}
type EsMeta = { builtAt: string; productCount: number; shardSize: number; shardCount: number; shops: ShopMeta[] }

const POPULAR = [
  'US', 'GB', 'FR', 'ES', 'IT', 'DE', 'JP', 'TH', 'AU', 'TR', 'AE',
]

/** Regions shown on /esims. Tiny or redundant tiles (EU vs Europe, MENA vs Middle East, GCC, etc.) stay off the grid; their /esim/<slug> pages remain. */
const FEATURED_REGIONS = new Set([
  'global', 'europe', 'asia', 'africa', 'north-america', 'balkans',
  'oceania', 'middle-east', 'southeast-asia', 'latin-america',
  'cis', 'central-america', 'caribbean',
])

const EU_FLAG = 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/4x3/eu.svg'

export function esimPlaces(): EsimPlace[] {
  return (coverage as { places: EsimPlace[] }).places
}

export function esimStats() {
  return (coverage as { stats: { products: number; mappedAny: number; other: number; countryTiles: number; regionTiles: number; pctMapped: number; pctWithCountry: number } }).stats
}

export function esimPlace(slug: string): EsimPlace | undefined {
  return esimPlaces().find(p => p.slug === slug)
}

export function esimSitemapPaths(): string[] {
  return esimPlaces().map(p => '/esim/' + p.slug)
}

export function placeFlag(p: EsimPlace): string {
  if (p.kind === 'country') return p.flag
  if (p.code === 'europe' || p.slug === 'europe' || p.code === 'eu' || p.slug === 'european-union') return EU_FLAG
  return p.flag
}

export function placeLabel(locale: string, p: EsimPlace, t?: (k: 'esimGlobal' | 'esimOther' | 'esimRegional', v?: never) => string): string {
  if (p.kind === 'country') return countryLabel(locale, p.code, p.name)
  if (p.kind === 'other') return t ? t('esimOther') : p.name
  if (p.code === 'global' || p.slug === 'global') return t ? t('esimGlobal') : p.name
  return regionName(locale, '', p.name) || p.name
}

export function gridSections(locale: string, detectedCode?: string) {
  const all = esimPlaces()
  const regions = all
    .filter(p => p.kind === 'region' && (FEATURED_REGIONS.has(p.slug) || FEATURED_REGIONS.has(p.code)))
    .sort((a, b) => {
      const ag = a.slug === 'global' || a.code === 'global' ? 0 : 1
      const bg = b.slug === 'global' || b.code === 'global' ? 0 : 1
      return ag - bg || b.n - a.n
    })
  const other = all.filter(p => p.kind === 'other')
  const countries = all.filter(p => p.kind === 'country')
  const detected = (detectedCode || '').toUpperCase()
  const popular: EsimPlace[] = []
  if (detected) {
    const mine = countries.find(c => c.code === detected)
    if (mine) popular.push(mine)
  }
  for (const code of POPULAR) {
    if (code === detected) continue
    const c = countries.find(x => x.code === code)
    if (c) popular.push(c)
  }
  // Popular (detected + featured) tiles stay out of the country grid so a
  // country such as Sweden is not shown twice on /esims.
  const popularSlugs = new Set(popular.map(p => p.slug))
  const rest = countries
    .filter(c => !popularSlugs.has(c.slug))
    .sort((a, b) => placeLabel(locale, a).localeCompare(placeLabel(locale, b), locale === 'pcm' ? 'en' : locale))
  return { regions, popular, countries: rest, other }
}

const docById = new Map<string, SearchDoc>()
function docOf(id: string): SearchDoc | undefined {
  if (!docById.size) for (const d of DOCS) docById.set(d.id, d)
  return docById.get(id)
}

function recToPublic(rec: Rec, shop: ShopMeta): PublicProduct | null {
  const [title, pth, imgS, price, currency, stock] = rec
  if (!pth) return null
  const d = docOf(shop.id)
  if (!d) return null
  const imgFull = imgS ? (shop.imgp || '') + imgS : ''
  const [img, imgFallback] = bigImg(imgFull)
  const vet = getVet(shop.id)
  const url = outboundProductUrl({ ...d, base: shop.base || d.base } as SearchDoc, pth)
  return {
    title,
    url,
    path: pth,
    img: img || thumbUrl(imgFull),
    imgFallback,
    price: price || '',
    currency: currency || '',
    stock: stock || '',
    priceCheckedAt: shop.priceCheckedAt || d.priceCheckedAt,
    catalogSrc: shop.catalogSrc || d.catalogSrc,
    node: rec[7] >= 0 ? rec[7] % 100 : -1,
    shop: {
      id: d.id,
      name: d.name.trim(),
      fav: d.fav,
      vetStatus: vet?.status || null,
      country: d.country,
      category: d.category,
      shipsTo: d.shipsTo,
      createdAt: d.createdAt,
    },
  }
}

function esDir() {
  return path.join(process.cwd(), 'public', 'es')
}

function loadEsMeta(): EsMeta {
  return JSON.parse(fs.readFileSync(path.join(esDir(), 'meta.json'), 'utf8')) as EsMeta
}

const shardCache = new Map<number, Rec[]>()
function loadShard(i: number): Rec[] {
  let s = shardCache.get(i)
  if (!s) {
    s = JSON.parse(fs.readFileSync(path.join(esDir(), 'p', `${i}.json`), 'utf8')) as Rec[]
    shardCache.set(i, s)
  }
  return s
}

export function esimPlansFor(slug: string): EsimPlan[] {
  const place = esimPlace(slug)
  if (!place) return []
  const meta = loadEsMeta()
  const gb = (coverage as { gb: Array<number | null> }).gb
  const days = (coverage as { days: Array<number | null> }).days
  const groups = new Map<number, number[]>()
  for (const id of place.ids) {
    const si = Math.floor(id / meta.shardSize)
    if (!groups.has(si)) groups.set(si, [])
    groups.get(si)!.push(id)
  }
  const out: EsimPlan[] = []
  for (const [si, ids] of groups) {
    const shard = loadShard(si)
    for (const id of ids) {
      const rec = shard[id - si * meta.shardSize]
      if (!rec) continue
      const shop = meta.shops[rec[6]]
      if (!shop) continue
      const p = recToPublic(rec, shop)
      if (!p) continue
      out.push({
        ...p,
        id,
        dataGb: gb[id] ?? null,
        validityDays: days[id] ?? null,
      })
    }
  }
  return out
}

