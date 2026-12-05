// One label per kind of thing. Old ?category= values keep working: they map to the current label.
const ALIASES: Record<string, string> = {
  electronics: 'Tech',
  'jewelry & gold': 'Jewelry',
  jewellery: 'Jewelry',
  'fashion & accessories': 'Apparel',
  'fashion & apparel': 'Apparel',
}

/** 'all' / '' stay 'all'; legacy and mis-cased values map to the current category label. */
export function canonCategoryParam(category?: string | null): string {
  const c = (category || '').trim()
  if (!c || c.toLowerCase() === 'all') return 'all'
  return ALIASES[c.toLowerCase()] || c
}
