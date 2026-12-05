/** Server-side BTC/fiat rates used by product cards and the public API. */

export type PriceRates = {
  usd: number
  rates: Record<string, number>
  fetchedAt: string
  source: string
}

/** Every fiat currency that appears on a priced product in the catalog, plus BTC. */
const NEEDED = [
  'USD', 'EUR', 'GBP', 'ZAR', 'CZK', 'CHF', 'CAD', 'AUD', 'NZD', 'BRL', 'CLP',
  'MGA', 'SEK', 'NOK', 'KES', 'MAD', 'COP', 'GEL', 'PLN', 'JPY', 'IDR', 'ILS',
  'PHP', 'MXN', 'DKK', 'PYG', 'MYR', 'BTC',
]

function num(v: unknown): number | null {
  const n = Number(v)
  return Number.isFinite(n) && n > 0 ? n : null
}

/** Same sources and fallbacks as /api/price, so sats and USD match the product cards. */
// In-process memo: a warm instance answers from memory and refreshes in the background after 60 s,
// so a search never waits on mempool/coingecko/er-api except on a cold start (or when >10 min old).
const RATES_FRESH_MS = 60_000, RATES_MAX_MS = 600_000
const gr = globalThis as unknown as { __rates?: { at: number; v: PriceRates | null }; __ratesP?: Promise<PriceRates | null> }
export async function fetchPriceRates(): Promise<PriceRates | null> {
  const now = Date.now(), c = gr.__rates
  const refresh = () => {
    if (!gr.__ratesP) gr.__ratesP = fetchPriceRatesUncached()
      .then(v => { if (v || !gr.__rates?.v) gr.__rates = { at: Date.now(), v }; return v })
      .finally(() => { gr.__ratesP = undefined })
    return gr.__ratesP
  }
  if (c && c.v && now - c.at < RATES_MAX_MS) {
    if (now - c.at > RATES_FRESH_MS) refresh().catch(() => {})
    return c.v
  }
  return refresh()
}

async function fetchPriceRatesUncached(): Promise<PriceRates | null> {
  const rates: Record<string, number> = {}
  let usd = 0
  let source = ''

  try {
    const r = await fetch('https://mempool.space/api/v1/prices', { next: { revalidate: 60 } })
    if (r.ok) {
      const j = await r.json()
      for (const [k, v] of Object.entries(j)) {
        if (k === 'TIME' || k === 'time') continue
        const n = num(v)
        if (n) rates[k.toUpperCase()] = n
      }
      usd = rates.USD || 0
      source = 'mempool.space'
    }
  } catch { /* fall through */ }

  const missing = NEEDED.filter(c => c !== 'BTC' && !rates[c])
  if (missing.length) {
    try {
      const vs = Array.from(new Set(['usd', ...NEEDED.filter(c => c !== 'BTC').map(c => c.toLowerCase())])).join(',')
      const r = await fetch(`https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=${vs}`, { next: { revalidate: 60 } })
      if (r.ok) {
        const j = await r.json()
        const btc = j?.bitcoin || {}
        for (const [k, v] of Object.entries(btc)) {
          const n = num(v)
          if (n && !rates[k.toUpperCase()]) rates[k.toUpperCase()] = n
        }
        if (!usd) usd = rates.USD || 0
        source = source ? source + '+coingecko' : 'coingecko'
      }
    } catch { /* fall through */ }
  }

  const still = NEEDED.filter(c => c !== 'BTC' && !rates[c])
  if (still.length && usd) {
    try {
      const r = await fetch('https://open.er-api.com/v6/latest/USD', { next: { revalidate: 300 } })
      if (r.ok) {
        const j = await r.json()
        const fx = j?.rates || {}
        for (const c of still) {
          const perUsd = num(fx[c])
          if (perUsd) rates[c] = usd * perUsd
        }
        source = source ? source + '+er-api' : 'er-api'
      }
    } catch { /* ignore */ }
  }

  if (!usd) usd = rates.USD || 0
  if (!usd) return null
  rates.USD = usd
  rates.BTC = 1
  return { usd, rates, fetchedAt: new Date().toISOString(), source }
}
