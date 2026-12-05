
// Business Categories - Centralized definition
export const BUSINESS_CATEGORIES = [
  'Adult',
  'App',
  'Apparel',
  'Art & Collectibles',
  'Charity',
  'E-commerce',
  'Education',
  'Food & Beverages',
  'Health',
  'Legal & Services',
  'Media',
  'Other',
  'Services',
  'Sustainability',
  'Tech',
  'Travel'
] as const

export type BusinessCategory = typeof BUSINESS_CATEGORIES[number]
