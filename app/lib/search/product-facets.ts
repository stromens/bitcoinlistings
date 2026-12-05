import fs from 'fs'
import path from 'path'
import { valueSlug } from '@/lib/browse-facets'

/** Per-product facet index for search results (built by tools/build_facets.py -> app/public/ps/pf/, zero AI).
 *  meta.json: facet definitions + floor rules. <shard>.json: { "<gid>": [[facetIdx, valueIdx | valueIdx[], imperialIdx?], ...] } */
type FDef = { k: string; l: string; vals: string[]; multi?: 1; unit?: 'length' | 'weight' | 'volume'; imp?: string[] }
type PFMeta = {
  v: number; shardSize: number; shards: number[]; facets: FDef[]
  floors: { minItems: number; minShare: number; minVal: number; lowShare: Record<string, number>; lowShareMin: number; singleOk: string[] }
}
type Entry = [number, number | number[], (number | number[])?]   // imperial: one index or a list (multi-value Length)

const gc = globalThis as unknown as { __pfMeta?: PFMeta | null; __pfShards?: Map<number, Record<string, Entry[]>> }
const dir = () => process.env.PRODUCT_FACETS_DIR || path.join(process.cwd(), 'public', 'ps', 'pf')

async function readJson<T>(rel: string): Promise<T | null> {
  const fp = path.join(dir(), rel)
  try {
    if (fs.existsSync(fp)) return JSON.parse(fs.readFileSync(fp, 'utf8')) as T
    if (process.env.VERCEL_URL) {
      const r = await fetch(`https://${process.env.VERCEL_URL}/ps/pf/${rel}`, { cache: 'force-cache' })
      if (r.ok) return (await r.json()) as T
    }
  } catch { /* missing */ }
  return null
}

async function loadMetaPF(): Promise<PFMeta | null> {
  if (gc.__pfMeta !== undefined) return gc.__pfMeta
  gc.__pfMeta = await readJson<PFMeta>('meta.json')
  return gc.__pfMeta
}

async function loadShards(ids: number[]): Promise<void> {
  const meta = gc.__pfMeta
  if (!meta) return
  if (!gc.__pfShards) gc.__pfShards = new Map()
  const need = new Set<number>()
  for (const g of ids) { const sh = Math.floor(g / meta.shardSize); if (!gc.__pfShards.has(sh)) need.add(sh) }
  await Promise.all([...need].map(async sh => {
    const d = await readJson<Record<string, Entry[]>>(sh + '.json')
    gc.__pfShards!.set(sh, d || {})
  }))
}

function entriesOf(g: number): Entry[] | undefined {
  const meta = gc.__pfMeta
  if (!meta || !gc.__pfShards) return undefined
  return gc.__pfShards.get(Math.floor(g / meta.shardSize))?.[String(g)]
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

export type SearchFacetValue = { slug: string; label: string; n: number; on: boolean }
export type SearchFacet = { k: string; l: string; values: SearchFacetValue[]; unit?: FDef['unit'] }
export type UnitSys = 'metric' | 'imperial'

/** f_<facet>=slug[,slug] from the request. */
export function parseFacetParams(sp: URLSearchParams): Map<string, Set<string>> {
  const sel = new Map<string, Set<string>>()
  sp.forEach((v, k) => {
    if (!/^f_[a-z_]+$/.test(k) || !v) return
    const s = new Set(v.split(',').map(x => x.trim()).filter(Boolean))
    if (s.size) sel.set(k.slice(2), s)
  })
  return sel
}

// sets of value indexes (facets can have > 31 values, so no bitmasks)
type Masks = { m: Set<number>; i: Set<number> }

function maskFor(list: { slug: string }[] | undefined, want: Set<string>): Set<number> {
  const m = new Set<number>()
  ;(list || []).forEach((v, i) => { if (want.has(v.slug)) m.add(i) })
  return m
}
const overlaps = (a: Set<number> | undefined, b: Set<number>) => {
  if (!a || !a.size || !b.size) return false
  for (const x of b) if (a.has(x)) return true
  return false
}

/** Filter ordered ids by selected facets and compute facet views for the result set.
 *  OR within a facet, AND across facets. Counts for a facet ignore that facet's own selection. */
export async function applySearchFacets<T extends { id: number; score?: number }>(
  ordered: T[], selected: Map<string, Set<string>>, units: UnitSys,
): Promise<{ ordered: T[]; facets: SearchFacet[]; active: { k: string; slug: string; label: string }[] }> {
  const meta = await loadMetaPF()
  if (!meta) return { ordered, facets: [], active: [] }
  // Ranker appends never-scored filler (score < 0) so totals and deep pages stay complete.
  // Floors, counts and (when a facet is on) the filtered list use real matches only.
  const real = ordered.filter(o => o.score == null || o.score >= 0)
  const filler = real.length && real.length < ordered.length
    ? ordered.filter(o => o.score != null && o.score < 0)
    : []
  const pool = real.length ? real : ordered
  await loadShards(pool.map(o => o.id))
  const defs = meta.facets.map(f => ({ ...f, mvals: slugList(f.vals), ivals: f.imp ? slugList(f.imp, 'i-') : undefined }))
  const byKey = new Map(defs.map((f, i) => [f.k, i]))
  // valid selections only
  const sel = new Map<number, Masks>()
  const active: { k: string; slug: string; label: string }[] = []
  for (const [k, want] of selected) {
    const fi = byKey.get(k)
    if (fi == null) continue
    const f = defs[fi]
    const m = maskFor(f.mvals, want), i = maskFor(f.ivals, want)
    if (m.size || i.size) sel.set(fi, { m, i })
    for (const v of [...f.mvals, ...(f.ivals || [])]) if (want.has(v.slug)) active.push({ k, slug: v.slug, label: `${f.l}: ${v.label}` })
  }
  // per item: facet idx -> {metric mask, imperial mask}
  const itemMasks = (g: number): Map<number, Masks> | null => {
    const es = entriesOf(g)
    if (!es) return null
    const out = new Map<number, Masks>()
    for (const e of es) {
      const vals = Array.isArray(e[1]) ? e[1] : [e[1]]
      const m = new Set<number>()
      for (const v of vals) if (v >= 0) m.add(v)
      const imp = new Set<number>()
      if (e.length > 2 && e[2] != null) for (const x of Array.isArray(e[2]) ? e[2] : [e[2]]) if (typeof x === 'number' && x >= 0) imp.add(x)
      out.set(e[0], { m, i: imp })
    }
    return out
  }
  const cache = new Map<number, Map<number, Masks> | null>()
  const masksOf = (g: number) => {
    let c = cache.get(g)
    if (c === undefined) { c = itemMasks(g); cache.set(g, c) }
    return c
  }
  const matches = (g: number, except?: number) => {
    if (!sel.size) return true
    const im = masksOf(g)
    for (const [fi, s] of sel) {
      if (fi === except) continue
      const x = im?.get(fi)
      if (!x || !(overlaps(x.m, s.m) || overlaps(x.i, s.i))) return false
    }
    return true
  }
  const base = pool
  const filteredReal = sel.size ? pool.filter(o => matches(o.id)) : pool
  const filtered = sel.size ? filteredReal : (filler.length ? [...filteredReal, ...filler] : filteredReal)
  const n = base.length
  const facets: (SearchFacet & { stated: number })[] = []
  const fl = meta.floors
  for (let fi = 0; fi < defs.length; fi++) {
    const f = defs[fi]
    const useImp = units === 'imperial' && !!f.ivals
    const shown = useImp ? f.ivals! : f.mvals
    const counts = new Array(shown.length).fill(0)
    let stated = 0
    for (const o of base) {
      if (!matches(o.id, fi)) continue
      const x = masksOf(o.id)?.get(fi)
      if (!x) continue
      const mask = useImp ? x.i : x.m
      if (!mask.size) continue
      stated++
      for (const j of mask) if (j < shown.length) counts[j]++
    }
    const s = sel.get(fi)
    const isSel = (j: number, imp: boolean) => !!s && (imp ? s.i : s.m).has(j)
    if (!sel.has(fi)) {
      if (fl.lowShare[f.k] != null) {
        if (stated < fl.lowShare[f.k] || stated < fl.lowShareMin * n) continue
      } else if (stated < fl.minItems || stated < fl.minShare * n) continue
    }
    const values: SearchFacetValue[] = []
    shown.forEach((v, j) => {
      const on = isSel(j, useImp)
      if (counts[j] >= fl.minVal || on) values.push({ slug: v.slug, label: v.label, n: counts[j], on })
    })
    // cap at 24 values, keep selected
    let capped = values
    if (values.length > 24) {
      const keep = new Set([...values].sort((a, b) => b.n - a.n).slice(0, 24).map(v => v.slug))
      capped = values.filter(v => keep.has(v.slug) || v.on)
    }
    if (capped.length < 2 && !(capped.length === 1 && (fl.singleOk.includes(f.k) || capped[0].on))) continue
    facets.push({ k: f.k, l: f.l, values: capped, stated, ...(f.unit ? { unit: f.unit } : {}) })
  }
  // order: selected first, then by stated coverage
  facets.sort((a, b) => Number(sel.has(byKey.get(b.k)!)) - Number(sel.has(byKey.get(a.k)!)) || b.stated - a.stated)
  return { ordered: filtered, facets: facets.slice(0, 10).map(({ stated, ...f }) => f), active }
}

