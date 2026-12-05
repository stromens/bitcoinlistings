import type { PublicProduct } from '@/lib/products'

export type EsimPlan = PublicProduct & {
  dataGb: number | null
  validityDays: number | null
  id: number
}

export type EsimSort = 'price' | 'data' | 'validity'

export function sortEsimPlans(plans: EsimPlan[], sort: EsimSort, usdOf?: (price: string, currency: string) => number | null): EsimPlan[] {
  const copy = plans.slice()
  const usd = (p: EsimPlan) => (usdOf ? usdOf(p.price, p.currency) : Number(String(p.price).replace(',', '.'))) || Infinity
  copy.sort((a, b) => {
    if (sort === 'data') {
      const da = a.dataGb == null ? -Infinity : a.dataGb < 0 ? Infinity : a.dataGb
      const db = b.dataGb == null ? -Infinity : b.dataGb < 0 ? Infinity : b.dataGb
      return db - da || usd(a) - usd(b)
    }
    if (sort === 'validity') {
      const va = a.validityDays ?? -1
      const vb = b.validityDays ?? -1
      return vb - va || usd(a) - usd(b)
    }
    return usd(a) - usd(b)
  })
  return copy
}
