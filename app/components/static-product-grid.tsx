import type { PublicProduct } from '@/lib/products'
import { ProductCardStatic, type CardLabels } from '@/components/product-card-static'

export function StaticProductGrid({
  products,
  labels,
  rates,
  eager = 0,
}: {
  products: PublicProduct[]
  labels: CardLabels
  rates?: Record<string, number> | null
  /** First N images load eagerly (shop grids). Home should pass 0. */
  eager?: number
}) {
  if (!products.length) return null
  return (
    <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4">
      {products.map((p, i) => (
        <ProductCardStatic
          key={(p.url || p.title) + i}
          p={p}
          labels={labels}
          rates={rates}
          eager={i < eager}
          priority={i === 0 && eager > 0}
        />
      ))}
    </div>
  )
}
