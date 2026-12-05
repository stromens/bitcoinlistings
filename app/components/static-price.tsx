import { formatPrice, fiatToSats, fiatToUsd, formatUsdApprox, formatSats, parseAmount, isSatCurrency } from '@/lib/money'

/** Fiat price (and sats/USD when rates are provided). No client JS, no "as of" line. */
export function StaticPrice({
  price,
  currency,
  rates,
  soldOut,
  className = '',
}: {
  price?: string
  currency?: string
  rates?: Record<string, number> | null
  soldOut?: boolean
  className?: string
}) {
  const cur = (currency || '').trim().toUpperCase()
  const label = formatPrice(price || '', cur)
  if (!label && !soldOut) return null
  const amount = parseAmount(price || '')
  const sats = amount != null && cur && rates ? fiatToSats(amount, cur, rates) : null
  const usd = amount != null && cur && rates && cur !== 'USD' ? fiatToUsd(amount, cur, rates) : null
  const usdLabel = usd != null ? formatUsdApprox(usd) : ''
  const satsLabel = sats != null && !isSatCurrency(cur) ? formatSats(sats) : ''
  const extras = [usdLabel ? `≈\u00a0${usdLabel}` : '', satsLabel.replace(/ /g, '\u00a0')].filter(Boolean)
  return (
    <span className={className}>
      {label && (
        <span className={`font-semibold tabular-nums whitespace-nowrap ${soldOut ? 'line-through text-muted-foreground' : ''}`}>{label}</span>
      )}
      {extras.map((x, i) => (
        <span key={i} className="text-xs text-muted-foreground tabular-nums">
          {(label || i > 0) ? ' ' : ''}<span className="whitespace-nowrap">{(label || i > 0) ? '·\u00a0' : ''}{x}</span>
        </span>
      ))}
    </span>
  )
}
