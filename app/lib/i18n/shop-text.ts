// Server-only: pre-translated per-shop text (sells, description, shipsTo) and category names.
// Data: app/data/shop-i18n/<locale>.json (imported via shop-i18n-data.ts), written ONE TIME by tools/shop_i18n.py (never by the pipeline).
// A shop text is shown translated only when the stored hash matches the current English text,
// so a changed or new shop falls back to English until the one-off translation step is re-run.
import { createHash } from 'crypto'
import { DEFAULT_LOCALE, type LocaleId } from './locales'
import { SHOP_I18N } from './shop-i18n-data'

type Pair = [string, string] // [sha1(english).slice(0,10), translation]
type ShopRow = { sells?: Pair; description?: Pair; shipsTo?: Pair }
type LocaleFile = {
  shops?: Record<string, ShopRow>
  shipsTo?: Record<string, string>
  categories?: Record<string, string>
}

const cache = new Map<string, LocaleFile>()

function load(locale: string): LocaleFile {
  if (cache.has(locale)) return cache.get(locale)!
  let data: LocaleFile = {}
  if (locale !== DEFAULT_LOCALE) data = (SHOP_I18N[locale] as LocaleFile) || {} // missing -> English
  cache.set(locale, data)
  return data
}

const hashCache = new Map<string, string>()
export function textHash(s: string): string {
  const k = s.trim()
  let h = hashCache.get(k)
  if (!h) {
    h = createHash('sha1').update(k, 'utf8').digest('hex').slice(0, 10)
    hashCache.set(k, h)
  }
  return h
}

function pick(pair: Pair | undefined, english: string): string {
  if (!english) return english
  if (pair && pair[0] === textHash(english) && pair[1]) return pair[1]
  return english
}

/** Translated shop field, or the English text when no current translation exists. */
export function shopText(locale: string, id: string, field: 'sells' | 'description' | 'shipsTo', english?: string | null): string {
  const en = (english || '').trim()
  if (!en || locale === DEFAULT_LOCALE) return english || ''
  const f = load(locale)
  if (field === 'shipsTo') {
    const row = f.shops?.[id]?.shipsTo
    if (row && row[0] === textHash(en)) return row[1]
    return f.shipsTo?.[en] || english || ''
  }
  return pick(f.shops?.[id]?.[field], en) || english || ''
}

/** Translated category / taxonomy label; English if missing. */
export function categoryLabel(locale: string, name?: string | null): string {
  const n = (name || '').trim()
  if (!n || locale === DEFAULT_LOCALE) return n
  return load(locale).categories?.[n] || n
}

const regionNames = new Map<string, Intl.DisplayNames | null>()
/** Country name in the UI language via ICU (no AI, no data file). */
export function countryLabel(locale: string, code?: string | null, english?: string | null): string {
  const en = english || ''
  if (!code || locale === DEFAULT_LOCALE || !/^[A-Za-z]{2}$/.test(code)) return en
  if (code.toUpperCase() === 'WW') return load(locale).shipsTo?.['Worldwide'] || en
  const loc = locale === 'pcm' ? 'en' : locale
  if (!regionNames.has(loc)) {
    try { regionNames.set(loc, new Intl.DisplayNames([loc], { type: 'region' })) } catch { regionNames.set(loc, null) }
  }
  const dn = regionNames.get(loc)
  try {
    const v = dn?.of(code.toUpperCase())
    return v && v.toUpperCase() !== code.toUpperCase() ? v : en
  } catch {
    return en
  }
}

type Biz = {
  id: string
  sells?: string
  description?: string | null
  shipsTo?: string
  category?: string | null
  country?: { id: string; name: string; code: string; flagUrl: string } | null
  [k: string]: any
}

/** Localize a public business row (server side) before it goes to a page or a client component. */
export function localizeBusiness<T extends Biz>(b: T, locale: LocaleId | string): T & { categoryLabel?: string } {
  if (locale === DEFAULT_LOCALE) return b
  return {
    ...b,
    sells: b.sells ? shopText(locale, b.id, 'sells', b.sells) : b.sells,
    description: b.description ? shopText(locale, b.id, 'description', b.description) : b.description,
    shipsTo: b.shipsTo ? shopText(locale, b.id, 'shipsTo', b.shipsTo) : b.shipsTo,
    categoryLabel: b.category ? categoryLabel(locale, b.category) : undefined,
    country: b.country ? { ...b.country, name: countryLabel(locale, b.country.code, b.country.name) } : b.country,
  }
}
