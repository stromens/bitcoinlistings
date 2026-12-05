import destAlts from '@/data/flights_dest_alts.json'

const DATA = destAlts as { alts: Record<string, string[]>; canon: Record<string, string> }

/** Map an airport like UBN (new Ulaanbaatar) to the city code used in Explore and the dest test (ULN). */
export function destCanon(code: string): string {
  const c = (code || '').toUpperCase()
  return DATA.canon[c] || c
}

/** City code plus alternate airports to query on Travelpayouts (never invent prices; just look under every real code). */
export function destCodes(code: string): string[] {
  const c = destCanon(code)
  const out = [c, ...(DATA.alts[c] || [])]
  return out.filter((x, i, a) => /^[A-Z]{3}$/.test(x) && a.indexOf(x) === i)
}
