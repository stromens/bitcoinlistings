/** Homepage "Top picks" quality helpers (no AI): one product family per row, known misfiles,
 *  and a short denylist of feature-collage images. Listings elsewhere are untouched. */

const FAMILY_RULES: [RegExp, (m: RegExpMatchArray) => string][] = [
  [/\bapple\s+watch\s+se\s*3\b/, () => 'apple-watch-se-3'],
  [/\bapple\s+watch\s+se\b/, () => 'apple-watch-se'],
  [/\bapple\s+watch\s+ultra\s*\d*/, () => 'apple-watch-ultra'],
  [/\bthinkpad\b/, () => 'thinkpad'],
  [/\bicon\s+tts\s+pants\b/, () => 'icon-tts-pants'],
  [/\baviation\b[\s\w-]*\bchronograph\b|\bchronograph\b[\s\w-]*\baviation\b/, () => 'aviation-chronograph'],
  [/\bmoto(?:rola)?\s+g0?6\s*power\b/, () => 'moto-g06-power'],
  [/\biphone\s*(air|\d+)/, m => 'iphone-' + m[1].toLowerCase()],
  [/\bairpods\s*pro\b/, () => 'airpods-pro'],
  [/\bairpods\s*(\d+)/, m => 'airpods-' + m[1]],
  [/\bgalaxy\s+watch\s*(ultra|\d+)/, m => 'galaxy-watch-' + m[1].toLowerCase()],
]

const VARIANT = /\b(\d+\s*gb|\d+\s*tb|\d+\s*mm|\d+\s*cm|s\/m|m\/l|gps(\s*\+\s*cellular)?|cellular|aluminium|aluminum|case|with|and|for|the|women'?s?|men'?s?|ladies|unisex|dual\s+sim)\b/g
const COLOR = /\b(black|white|navy|starlight|midnight|sand|olive|blue|grey|gray|green|pink|red|silver|gold|orange|chestnut|beige|brown|graphite|titanium|alaskan|laurel|oak|nile|spruce|canvas)\b/g

export function productFamily(title: string): string {
  const raw = (title || '').toLowerCase().replace(/['’]/g, '')
  for (const [rx, key] of FAMILY_RULES) {
    const m = raw.match(rx)
    if (m) return key(m)
  }
  const stem = raw.replace(VARIANT, ' ').replace(COLOR, ' ').replace(/[^a-z0-9]+/g, ' ').trim()
  const tokens = stem.split(/\s+/).filter(Boolean).slice(0, 5)
  return tokens.join(' ') || raw.replace(/\s+/g, ' ').trim()
}

export function dedupeFamilies<T extends { title: string }>(row: T[]): T[] {
  const seen = new Set<string>()
  const out: T[] = []
  for (const p of row) {
    const f = productFamily(p.title)
    if (seen.has(f)) continue
    seen.add(f)
    out.push(p)
  }
  return out
}

/** Feature-collage product images (the picture is a marketing layout, not the product). Path-only, no AI. */
export const HOME_COLLAGE_PATH = /motorola-moto-g06-power-4-256gb-laurel-oak/i

export function isCollageItem(p: { url?: string; path?: string; img?: string }): boolean {
  const s = `${p.url || ''} ${p.path || ''} ${p.img || ''}`
  return HOME_COLLAGE_PATH.test(s)
}


/** Per-row type checks (homepage Top picks only). A title that belongs in another department
 *  is kept off this row, without one-off product exclusions. Listings elsewhere are untouched. */
export const HOME_DEPT_EXCLUDE: Record<string, RegExp> = {
  // Toys/figures, alcohol, jewelry, knitting, lighters, garden-decor and AV mounts are not sports/outdoors.
  // Do not use "barbell" (gym) or "spirit" (Spirit Fitness).
  sports: /\b(figures?|figurines?|figuarts|funko|mattel|hasbro|barbie|playmobil|lego|action\s+figures?|masters?\s+of\s+the\s+universe|spielzeug|figur\w*|rundballon\w*|figurenballon\w*|balloons?\b|ballons?\b|piercings?\b|\bhelix\b|brouwerij|brewery|brauerei|browar|\bbirra\b|\bbiers?\b|\bbiere\b|\bbeers?\b|\bales?\b|\blagers?\b|\bstouts?\b|\bwines?\b|\bweins?\b|\bweine\b|\bvino\b|\bvodka\b|\bwhisky\b|\bwhiskey\b|\bmezcal\b|\btequila\b|\bcalvados\b|\bgins?\b|\brums?\b|\bciders?\b|\bprosecco\b|\bchampagne\b|breinaald\w*|knitting\s+needles?|stricknadel\w*|feuerzeug|\blighters?\b|gartenstecker|blumentopf|av[-\s]?halter|tv[-\s]?(halter|mount|wandhalter)|vapori[sz]ers?|füllkissen|grow\s+tents?|zucht\s+zelt|cosplay|desk\s+mats?|spielkarten|playing\s+cards?|aschenbecher|ashtrays?)\b/i,
  // Apparel, yarn and picture frames are not food or drink (e.g. "Wine … Overcoat", "Honey Mustard" yarn, "Bourbon" frame).
  food: /\b(overcoats?|coats?|jackets?|hoodies?|sweatshirts?|sweaters?|cardigans?|t-?shirts?|shirts?|trousers|pants|jeans|dresses?|skirts?|parkas?|manteau|cappotto|\bjas\b|pullovers?|cashmere|woolwise|scheepjes|yarns?|breinaald\w*|knitting|schilderij\w*|\blijsten?\b|picture\s+frames?|photo\s+frames?|räucherkerzen|incense|figures?|figurines?|figuarts|lego|toys?|dolls?)\b/i,
  // Books, gym machines, TVs, medical devices and clearly non-home merch.
  home: /\b(hardcover|paperbacks?|desk\s+reference|\bisbn\b|treadmills?|dumbbells?|squat\s+racks?|power\s+racks?|power\s+station|\btelevisions?\b|\bfernseher\b|\btvs?\b|stethoscop\w*|stetoscop\w*|sacca\s+ur\b|\burine\b|grindcore|kettensäge|chainsaw|bitcoin[-\s]?seeds?|seed\s+phrases?|würfelset)\b/i,
  // Apparel, yarn and laundry detergent are not beauty/health.
  beauty: /\b(pashmina|shawls?|scarves|\bscarf\b|scheepjes|woolwise|yarns?|breinaald\w*|knitting|t-?shirts?|hoodies?|jackets?|\blaundry\b|detergents?|waschmittel)\b/i,
  // Adult furniture is not toys.
  toys: /\b(ottomans?|sofas?|armchairs?|lounge\s+sofa)\b/i,
}

export function homeRowFitsDept(dept: string, title: string): boolean {
  const rx = HOME_DEPT_EXCLUDE[dept]
  return !rx || !rx.test(title || '')
}
