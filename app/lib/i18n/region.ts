// Region / country display names in the UI language via ICU (Intl.DisplayNames). No AI, no data file.
// Works on the server and in the browser. Non-ISO codes map to message keys.
import type { MessageKey, TVars } from './t'

const SPECIAL: Record<string, MessageKey> = {
  WW: 'shipsWorldwide',
  GCC: 'regionGcc',
  LEVANT: 'regionLevant',
  NAC: 'regionNorthAmerica',
  ROW: 'regionRestOfWorld',
  '': 'regionUnknown',
}

const cache = new Map<string, Intl.DisplayNames | null>()

export function regionName(
  locale: string,
  code: string | null | undefined,
  english: string,
  t?: (k: MessageKey, v?: TVars) => string,
): string {
  const c = (code || '').trim().toUpperCase()
  if (t && c in SPECIAL && (c !== '' || !english || english === 'Unknown')) return t(SPECIAL[c])
  if (locale === 'en' || locale === 'pcm' || !/^[A-Z]{2}$/.test(c)) return english
  if (!cache.has(locale)) {
    try { cache.set(locale, new Intl.DisplayNames([locale], { type: 'region' })) } catch { cache.set(locale, null) }
  }
  try {
    const n = cache.get(locale)?.of(c)
    return n && n.toUpperCase() !== c ? n : english
  } catch {
    return english
  }
}
