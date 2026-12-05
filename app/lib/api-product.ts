import { parseAmount, fiatToSats, fiatToUsd } from '@/lib/money'
import type { SearchDoc } from '@/lib/search/engine'
import { getVet, paymentLabel } from '@/lib/vet'

/** Price and stock fields added to public product objects. Never invents a price or stock state. */
export type ApiProductMoney = {
  price: number | null
  currency: string | null
  sats: number | null
  approxUsd: number | null
  inStock: boolean | null
  priceAsOf: string | null
}

/** true/false only when the shop itself states in or out; null when unknown (including pre-order). Never guessed. */
export function stockToInStock(stock?: string | null): boolean | null {
  if (stock === 'in') return true
  if (stock === 'out') return false
  return null
}

/** Keep the catalog's ISO timestamp when it parses; otherwise null. */
export function priceAsOfIso(iso?: string | null): string | null {
  if (!iso) return null
  const raw = String(iso).trim()
  if (!raw) return null
  const d = /^\d{4}-\d{2}-\d{2}$/.test(raw)
    ? new Date(`${raw}T12:00:00Z`)
    : new Date(raw)
  return Number.isNaN(d.getTime()) ? null : raw
}

export function paymentMethod(vetStatus?: string | null): 'lightning' | 'onchain' | 'both' | null {
  return paymentLabel(vetStatus)
}

export function paymentForDoc(d: { id: string }): 'lightning' | 'onchain' | 'both' | null {
  return paymentMethod(getVet(d.id)?.status || null)
}

/** Convert a shop-stated price with the same helpers the product cards use. */
export function apiProductMoney(
  price?: string | null,
  currency?: string | null,
  stock?: string | null,
  priceCheckedAt?: string | null,
  rates?: Record<string, number> | null,
): ApiProductMoney {
  const cur = (currency || '').trim().toUpperCase() || null
  const amount = parseAmount(price || '')
  const inStock = stockToInStock(stock)
  const priceAsOf = priceAsOfIso(priceCheckedAt)
  if (amount == null || !cur || !rates) {
    return { price: amount, currency: cur, sats: null, approxUsd: null, inStock, priceAsOf }
  }
  const sats = fiatToSats(amount, cur, rates)
  const usd = fiatToUsd(amount, cur, rates)
  return {
    price: amount,
    currency: cur,
    sats,
    approxUsd: usd == null ? null : Math.round(usd * 100) / 100,
    inStock,
    priceAsOf,
  }
}

export function catalogMoneyAt(d: SearchDoc, index: number): { price: string; currency: string; stock: string } {
  return {
    price: (d.catPrice && d.catPrice[index]) || '',
    currency: (d.catCur && d.catCur[index]) || '',
    stock: (d.catStock && d.catStock[index]) || '',
  }
}
