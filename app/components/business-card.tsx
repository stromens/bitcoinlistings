'use client'

import Link from 'next/link'
import { ShopIcon } from '@/components/shop-icon'
import { PaymentBadge } from '@/components/payment-badge'
import { ExternalLink, Globe } from 'lucide-react'
import { isWorldwide } from '@/lib/country-mapping'
import { canonicalCategory } from '@/lib/vet'
import { useI18n } from '@/components/i18n-provider'
import { shopPath } from '@/lib/shop-slug'
import { outboundRel, shopVisitUrl } from '@/lib/affiliates'

export interface DirectoryBusiness {
  id: string
  name: string
  lightningAccepted: boolean
  fav?: string
  website?: string | null
  description?: string | null
  category?: string | null
  categoryLabel?: string
  sells?: string
  tags?: string[]
  siteStatus?: string
  vetStatus?: string | null
  checkedAt?: string | null
  match?: { score: number; matched: string[]; reasons: string[]; products?: { title: string; url: string; img?: string }[] }
  country: {
    id: string
    name: string
    code: string
    flagUrl: string
  } | null
}

function Place({ country }: { country: DirectoryBusiness['country'] }) {
  const { t } = useI18n()
  if (!country) return null
  if (isWorldwide(country.name)) {
    return (
      <span className="inline-flex items-center gap-1 text-muted-foreground">
        <Globe className="h-3.5 w-3.5" />
        {t('shipsWorldwide')}
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-muted-foreground min-w-0">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={country.flagUrl} alt="" className="h-3.5 w-3.5 rounded-[2px] object-cover" />
      <span className="truncate">{country.name}</span>
    </span>
  )
}

export function BusinessCard({ business }: { business: DirectoryBusiness }) {
  const blurb = (business.sells || business.description || '').trim()
  const { t } = useI18n()
  const category = business.categoryLabel || (business.category ? canonicalCategory(business.category) : '')

  return (
    <article className="group relative flex flex-col rounded-2xl border border-border bg-card p-4 shadow-sm transition hover:border-primary/40 hover:shadow-md">
      <div className="flex items-start gap-3">
        <Link href={shopPath(business.id)} aria-label={business.name.trim()} tabIndex={-1} className="flex-shrink-0 rounded-xl overflow-hidden bg-muted">
          <ShopIcon fav={business.fav} lightning={business.vetStatus === 'PASS_LN'} size={44} className="rounded-xl" />
        </Link>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <Link href={shopPath(business.id)} className="min-w-0">
              <h3 className="font-semibold leading-snug tracking-tight text-foreground group-hover:text-primary line-clamp-2">
                {business.name}
              </h3>
            </Link>
            <PaymentBadge status={business.vetStatus} className="flex-shrink-0 mt-0.5" />
          </div>
          <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
            {category && <span className="text-foreground/70">{category}</span>}
            {category && business.country && <span className="text-border">·</span>}
            <Place country={business.country} />
          </p>
        </div>
      </div>

      {blurb && (
        <p className="mt-3 text-sm text-muted-foreground line-clamp-2 leading-relaxed">{blurb}</p>
      )}

      {business.match?.matched && business.match.matched.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">
          {business.match.matched.slice(0, 4).map(m => (
            <span key={m} className="text-[11px] px-1.5 py-0.5 rounded-md bg-amber-50 text-amber-900 dark:bg-amber-400/10 dark:text-amber-200">
              {m.length > 40 ? m.slice(0, 38) + '…' : m}
            </span>
          ))}
        </div>
      )}

      <div className="mt-auto pt-3 flex items-center justify-between gap-3">
        <Link href={shopPath(business.id)} className="text-sm font-medium text-foreground/80 hover:text-primary">
          {t('viewListing')}
        </Link>
        {business.website && (
          <a
            href={shopVisitUrl(business) || business.website}
            target="_blank"
            rel={outboundRel(business.id, business.website, 'shop')}
            className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
          >
            {t('visitShop')}
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>
    </article>
  )
}
