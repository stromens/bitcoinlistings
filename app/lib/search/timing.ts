// Server-Timing header for the product search routes (stages measured in lib/search/product-store.ts).
const g = globalThis as unknown as { __blsWarm?: boolean }
export function serverTiming(stages: Record<string, number> | undefined, tStart: number, tSearch: number, tRates: number): string {
  const cold = !g.__blsWarm
  g.__blsWarm = true
  const parts = [`total;dur=${(performance.now() - tStart).toFixed(1)}`, `search;dur=${(tSearch - tStart).toFixed(1)}`, `rateswait;dur=${(tRates - tSearch).toFixed(1)}`]
  for (const [k, v] of Object.entries(stages || {})) parts.push(k === 'cand' ? `cand;desc="${v}"` : `${k};dur=${v.toFixed(1)}`)
  parts.push(`instance;desc="${cold ? 'cold' : 'warm'}"`)
  return parts.join(', ')
}
