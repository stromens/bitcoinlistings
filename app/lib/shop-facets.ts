import fs from 'fs'
import path from 'path'
const CRC_TABLE = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0 } return t })()
function crc32(buf: Buffer): number { let c = 0xffffffff; for (let i = 0; i < buf.length; i++) c = CRC_TABLE[(c ^ buf[i]) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0 }
import { valueSlug, type UnitSys } from '@/lib/browse-facets'

/** Per-shop filter data for /shop/<slug> (built by tools/build_shop_facets.py -> app/public/ps/sf/<k>.json,
 *  k = crc32(shopId) % shards). Column arrays, one entry per listable product of the shop. */
export type ShopFacetDef = {
  k: string; l: string; vals: string[]; a: (number | number[])[]; multi?: 1
  unit?: 'length' | 'weight' | 'volume'; imp?: string[]; ia?: (number | number[])[]
}
export type ShopFacetFile = {
  n: number; st?: number[]; g: number[]; o: number[]; p: (number | null)[]; cur: string
  c: number[]; cats: [string, string][]; f: ShopFacetDef[]
  /** 1 = product has an image (absent in older files: no reordering). */
  im?: number[]
}
type Shard = { v: number; shards: number; shops: Record<string, ShopFacetFile> }

const gc = globalThis as unknown as { __shopF?: Map<number, Shard | null> }
const dir = () => process.env.SHOP_FACETS_DIR || path.join(process.cwd(), 'public', 'ps', 'sf')

async function loadShardFile(k: number): Promise<Shard | null> {
  if (!gc.__shopF) gc.__shopF = new Map()
  if (gc.__shopF.has(k)) return gc.__shopF.get(k) || null
  let d: Shard | null = null
  const fp = path.join(dir(), `${k}.json`)
  try {
    if (fs.existsSync(fp)) d = JSON.parse(fs.readFileSync(fp, 'utf8')) as Shard
    else if (process.env.VERCEL_URL) {
      const r = await fetch(`https://${process.env.VERCEL_URL}/ps/sf/${k}.json`, { cache: 'force-cache' })
      if (r.ok) d = (await r.json()) as Shard
    }
  } catch { d = null }
  gc.__shopF.set(k, d)
  return d
}

export async function loadShopFacets(shopId: string): Promise<ShopFacetFile | null> {
  // shard count is stored in meta.json; default 32
  let shards = 32
  try {
    const mp = path.join(dir(), 'meta.json')
    if (fs.existsSync(mp)) shards = (JSON.parse(fs.readFileSync(mp, 'utf8')).shards as number) || 32
  } catch { /* default */ }
  const k = crc32(Buffer.from(shopId, 'utf8')) % shards
  const d = await loadShardFile(k)
  return d?.shops?.[shopId] || null
}

export type ShopFacetValueView = { slug: string; label: string; n: number; on: boolean }
export type ShopFacetView = { k: string; l: string; unit?: string; values: ShopFacetValueView[] }
export type ShopFacetActive = { k: string; slug: string; label: string }

export type ShopFilterQuery = {
  selected: Map<string, Set<string>>
  units: UnitSys
  includeOos: boolean
  min: number | null
  max: number | null
  sort: string
}

function slugList(vals: string[], prefix = ''): { slug: string; label: string }[] {
  const out: { slug: string; label: string }[] = []
  for (const v of vals) {
    let s = prefix + valueSlug(v); let i = 2; const base = s
    while (out.some(o => o.slug === s)) s = `${base}-${i++}`
    out.push({ slug: s, label: v })
  }
  return out
}

const MIN_VAL = 3
const MIN_SHARE = 0.08
const MIN_ITEMS = 12
// Generic facets keep the browse floor (12 stated, 8%). Shop-specific facets (category, bullion, eSIM) are
// relative to the shop: 8% of the shop, never below 3, so small shops still get them.
const GENERIC = new Set(['brand', 'cpu', 'cpu_series', 'gpu', 'vram', 'ram', 'storage', 'screen_panel', 'panel', 'net', 'screen_size',
  'resolution', 'refresh', 'size', 'size_num', 'shoe_eu', 'shoe_us', 'shoe_uk', 'waist', 'gender', 'color', 'platform', 'drive_type',
  'headphone_type', 'anc', 'connectivity', 'case_size', 'movement', 'format', 'tyre_width', 'tyre_rim', 'volume', 'weight', 'pack',
  'wattage', 'material', 'age', 'roast', 'wine_type', 'gift_region', 'denom', 'cable_len', 'connector', 'usb_ver', 'hdmi_ver', 'dp_ver',
  'ports', 'mah', 'charger_w', 'battery_type', 'wheel', 'ddr', 'os', 'series', 'sync', 'condition', 'keyboard_layout'])

function valsOf(a: number | number[] | undefined): number[] {
  if (a == null || a === -1) return []
  return (Array.isArray(a) ? a : [a]).filter(v => v >= 0)
}

/** Filter a shop's items and compute its facet views. OR within a facet, AND across facets.
 *  Counts for a facet ignore that facet's own selection. Base = items passing stock / price filters. */
export function applyShopFilters(sf: ShopFacetFile, q: ShopFilterQuery) {
  const n = sf.n
  const idx: number[] = []
  for (let i = 0; i < n; i++) {
    if (!q.includeOos && sf.o[i] >= 3) continue
    const pr = sf.p[i]
    if (q.min != null && (pr == null || pr < q.min)) continue
    if (q.max != null && (pr == null || pr > q.max)) continue
    idx.push(i)
  }
  type Def = ShopFacetDef & { mvals: { slug: string; label: string }[]; ivals?: { slug: string; label: string }[]; useImp: boolean }
  const defs: Def[] = sf.f.map(f => ({
    ...f,
    mvals: slugList(f.vals),
    ivals: f.imp ? slugList(f.imp, 'i-') : undefined,
    useImp: q.units === 'imperial' && !!f.imp && !!f.ia,
  }))
  const itemVals = (fi: number, i: number): number[] => {
    const f = defs[fi]
    if (f.useImp) { const v = f.ia![i]; return (Array.isArray(v) ? v : [v]).filter(x => typeof x === 'number' && x >= 0) }
    return valsOf(f.a[i])
  }
  // selections (metric or imperial slugs both accepted)
  const sel = new Map<number, Set<number>>()      // facet -> metric idx
  const selI = new Map<number, Set<number>>()     // facet -> imperial idx
  const active: ShopFacetActive[] = []
  defs.forEach((f, fi) => {
    const want = q.selected.get(f.k)
    if (!want || !want.size) return
    const m = new Set<number>(), im = new Set<number>()
    f.mvals.forEach((v, j) => { if (want.has(v.slug)) { m.add(j); active.push({ k: f.k, slug: v.slug, label: `${f.l}: ${v.label}` }) } })
    f.ivals?.forEach((v, j) => { if (want.has(v.slug)) { im.add(j); active.push({ k: f.k, slug: v.slug, label: `${f.l}: ${v.label}` }) } })
    if (m.size) sel.set(fi, m)
    if (im.size) selI.set(fi, im)
  })
  const matches = (i: number, except?: number) => {
    for (const fi of new Set([...sel.keys(), ...selI.keys()])) {
      if (fi === except) continue
      const f = defs[fi]
      const mv = valsOf(f.a[i])
      const iv = f.ia ? (Array.isArray(f.ia[i]) ? (f.ia[i] as number[]) : [f.ia[i] as number]).filter(x => typeof x === 'number' && x >= 0) : []
      const okM = [...(sel.get(fi) || [])].some(v => mv.includes(v))
      const okI = [...(selI.get(fi) || [])].some(v => iv.includes(v))
      if (!okM && !okI) return false
    }
    return true
  }
  const anySel = sel.size + selI.size > 0
  let filtered = anySel ? idx.filter(i => matches(i)) : idx
  if (q.sort === 'price-asc' || q.sort === 'price-desc') {
    const dir = q.sort === 'price-asc' ? 1 : -1
    filtered = [...filtered].sort((a, b) => {
      const pa = sf.p[a], pb = sf.p[b]
      if (pa == null && pb == null) return a - b
      if (pa == null) return 1
      if (pb == null) return -1
      return (pa - pb) * dir || a - b
    })
  }
  // 2026-12-04: within the shop page's ordering (catalog order or price sort), products without an image go
  // after those with one. Stable, and nothing is removed.
  if (sf.im && sf.im.length === n) {
    const im = sf.im
    const withImg = filtered.filter(i => im[i])
    if (withImg.length && withImg.length < filtered.length) filtered = withImg.concat(filtered.filter(i => !im[i]))
  }
  const base = idx.length
  const facets: (ShopFacetView & { stated: number; pri: number })[] = []
  defs.forEach((f, fi) => {
    const shown = f.useImp ? f.ivals! : f.mvals
    const counts = new Array(shown.length).fill(0)
    let stated = 0
    for (const i of idx) {
      if (!matches(i, fi)) continue
      const vs = itemVals(fi, i)
      if (!vs.length) continue
      stated++
      for (const v of vs) if (v < counts.length) counts[v]++
    }
    const isSelected = sel.has(fi) || selI.has(fi)
    if (!isSelected) {
      const floor = GENERIC.has(f.k) ? Math.max(MIN_ITEMS, MIN_SHARE * base) : Math.max(MIN_VAL, MIN_SHARE * base)
      if (stated < floor) return
    }
    const values: ShopFacetValueView[] = []
    shown.forEach((v, j) => {
      const on = f.useImp ? !!selI.get(fi)?.has(j) : !!sel.get(fi)?.has(j)
      if (counts[j] >= MIN_VAL || on) values.push({ slug: v.slug, label: v.label, n: counts[j], on })
    })
    let capped = values
    if (values.length > 24) {
      const keep = new Set([...values].sort((a, b) => b.n - a.n).slice(0, 24).map(v => v.slug))
      capped = values.filter(v => keep.has(v.slug) || v.on)
    }
    if (!capped.length) return
    // one value only filters something when some items in the base lack it
    // generic single-value facets (brand, colour ...) only when they split the shop; shop-specific ones
    // (metal, type, purity, mint ...) stay so a shop like Gold with Coin still offers Metal = Gold
    if (capped.length < 2 && !capped[0].on && capped[0].n >= base && GENERIC.has(f.k)) return
    const pri = f.k === 'cat' ? 0 : 1
    facets.push({ k: f.k, l: f.l, values: capped, stated, pri, ...(f.unit ? { unit: f.unit } : {}) })
  })
  facets.sort((a, b) => a.pri - b.pri || b.stated - a.stated)
  return {
    items: filtered,
    base: idx,
    facets: facets.slice(0, 12).map(({ stated, pri, ...f }) => f),
    active,
  }
}
