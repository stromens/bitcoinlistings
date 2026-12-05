import vetStatus from '@/data/vet-status.json'
import { BUSINESS_CATEGORIES } from '@/lib/constants'

export type VetPass = 'PASS_LN' | 'PASS_ONCHAIN' | 'PASS_BOTH'
export type PaymentFilter = 'all' | 'lightning' | 'onchain'
export type PaymentKind = 'lightning' | 'onchain'

export interface VetInfo {
  status: VetPass
  checked_at: string
}

const VET = vetStatus as Record<string, VetInfo>

export function getVet(id: string): VetInfo | undefined {
  return VET[id]
}

export function acceptsLightning(status?: string | null): boolean {
  return status === 'PASS_LN' || status === 'PASS_BOTH'
}

export function acceptsOnchain(status?: string | null): boolean {
  return status === 'PASS_ONCHAIN' || status === 'PASS_BOTH'
}

export function paymentMethods(status?: string | null): PaymentKind[] {
  const out: PaymentKind[] = []
  if (acceptsLightning(status)) out.push('lightning')
  if (acceptsOnchain(status)) out.push('onchain')
  return out
}

/** Single label for APIs: 'both' when the shop takes Lightning and on-chain. */
export function paymentLabel(status?: string | null): PaymentKind | 'both' | null {
  const m = paymentMethods(status)
  if (m.length === 2) return 'both'
  return m[0] || null
}

export function paymentOf(id: string): PaymentFilter | null {
  const m = paymentMethods(VET[id]?.status)
  if (m.length === 1) return m[0]
  // A shop that takes both is not a single-method filter value.
  return null
}

/** Turn API query values into a payment filter. `payment` wins over `lightning`. */
export function normalizePayment(payment?: string | null, lightning?: string | null): PaymentFilter | 'legacy-yes' | 'legacy-no' {
  const raw = (payment || '').trim().toLowerCase()
  if (raw === 'lightning' || raw === 'ln' || raw === 'pass_ln') return 'lightning'
  if (raw === 'onchain' || raw === 'on-chain' || raw === 'pass_onchain') return 'onchain'
  if (raw === 'all') return 'all'
  const l = (lightning || '').trim().toLowerCase()
  if (l === 'lightning' || l === 'ln' || l === 'pass_ln') return 'lightning'
  if (l === 'onchain' || l === 'on-chain' || l === 'pass_onchain') return 'onchain'
  if (l === 'yes') return 'legacy-yes'
  if (l === 'no') return 'legacy-no'
  return 'all'
}

export function formatVerifiedDate(raw?: string | null): string | null {
  if (!raw) return null
  const iso = raw.trim()
  // Date-only values should not shift a day when parsed as UTC midnight
  const dateOnly = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso)
  const d = dateOnly
    ? new Date(Date.UTC(Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3]), 12))
    : new Date(iso)
  if (isNaN(d.getTime())) return null
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'America/New_York' })
}


export function canonicalCategory(name?: string | null): string {
  const raw = (name || '').trim()
  if (!raw) return 'Other'
  const found = BUSINESS_CATEGORIES.find(c => c.toLowerCase() === raw.toLowerCase())
  return found || raw
}
