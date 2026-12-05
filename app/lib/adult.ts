/**
 * Adult default-feed filter (the maintainer, 2026-11-30): adult shops and products stay listed and reachable
 * (shop pages, product links, the Adult category, adult-intent searches) but are left out of the
 * homepage, default browse, Recently added, shop lists and generic searches.
 * Flags come from the index build (tools/write_product_search.py): doc.adult / meta shop.adult and the
 * 'adult' product node. Zero AI at runtime.
 */
export const ADULT_INTENT_RE = /(^|[^\p{L}\p{N}])(adult|adults|18\+|nsfw|xxx|porn\w*|sex|sexual|sexy|sex ?toys?|sextoys?|sexspielzeug\w*|sex ?dolls?|love ?dolls?|erotic\w*|erotik\w*|erotisch\w*|eroti[cs]mo|lingerie|dessous|lencer[ií]a|bdsm|bondage|fetish\w*|kink\w*|vibrators?|vibrador\w*|vibromasseur\w*|vibratore|dildos?|godemich\w*|butt ?plugs?|anal|masturbat\w*|fleshlight|cock ?rings?|penis|strap-?on|condoms?|kondom\w*|preservativ\w*|lube|lubricants?|gleitgel|intimate|escorts?|onlyfans|kama ?sutra|sissy|feminization|g-spot|clitoral)(?=$|[^\p{L}\p{N}])/iu

export function adultIntent(q?: string | null): boolean {
  return !!q && ADULT_INTENT_RE.test(q)
}

export function isAdultCategory(category?: string | null): boolean {
  return (category || '').trim().toLowerCase() === 'adult'
}

export function isAdultDoc(d: { adult?: number | boolean; category?: string | null }): boolean {
  return !!d.adult || isAdultCategory(d.category)
}

/** True when adult shops/products may be shown: an adult-intent query or the Adult category. */
export function adultAllowed(q?: string | null, category?: string | null): boolean {
  return isAdultCategory(category) || adultIntent(q)
}
