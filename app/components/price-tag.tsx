'use client'

import { formatPrice, formatDateLabel, fiatToSats, fiatToUsd, formatUsdApprox, formatSats, parseAmount, isSatCurrency } from '@/lib/money'
import { useRates } from '@/lib/rates'
import { useI18n } from '@/components/i18n-provider'

export function PriceTag({
  price,
  currency,
  priceCheckedAt,
  soldOut,
  live,
  className = '',
}: {
  price?: string
  currency?: string
  priceCheckedAt?: string
  soldOut?: boolean
  live?: boolean
  className?: string
}) {
  const rates = useRates()
  const { t, locale } = useI18n()
  const cur = (currency || '').trim().toUpperCase()
  const label = formatPrice(price || '', cur)
  const dateLabel = formatDateLabel(priceCheckedAt, locale)
  const asOf = dateLabel ? t('priceAsOf', { date: dateLabel }) : ''
  if (!label && !soldOut) return null
  const amount = parseAmount(price || '')
  const sats = amount != null && cur && rates
    ? fiatToSats(amount, cur, rates.rates)
    : null
  const usd = amount != null && cur && rates && cur !== 'USD'
    ? fiatToUsd(amount, cur, rates.rates)
    : null
  const usdLabel = usd != null ? formatUsdApprox(usd) : ''
  const satsLabel = sats != null && !isSatCurrency(cur) ? formatSats(sats) : ''
  // Each conversion is its own non-breaking chunk with the separator inside it, so a
  // line can only break *before* " · ", never leave a dangling dot or a lone "sats".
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
      {live && !soldOut && (
        <span className="block text-[11px] text-muted-foreground/80">{t('livePrice')}</span>
      )}
      {!live && asOf && (
        <span className="block text-[11px] text-muted-foreground/80">{asOf}</span>
      )}
    </span>
  )
}
