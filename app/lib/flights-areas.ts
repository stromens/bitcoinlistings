import raw from '@/data/flights_area_origins.json'
import { IATA_RE } from '@/lib/flights'

export const AREA_RE = /^\*([A-Z]{2}(?:-[A-Z]{2})?)$/

export type AreaOrigin = {
  kind: 'country' | 'state'
  cc: string
  name: string
  aliases: string[]
  origins: string[]
}

const AREAS = (raw as { areas: Record<string, AreaOrigin> }).areas

export function areaKey(code: string): string | null {
  const m = AREA_RE.exec((code || '').toUpperCase())
  return m ? m[1] : null
}

export function isAreaCode(code: string): boolean {
  return !!areaKey(code)
}

export function originsOf(from: string): string[] {
  const k = areaKey(from)
  if (k) return (AREAS[k]?.origins || []).map(c => c.toUpperCase()).filter(c => IATA_RE.test(c))
  const f = (from || '').toUpperCase()
  return IATA_RE.test(f) ? [f] : []
}

export function areaOf(code: string): AreaOrigin | undefined {
  const k = areaKey(code)
  return k ? AREAS[k] : undefined
}

export function allAreas(): Array<AreaOrigin & { code: string }> {
  return Object.entries(AREAS).map(([k, v]) => ({ code: '*' + k, ...v }))
}
