'use client'

/**
 * Gift-card prices use the same shared helpers as product PriceTag
 * (@/lib/money + useRates): shop currency, approximate USD for non-USD
 * amounts, and sats. This component only adds min–max / denomination layout.
 */
import { formatPrice, fiatToSats, fiatToUsd, formatUsdApprox, formatSats, isSatCurrency } from '@/lib/money'
import { useRates } from '@/lib/rates'

export function GiftPrice({
  priceMin,
  priceMax,
  currency,
  denominations,
  className = '',
}: {
  priceMin?: number | null
  priceMax?: number | null
  currency?: string
  denominations?: number[]
  className?: string
}) {
  const rates = useRates()
  const cur = (currency || '').trim().toUpperCase()
  const dens = (denominations || []).filter(n => Number.isFinite(n))
  let lo = priceMin ?? null
  let hi = priceMax ?? null
  if (dens.length) {
    const dmin = Math.min(...dens)
    const dmax = Math.max(...dens)
    lo = lo == null ? dmin : Math.min(lo, dmin)
    hi = hi == null ? dmax : Math.max(hi, dmax)
  }
  if (lo == null && hi == null) return null

  const same = lo != null && hi != null && lo === hi
  const shopLabel = same || hi == null || lo == null
    ? formatPrice(String(lo ?? hi), cur)
    : `${formatPrice(String(lo), cur)} –\u00a0${formatPrice(String(hi), cur)}`

  const rateMap = rates?.rates
  const usdLo = lo != null && cur && rateMap && cur !== 'USD' ? fiatToUsd(lo, cur, rateMap) : null
  const usdHi = hi != null && cur && rateMap && cur !== 'USD' && hi !== lo ? fiatToUsd(hi, cur, rateMap) : null
  const usdLabel = usdLo != null
    ? (usdHi != null && Math.abs(usdHi - usdLo) > 0.5
      ? `≈ ${formatUsdApprox(usdLo)}–${formatUsdApprox(usdHi)}`
      : `≈ ${formatUsdApprox(usdLo)}`)
    : ''

  const satsLo = lo != null && cur && rateMap ? fiatToSats(lo, cur, rateMap) : null
  const satsHi = hi != null && cur && rateMap && hi !== lo ? fiatToSats(hi, cur, rateMap) : null
  const satsLabel = satsLo != null && !isSatCurrency(cur)
    ? (satsHi != null ? `${formatSats(satsLo).replace(' sats', '')}–${formatSats(satsHi)}` : formatSats(satsLo))
    : ''

  // Conversions: en-dash ranges, middle-dot separated, each a non-breaking chunk
  // ("≈ $4.90–$392 · 8,079–646,293 sats"); a wrap can only happen before " · ".
  const extras = [usdLabel, satsLabel].filter(Boolean).map(x => x.replace(/ /g, '\u00a0'))

  return (
    <span className={className}>
      <span className="font-semibold tabular-nums">{shopLabel}</span>
      {extras.length > 0 && (
        <span className="block text-xs text-muted-foreground tabular-nums">
          {extras.map((x, i) => (
            <span key={i}>{i > 0 ? ' ' : ''}<span className="whitespace-nowrap">{i > 0 ? '·\u00a0' : ''}{x}</span></span>
          ))}
        </span>
      )}
    </span>
  )
}
