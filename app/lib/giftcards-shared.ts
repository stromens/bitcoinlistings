export type GiftIndexRow = {
  id: string
  brand: string
  brandKey: string
  category: string
  country: string
  countryCode: string
  image: string
  /** Alternate shop/CDN images, already ordered with likelier working URLs first. */
  images?: string[]
  shopCount: number
  currency: string
  priceMin: number | null
  priceMax: number | null
  payments: string[]
  seq: number
  /** 'in' | 'out' | 'preorder' when every/any offer has a shop signal; omitted when unknown. */
  stock?: 'in' | 'out' | 'preorder' | ''
}

export type GiftOffer = {
  shopId: string
  shopName: string
  shopUrl: string
  payment: string
  title: string
  productUrl: string
  currency: string
  denominations: number[]
  priceMin: number | null
  priceMax: number | null
  image: string
  /** Shop-exposed availability only; omitted when there is no signal. */
  stock?: 'in' | 'out' | 'preorder' | ''
}

export type GiftBrandDetail = {
  id: string
  brand: string
  category: string
  country: string
  countryCode: string
  offers: GiftOffer[]
}

export type GiftMeta = {
  generatedAt?: string
  generatedAtStockholm?: string
  categories: string[]
  cardCount: number
  brandCount: number
  uniqueBrands: number
  countsByCategory: Record<string, number>
  countries: { code: string; name: string; count: number }[]
  globalCodes: string[]
  regionalGroups: Record<string, string[]>
}

export type GiftPage = {
  items: GiftIndexRow[]
  total: number
  page: number
  limit: number
  hasMore: boolean
}

export const CATEGORY_I18N: Record<string, 'catShopping' | 'catFoodDining' | 'catGaming' | 'catEntertainment' | 'catTravel' | 'catMobileTopup' | 'catFashion' | 'catElectronics' | 'catHome' | 'catOther'> = {
  Shopping: 'catShopping',
  'Food & Dining': 'catFoodDining',
  Gaming: 'catGaming',
  'Entertainment & Streaming': 'catEntertainment',
  Travel: 'catTravel',
  'Mobile top-up': 'catMobileTopup',
  Fashion: 'catFashion',
  Electronics: 'catElectronics',
  Home: 'catHome',
  Other: 'catOther',
}
