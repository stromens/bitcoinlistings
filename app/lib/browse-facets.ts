import fs from 'fs'
import path from 'path'

/** Precomputed category facets for /admin/browse (built by tools/build_facets.py, zero AI).
 *  One file per browse node: app/public/ps/f/<node with / -> ~>.json */
export type Facet = {
  k: string; l: string; vals: string[]; g: number[]
  c?: number[]   // single-value facets: index into vals
  m?: number[]   // multi-value facets: bitmask over vals
  cnt: number[]; cov: number
  /** unit-switchable facets (length / weight / volume): imperial nearest-centre buckets, aligned with g */
  unit?: 'length' | 'weight' | 'volume'
  imp?: { vals: string[]; ci: (number | number[])[]; cnt: number[] }   // a list when the item states several values (multi-value Length)
}
export type FacetFile = { v: number; n: number; f: Facet[] }
export type UnitSys = 'metric' | 'imperial'

const gc = globalThis as unknown as { __browseF?: Map<string, FacetFile | null> }
function cache() { if (!gc.__browseF) gc.__browseF = new Map(); return gc.__browseF }

export async function loadFacets(node: string): Promise<FacetFile | null> {
  const rel = node.replace(/\//g, '~') + '.json'
  const c = cache()
  if (c.has(rel)) return c.get(rel) || null
  let data: FacetFile | null = null
  const fp = path.join(process.env.FACETS_DIR || path.join(process.cwd(), 'public', 'ps', 'f'), rel)
  try {
    if (fs.existsSync(fp)) data = JSON.parse(fs.readFileSync(fp, 'utf8')) as FacetFile
    else if (process.env.VERCEL_URL) {
      const r = await fetch(`https://${process.env.VERCEL_URL}/ps/f/${rel}`, { cache: 'force-cache' })
      if (r.ok) data = (await r.json()) as FacetFile
    }
  } catch { data = null }
  c.set(rel, data)
  return data
}

/** URL slug for a facet value ("256 GB" -> "256-gb", "55–64\"" -> "55-64"). */
export function valueSlug(v: string): string {
  return v.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/["″”+~½]/g, m => (m === '+' ? '-plus' : m === '½' ? 'half' : '')).replace(/[^a-z0-9.]+/g, '-').replace(/^-+|-+$/g, '')
}

export type FacetValue = { slug: string; label: string }
export type IndexedFacet = {
  k: string; l: string
  /** metric (or unit-less) values */
  vals: FacetValue[]
  /** imperial values, only for unit-switchable facets */
  imp?: FacetValue[]
  unit?: Facet['unit']
}
export type FacetIndex = {
  facets: IndexedFacet[]
  /** facet key -> gid -> bitmask of stated metric values */
  byGid: Map<string, Map<number, number>>
  /** facet key -> gid -> bitmask of imperial buckets */
  byGidImp: Map<string, Map<number, number>>
}

function slugList(vals: string[], prefix = ''): FacetValue[] {
  const slugs: string[] = []
  return vals.map(v => {
    let s = prefix + valueSlug(v); let i = 2; const base = s
    while (slugs.includes(s)) s = `${base}-${i++}`
    slugs.push(s)
    return { slug: s, label: v }
  })
}

export function indexFacets(file: FacetFile | null): FacetIndex | null {
  if (!file || !file.f?.length) return null
  const facets: IndexedFacet[] = []
  const byGid = new Map<string, Map<number, number>>()
  const byGidImp = new Map<string, Map<number, number>>()
  for (const f of file.f) {
    const vals = slugList(f.vals)
    const m = new Map<number, number>()
    f.g.forEach((g, i) => {
      const mask = f.m ? f.m[i] : (f.c && f.c[i] >= 0 ? 1 << f.c[i] : 0)
      if (mask) m.set(g, mask)
    })
    const ent: IndexedFacet = { k: f.k, l: f.l, vals }
    if (f.unit && f.imp && f.imp.vals?.length) {
      ent.unit = f.unit
      ent.imp = slugList(f.imp.vals, 'i-')
      const mi = new Map<number, number>()
      f.g.forEach((g, i) => {
        const ci = f.imp!.ci[i]
        let mask = 0
        for (const x of Array.isArray(ci) ? ci : [ci]) if (typeof x === 'number' && x >= 0) mask |= 1 << x
        if (mask) mi.set(g, mask)
      })
      byGidImp.set(f.k, mi)
    }
    facets.push(ent)
    byGid.set(f.k, m)
  }
  return { facets, byGid, byGidImp }
}

const IMPERIAL_GEO = new Set(['US', 'LR', 'MM'])
export const UNITS_COOKIE = 'bls_units'

/** Unit system: remembered choice (cookie) wins; otherwise imperial for US/LR/MM by request country, else metric. */
export function resolveUnits(cookieVal: string | undefined, geo: string | undefined): UnitSys {
  const c = (cookieVal || '').toLowerCase()
  if (c === 'imperial' || c === 'metric') return c
  return IMPERIAL_GEO.has((geo || '').toUpperCase()) ? 'imperial' : 'metric'
}
