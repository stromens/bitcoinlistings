/**
 * Pure helpers for the no-query /search "relevance" mix and query diversification.
 * Zero AI tokens. Keep this file free of fs / Next imports so it can be unit-tested.
 */

export function browseHourSeed(now = Date.now()): number {
  return Math.floor(now / 3_600_000)
}

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6D2B79F5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** Rotate a precomputed interleaved list. Quality prefix stays first so junk/sold-out stay at the back. */
export function rotateBrowseIds(ids: number[], seed: number, qualityCount?: number): number[] {
  const rand = mulberry32(seed >>> 0)
  const qn = qualityCount && qualityCount > 0 && qualityCount < ids.length ? qualityCount : ids.length
  const quality = ids.slice(0, qn)
  const rest = ids.slice(qn)
  const off = quality.length ? Math.floor(rand() * quality.length) : 0
  const q2 = off ? quality.slice(off).concat(quality.slice(0, off)) : quality
  const off2 = rest.length ? Math.floor(rand() * rest.length) : 0
  const r2 = off2 ? rest.slice(off2).concat(rest.slice(0, off2)) : rest
  return q2.concat(r2)
}

/**
 * Greedy re-order so one shop cannot flood a screen.
 * At most 2 items per shop in the first 40, 4 in the first 80, then anything.
 */
export function diversifyIds<T extends { shop: number }>(sorted: T[]): T[] {
  const out: T[] = []
  let rest = sorted.slice()
  while (rest.length) {
    const pos = out.length
    const cap = pos < 40 ? 2 : pos < 80 ? 4 : Infinity
    const count = new Map<number, number>()
    for (const p of out) count.set(p.shop, (count.get(p.shop) || 0) + 1)
    let k = rest.findIndex(p => (count.get(p.shop) || 0) < cap)
    if (k < 0) {
      // Not enough other shops to fill the screen: spread the remainder
      // instead of letting the current top shop take every leftover slot.
      let best = 0
      let bestN = Infinity
      for (let i = 0; i < rest.length; i++) {
        const n = count.get(rest[i].shop) || 0
        if (n < bestN) { bestN = n; best = i }
      }
      k = best
    }
    out.push(rest[k])
    rest = rest.slice(0, k).concat(rest.slice(k + 1))
  }
  return out
}

export type ShopRange = { id: string; start: number; count: number; catn?: number }

/** Binary search the shop that owns a global product id (shops are contiguous id ranges). */
export function shopIndexForId(id: number, shops: { start: number; count: number }[]): number {
  let lo = 0
  let hi = shops.length - 1
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    const s = shops[mid]
    if (id < s.start) hi = mid - 1
    else if (id >= s.start + s.count) lo = mid + 1
    else return mid
  }
  return -1
}

/**
 * Fallback when browse.json is missing: round-robin 1 product per allowed shop,
 * rotating each shop's catalog with the seed. No quality ranking (needs records).
 */
export function interleaveShopRanges(shops: ShopRange[], allowed: Set<string>, seed: number): number[] {
  const rand = mulberry32(seed >>> 0)
  const list = shops.filter(s => allowed.has(s.id) && s.count > (s.catn || 0))
  for (let i = list.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1))
    const tmp = list[i]
    list[i] = list[j]
    list[j] = tmp
  }
  const queues: number[][] = []
  for (const s of list) {
    const start = s.start + (s.catn || 0)
    const end = s.start + s.count
    const ids: number[] = []
    for (let id = start; id < end; id++) ids.push(id)
    if (!ids.length) continue
    const off = Math.floor(rand() * ids.length)
    queues.push(off ? ids.slice(off).concat(ids.slice(0, off)) : ids)
  }
  const out: number[] = []
  let more = true
  while (more) {
    more = false
    for (const q of queues) {
      if (q.length) {
        out.push(q.shift() as number)
        if (q.length) more = true
      }
    }
  }
  return out
}
