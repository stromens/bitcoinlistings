'use client'

import { useI18n } from '@/components/i18n-provider'
import type { VetPass } from '@/lib/vet'

function BitcoinMark({ className = '' }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden="true" fill="currentColor">
      <path d="M17.06 10.37c.74-1.06.5-2.66-.8-3.35.6-1.42.14-2.36-.5-2.86l-.9 2.05c-.22-.08-.46-.16-.72-.22l.88-2.02c-.27-.05-.55-.08-.86-.08h-.02l-1.23 2.83c-.3-.05-.61-.08-.91-.08-.32 0-.64.03-.95.08L10.6 3.8c-.3.02-.59.06-.86.12l.9 2.06c-.3.08-.58.17-.85.28L8 4.2c-.66.55-1.1 1.5-.46 2.9-1.27.73-1.46 2.32-.7 3.37-1.1 1.5-.5 3.04 1.16 3.54l-.92 2.1c.28.08.58.13.88.16l.94-2.16c.3.06.6.1.91.1.3 0 .6-.03.89-.08l-.96 2.2c.3.04.6.06.91.06.24 0 .48-.02.72-.05l.94-2.17c2.18.16 3.86-.66 4.46-2.58.46-1.5-.2-2.4-1.1-2.82zm-2.3-2.4c.42.16 1.3.8.74 2.18-1.18-.28-2.2-.33-3.28-.2l.48-1.1c.66-.18 1.42-.12 2.06.12zM12.1 14.4c-.74.18-1.56.16-2.84-.12.4-1.46 1.36-1.9 2.7-2.22.2-.05 1.4-.3 2.2.16.92.52.3 1.94-2.06 2.18z" />
    </svg>
  )
}

/** Solid, high-contrast pills (WCAG AA ≥ 4.5:1) on light and dark backgrounds.
 *  Lightning: #111111 on #F5B000 (~10:1). On-chain: #FFFFFF on #1E3A8A (~10:1).
 *  Same colors in light and dark so contrast does not drop. */
function LnPill({ label, className = '' }: { label: string; className?: string }) {
  return (
    <span className={`inline-flex items-center rounded-full bg-[#F5B000] text-[#111111] px-2 py-0.5 text-[11px] font-semibold tracking-wide ${className}`}>
      {label}
    </span>
  )
}

function OnchainPill({ label, className = '' }: { label: string; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full bg-[#1E3A8A] text-white px-2 py-0.5 text-[11px] font-semibold tracking-wide ${className}`}>
      <BitcoinMark className="h-3 w-3" />
      {label}
    </span>
  )
}

export function PaymentBadge({ status, className = '' }: { status?: VetPass | string | null; className?: string }) {
  const { t } = useI18n()
  if (status === 'PASS_BOTH') {
    return (
      <span className={`inline-flex flex-wrap items-center gap-1 ${className}`}>
        <LnPill label={t('lightning')} />
        <OnchainPill label={t('onchain')} />
      </span>
    )
  }
  if (status === 'PASS_LN') return <LnPill label={t('lightning')} className={className} />
  if (status === 'PASS_ONCHAIN') return <OnchainPill label={t('onchain')} className={className} />
  return null
}
