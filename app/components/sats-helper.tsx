'use client'

import { useEffect, useState } from 'react'
import { useI18n } from '@/components/i18n-provider'

type Rates = { usd: number; fetchedAt: string }

export function SatsHelper({ compact = false }: { compact?: boolean }) {
  const { t, locale } = useI18n()
  const nf = (n: number) => n.toLocaleString(locale === 'pcm' ? 'en' : locale)
  const [rates, setRates] = useState<Rates | null>(null)
  const [err, setErr] = useState(false)
  const [usd, setUsd] = useState('20')

  useEffect(() => {
    let alive = true
    fetch('/api/price')
      .then(r => r.json())
      .then(j => { if (alive && j.usd) setRates({ usd: j.usd, fetchedAt: j.fetchedAt }) })
      .catch(() => { if (alive) setErr(true) })
    return () => { alive = false }
  }, [])

  const amount = Number(usd.replace(/,/g, ''))
  const sats = rates && Number.isFinite(amount) && amount >= 0
    ? Math.round((amount / rates.usd) * 100_000_000)
    : null

  return (
    <div className={compact ? '' : 'rounded-2xl border border-border bg-card p-4'}>
      {!compact && <p className="text-sm font-medium mb-2">{t('satsHelperTitle')}</p>}
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="block text-muted-foreground mb-1">{t('usDollars')}</span>
          <input
            inputMode="decimal"
            value={usd}
            onChange={e => setUsd(e.target.value)}
            className="h-10 w-28 rounded-xl border border-input bg-background px-3 text-sm"
          />
        </label>
        <div className="text-sm pb-2">
          {err && <span className="text-muted-foreground">{t('priceUnavailable')}</span>}
          {!err && !rates && <span className="text-muted-foreground">{t('loadingPrice')}</span>}
          {sats != null && (
            <span>
              <span className="font-semibold tabular-nums">{nf(sats)}</span> sats
              <span className="block text-xs text-muted-foreground">{t('atBtcPrice', { price: '$' + nf(rates!.usd) })}</span>
            </span>
          )}
        </div>
      </div>
    </div>
  )
}
