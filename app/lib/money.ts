/** Format a shop-stated price. Never invents a currency or amount.
 *  A price with no currency, or an unrecognized code, is hidden (empty string).
 *  Symbols are used only when they are unique (€, $, £, ¥, …). Every other
 *  currency is shown with its ISO code after the amount, e.g. "6,946.26 PLN".
 *  narrowSymbol is avoided because AUD/CAD/SEK/CNY would otherwise look like
 *  "$…" or "kr…" or "¥…".
 */
const UNAMBIGUOUS_SYMBOL = new Set([
  'USD', 'EUR', 'GBP', 'JPY', 'INR', 'KRW', 'PHP', 'ILS', 'VND', 'GEL', 'BRL',
])

/** Shop-stated prices in satoshis (catalog code SAT, sometimes SATS). */
export function isSatCurrency(cur: string): boolean {
  const c = (cur || '').trim().toUpperCase()
  return c === 'SAT' || c === 'SATS'
}

function isRecognizedCurrency(cur: string): boolean {
  if (isSatCurrency(cur)) return true
  if (!cur || !/^[A-Z]{3}$/.test(cur)) return false
  try {
    new Intl.NumberFormat('en-US', { style: 'currency', currency: cur }).format(1)
    return true
  } catch {
    return false
  }
}

function amountWithIso(n: number, cur: string): string {
  const coded = new Intl.NumberFormat('en-US', {
    style: 'currency', currency: cur, currencyDisplay: 'code',
  }).format(n).replace(/\u00a0/g, ' ').trim()
  const prefix = new RegExp('^' + cur + '\\s+')
  const suffix = new RegExp('\\s+' + cur + '$')
  if (prefix.test(coded)) return `${coded.replace(prefix, '').trim()} ${cur}`
  if (suffix.test(coded)) return coded
  return `${coded} ${cur}`
}

export function formatPrice(price: string, currency?: string | null): string {
  const raw = (price || '').trim()
  if (!raw) return ''
  const n = Number(raw.replace(/,/g, ''))
  const cur = (currency || '').trim().toUpperCase()
  if (!cur || !Number.isFinite(n) || !isRecognizedCurrency(cur)) return ''
  if (isSatCurrency(cur)) return formatSats(n)
  if (UNAMBIGUOUS_SYMBOL.has(cur)) {
    try {
      return new Intl.NumberFormat('en-US', { style: 'currency', currency: cur, currencyDisplay: 'symbol' }).format(n)
    } catch {
      return amountWithIso(n, cur)
    }
  }
  try {
    return amountWithIso(n, cur)
  } catch {
    return ''
  }
}

/** mempool.space-style map of fiat units per 1 BTC. */
export function fiatToSats(amount: number, currency: string, rates: Record<string, number>): number | null {
  if (!Number.isFinite(amount) || amount < 0) return null
  const cur = (currency || 'USD').toUpperCase()
  if (isSatCurrency(cur)) return Math.round(amount)
  if (cur === 'BTC' || cur === 'XBT') return Math.round(amount * 100_000_000)
  const perBtc = rates[cur] ?? (cur === 'USD' ? rates.USD || rates.usd : undefined)
  if (!perBtc || !Number.isFinite(perBtc) || perBtc <= 0) return null
  return Math.round((amount / perBtc) * 100_000_000)
}

export function parseAmount(price: string): number | null {
  const raw = String(price || '').trim()
  if (!raw) return null
  const n = Number(raw.replace(/,/g, ''))
  return Number.isFinite(n) ? n : null
}

/** ISO 4217 price for Product/Offer JSON-LD. Null when the amount or currency is missing, unrecognized, or SATS. Never invented. */
export function isoSchemaPrice(price?: string | null, currency?: string | null): { price: string; priceCurrency: string } | null {
  const cur = (currency || '').trim().toUpperCase()
  if (!cur || isSatCurrency(cur) || !isRecognizedCurrency(cur)) return null
  const amount = parseAmount(price || '')
  if (amount == null || amount < 0) return null
  if (!formatPrice(String(price || ''), cur)) return null
  return { price: String(amount), priceCurrency: cur }
}

/** Date label in Europe/Stockholm, e.g. "25 Nov 2026". Empty if the stamp is missing or invalid. */
export function formatDateLabel(iso?: string | null, locale = 'en-GB'): string {
  if (!iso) return ''
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso.trim())
  const d = dateOnly
    ? new Date(Date.UTC(Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3]), 12))
    : new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  try {
    return new Intl.DateTimeFormat(locale, {
      day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Europe/Stockholm',
    }).format(d)
  } catch {
    return new Intl.DateTimeFormat('en-GB', {
      day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Europe/Stockholm',
    }).format(d)
  }
}

/** Subtle "Price as of 25 Nov 2026" in Europe/Stockholm. Empty if the stamp is missing or invalid. */
export function formatPriceAsOf(iso?: string | null): string {
  const label = formatDateLabel(iso)
  return label ? `Price as of ${label}` : ''
}

/** Convert an amount in `currency` to USD using BTC-quoted rates (units of currency per 1 BTC). */
export function fiatToUsd(amount: number, currency: string, rates: Record<string, number>): number | null {
  if (!Number.isFinite(amount) || amount < 0) return null
  const cur = (currency || '').toUpperCase()
  const usdPerBtc = rates.USD ?? rates.usd
  if (!usdPerBtc || !Number.isFinite(usdPerBtc) || usdPerBtc <= 0) return null
  if (cur === 'USD') return amount
  if (isSatCurrency(cur)) return (amount / 100_000_000) * usdPerBtc
  if (cur === 'BTC' || cur === 'XBT') return amount * usdPerBtc
  const perBtc = rates[cur]
  if (!perBtc || !Number.isFinite(perBtc) || perBtc <= 0) return null
  return amount * (usdPerBtc / perBtc)
}


/** Convert an amount from one fiat currency to another using BTC-quoted rates (units of currency per 1 BTC), the same source as product sats/USD. */
export function convertFiat(amount: number, from: string, to: string, rates?: Record<string, number> | null): number | null {
  if (!Number.isFinite(amount) || amount < 0) return null
  const src = (from || '').toUpperCase()
  const dst = (to || '').toUpperCase()
  if (!dst) return amount
  if (src === dst) return amount
  if (!rates) return null
  const usd = fiatToUsd(amount, src, rates)
  if (usd == null) return null
  if (dst === 'USD') return usd
  const perBtc = rates[dst]
  const usdPerBtc = rates.USD ?? rates.usd
  if (!perBtc || !usdPerBtc || !Number.isFinite(perBtc) || perBtc <= 0) return null
  return usd * (perBtc / usdPerBtc)
}

/** Compact approximate USD, e.g. "$27" or "$1.40". Empty if the amount is not usable. */
export function formatUsdApprox(usd: number): string {
  if (!Number.isFinite(usd) || usd < 0) return ''
  const n = usd >= 100 ? Math.round(usd) : usd >= 10 ? Math.round(usd) : Math.round(usd * 100) / 100
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency', currency: 'USD', currencyDisplay: 'narrowSymbol',
      maximumFractionDigits: n >= 10 ? 0 : 2, minimumFractionDigits: n >= 10 ? 0 : 2,
    }).format(n)
  } catch {
    return n >= 10 ? `$${n}` : `$${n.toFixed(2)}`
  }
}

export function formatSats(sats: number): string {
  if (!Number.isFinite(sats) || sats < 0) return ''
  return `${Math.round(sats).toLocaleString('en-US')} sats`
}
