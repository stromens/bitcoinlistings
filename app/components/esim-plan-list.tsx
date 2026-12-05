'use client'

import { useMemo, useState } from 'react'
import Link from 'next/link'
import { PaymentBadge } from '@/components/payment-badge'
import { PriceTag } from '@/components/price-tag'
import { ShopIcon } from '@/components/shop-icon'
import { useI18n } from '@/components/i18n-provider'
import { useRates } from '@/lib/rates'
import { fiatToUsd, parseAmount } from '@/lib/money'
import { shopPath } from '@/lib/shop-slug'
import { outboundRel } from '@/lib/affiliates'
import { sortEsimPlans, type EsimPlan, type EsimSort } from '@/lib/esim-plan'

function dataLabel(p: EsimPlan, t: (k: 'esimDataUnlimited' | 'esimDataGb' | 'esimDataMb', v?: { n: string }) => string) {
  if (p.dataGb == null) return ''
  if (p.dataGb < 0) return t('esimDataUnlimited')
  if (p.dataGb < 1) return t('esimDataMb', { n: String(Math.round(p.dataGb * 1024)) })
  const n = Number.isInteger(p.dataGb) ? String(p.dataGb) : String(p.dataGb)
  return t('esimDataGb', { n })
}

function daysLabel(p: EsimPlan, t: (k: 'esimValidityDay' | 'esimValidityDays', v?: { n: string }) => string) {
  if (p.validityDays == null) return ''
  if (p.validityDays === 1) return t('esimValidityDay')
  return t('esimValidityDays', { n: String(p.validityDays) })
}

export function EsimPlanList({ plans }: { plans: EsimPlan[] }) {
  const { t } = useI18n()
  const rates = useRates()
  const [sort, setSort] = useState<EsimSort>('price')
  const usdOf = (price: string, currency: string) => {
    const amount = parseAmount(price)
    if (amount == null || !currency) return null
    if (!rates) return currency.toUpperCase() === 'USD' ? amount : null
    return fiatToUsd(amount, currency, rates.rates)
  }
  const rows = useMemo(() => sortEsimPlans(plans, sort, usdOf), [plans, sort, rates])
  const btn = (id: EsimSort, label: string) => (
    <button
      type="button"
      onClick={() => setSort(id)}
      className={`rounded-full border px-3 py-1 text-sm font-medium transition ${
        sort === id ? 'border-foreground bg-foreground text-background' : 'border-border bg-card hover:border-primary/40'
      }`}
    >
      {label}
    </button>
  )
  return (
    <div>
      <div className="flex flex-wrap gap-2">
        {btn('price', t('esimSortPrice'))}
        {btn('data', t('esimSortData'))}
        {btn('validity', t('esimSortValidity'))}
      </div>
      <ul className="mt-4 divide-y divide-border overflow-hidden rounded-2xl border border-border bg-card">
        {rows.map(p => {
          const data = dataLabel(p, t as never)
          const days = daysLabel(p, t as never)
          return (
            <li key={p.shop.id + ':' + p.id} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:gap-4">
              <div className="min-w-0 flex-1">
                {p.url ? (
                  <a href={p.url} target="_blank" rel={outboundRel(p.shop.id, p.url, 'product')} className="font-medium hover:text-primary">
                    {p.title}
                  </a>
                ) : (
                  <span className="font-medium">{p.title}</span>
                )}
                <div className="mt-1 flex flex-wrap items-center gap-1.5">
                  {data && (
                    <span className="inline-flex rounded-full bg-[#F5B000] px-2 py-0.5 text-[11px] font-semibold tracking-wide text-[#111111]">
                      {data}
                    </span>
                  )}
                  {days && (
                    <span className="inline-flex rounded-full bg-[#1E3A8A] px-2 py-0.5 text-[11px] font-semibold tracking-wide text-white">
                      {days}
                    </span>
                  )}
                  <PaymentBadge status={p.shop.vetStatus} />
                </div>
              </div>
              <div className="flex shrink-0 flex-col items-start gap-1 sm:items-end">
                <PriceTag price={p.price} currency={p.currency} priceCheckedAt={p.priceCheckedAt} live soldOut={p.stock === 'out'} />
                <Link href={shopPath(p.shop.id)} className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
                  <ShopIcon fav={p.shop.fav} lightning={p.shop.vetStatus === 'PASS_LN' || p.shop.vetStatus === 'PASS_BOTH'} size={14} />
                  <span className="truncate">{p.shop.name}</span>
                </Link>
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
