import fs from 'fs'
import path from 'path'
import type { PublicProduct } from '@/lib/products'
import { productFamily, isCollageItem, homeRowFitsDept } from '@/lib/home-row-quality'
import { productMapByIds } from '@/lib/search/product-store'

/** Admin-only homepage mockup (/admin/browse/home): curated "Top picks" rows and department tiles.
 *  Products are matched by exact title inside one browse leaf (product ids change when the index is rebuilt). */

type Leaf = { g: number[]; s: number[]; p: (number | null)[]; c: number[]; o: number[]; i?: number[] }
export type Pick = { leaf: string; title: string }
export type HomeRow = { dept: string; label: string; picks: Pick[] }

const gc = globalThis as unknown as { __homeMockLeaves?: Map<string, Leaf | null> }
async function loadLeaf(key: string): Promise<Leaf | null> {
  if (!gc.__homeMockLeaves) gc.__homeMockLeaves = new Map()
  const c = gc.__homeMockLeaves
  if (c.has(key)) return c.get(key) ?? null
  let data: Leaf | null = null
  const rel = key.replace(/\//g, '~') + '.json'
  try {
    const fp = path.join(process.env.BROWSE_DIR || path.join(process.cwd(), 'public', 'ps', 'c'), rel)
    if (fs.existsSync(fp)) data = JSON.parse(fs.readFileSync(fp, 'utf8')) as Leaf
    else if (process.env.VERCEL_URL) {
      const r = await fetch(`https://${process.env.VERCEL_URL}/ps/c/${rel}`, { cache: 'force-cache' })
      if (r.ok) data = (await r.json()) as Leaf
    }
  } catch { data = null }
  c.set(key, data)
  return data
}

/** Never featured on the homepage rows (listings elsewhere are untouched). */
export const HOME_EXCLUDE = /\b(prop|duffels?|adult|sex|sexy|lingerie|erotic|porn|guns?|ammo|ammunition|rifles?|pistols?|firearms?|holsters?|weapons?|knife|knives|cannabis|cbd|thc|kratom|vapes?|vaping|vapori[sz]ers?|e-?liquid|nic salt|mary\s+jane|aschenbecher|ashtrays?|best\s+buds|freihändig\w*\s+smoker|peptides?|retatrutide|tirzepatide|semaglutide|coldcard|trezor|ledger|bitbox|jade|hardware wallets?|seed ?plates?|miners?|mining|ciklonski\s+separator|cyclone\s+separator|water\s+pumps?|wasserpumpe|ogledalo\s+retroviz\w*|retrovizor\w*|rearview\s+mirror|rauchrohr\w*|ofenrohr\w*|chimney[\s-]?pipes?|figuarts|nano\s+banana)\b/i
const EXCLUDE_SHOP = /prop money|guns?\b|ammo|peptide|research/i

const P = (leaf: string, ...titles: string[]): Pick[] => titles.map(title => ({ leaf, title }))

export const HOME_ROWS: HomeRow[] = [
  { dept: 'tech', label: 'Tech', picks: [
    ...P('tech/phones/smartphones', 'iPhone 16 128GB White', 'Samsung Galaxy S26 Ultra 6,9″, 12GB/512GB, plava'),
    ...P('tech/computers/laptops', 'MacBook Air 15-inch'),
    ...P('tech/audio/headphones', 'Sony WH-1000XM6 Headphones — Flagship noise-canceling over-ear headphones.'),
    ...P('tech/gaming/consoles', 'Nintendo Switch 2', 'PlayStation 5 (Disc Edition) — Current-gen Sony console, disc drive included.', 'Microsoft Xbox Series X 1 TB Wi-Fi Black'),
    ...P('tech/tv/tvs', 'Samsung S90F | 83″ 4K OLED Smart TV | Tizen OS | 100Hz | HDR+', 'LG OLED42C61LA, OLED 108 cm, 4K, webOS, WiFi'),
    ...P('tech/phones/smartwatches', 'Apple Watch SE 3', 'SAMSUNG GALAXY WATCH 8 CLASSIC'),
    ...P('tech/cameras/drones', 'DJI Avata 360 Fly More Combo (DJI RC 2)'),
  ] },
  { dept: 'fashion', label: 'Fashion', picks: [
    ...P('fashion/shoes/sneakers', 'Nike Dunk Low SE Olive Canvas', 'Nike Air Max 90 Premium Black/Grey', 'Nike SB Dunk High Stars'),
    ...P('fashion/clothing/jackets', 'Men’s Columbia Tech™ II Full-Zip Hooded Windbreaker', 'Levi\'s Type 3 Trucker Jacket'),
    ...P('fashion/shoes/boots', 'UGG Classic Ultra Mini Boot Chestnut (Women\'s)'),
    ...P('fashion/bags/handbags', 'Bally Black Leather Clutch Bag', 'Isaia Brown Leather Tote Bag'),
  ] },
  { dept: 'home', label: 'Home & garden', picks: [
    ...P('home/furniture/sofas', 'POANG Armchair, Birch veneer & knisa light beige', 'Elvessa Sofa'),
    ...P('home/kitchen/coffee-machines', 'Delonghi aparat za kavu Magnifica Start ECAM220.29.KIT + POKLONI', 'DeLonghi Dedica Style EC685.BK'),
    ...P('home/appliances/vacuums', 'iRobot Roomba Plus 415 Combo Robot Vacuum White + AutoWash Dock', 'Dyson V16 Piston Animal Submarine Cordless Vacuum'),
    ...P('home/furniture/sofas', 'Mid-Century Accent Chair Modern Fabric Upholstered Tufted Back Lounge'),
  ] },
  { dept: 'jewelry', label: 'Jewelry, gold & watches', picks: [
    ...P('jewelry/watches/wristwatches', 'Omega Speedmaster 324.30.38.50.04.001 White', 'Rolex Datejust Ref. No. 126300-0002'),
    ...P('jewelry/bullion/silver', '1 oz Canadian Silver Maple Leaf Coin BU (Random Year)', '1 oz Silver Philharmonic (Random Year) – Austria'),
    ...P('jewelry/jewelry/rings', '1.5CT Pear-Cut Moissanite Adjustable Ring'),
    ...P('jewelry/jewelry/necklaces', 'Fete Necklace'),
  ] },
  { dept: 'sports', label: 'Sports & outdoors', picks: [
    ...P('sports/team-sports', 'WILSON Evolution Game Basketball - Game Ball, Size 7 - 29.5"'),
    ...P('sports/fitness', 'Spirit Fitness CT1000ENT Treadmill'),
    ...P('sports/outdoor', 'Śpiwór puchowy Deuter Astro 500 -2C/28F, marine/ink'),
    ...P('sports/water-sports', 'BTO - Alpacka Rendezvous - 2 Person Packraft Canoe'),
    ...P('sports/fitness', '3.0 Indoor Magnetic Resistance Exercise Bike'),
  ] },
  { dept: 'toys', label: 'Toys, kids & baby', picks: [
    ...P('toys/lego', 'LEGO City 60485 Hot Rod', 'Avengers: Doomsday Quinjet LEGO Marvel 76347'),
    ...P('toys/lego', 'LEGO Icons 10318 - Concorde', 'LEGO Star Wars 327th Star Corps Clone Troopers Battle 75431'),
    ...P('toys/baby/strollers', 'Little Bambino Umbrella Travel Stroller'),
  ] },
  { dept: 'beauty', label: 'Beauty & health', picks: [
    ...P('beauty/beauty/fragrance', 'Aryam Extrait de Parfum', 'Kiton Zemira Eau de Parfum 100ml', 'Nasma Riiffs Extrait De Parfum 100ml'),
    ...P('beauty/beauty/skincare', 'Lancome Genifique Ultimate Serum'),
    ...P('beauty/beauty/haircare', 'Dyson Airwrap Co-anda2x HS09 Curly+Coily Multi-Styler'),
    ...P('beauty/beauty/skincare', 'Clinique Happy by Clinique for Women'),
  ] },
  { dept: 'food', label: 'Food & drink', picks: [
    ...P('food/drinks/coffee', 'El Salvador Coffee – San Pacho Black Honey', 'illy Classico Whole Bean Coffee', 'Delonghi DLSC601 Selezione Coffee Bean - 250G'),
    ...P('food/groceries/honey', 'Native New Zealand Honey', 'Manuka Honey'),
    ...P('food/groceries/sweets', 'MONTEZUMAS Milk Chocolate Balls'),
    ...P('food/drinks/wine', 'Baldoria Orange Wine'),
  ] },
]

/** Department strip photo overrides (gid-independent: matched by title inside the department's own tile candidates first, then leaves). */
export const TILE_PICKS: Record<string, Pick> = {
  tech: { leaf: 'tech/phones/smartphones', title: 'iPhone 16 128GB White' },
  fashion: { leaf: 'fashion/shoes/sneakers', title: 'Nike Dunk Low SE Olive Canvas' },
  sports: { leaf: 'sports/team-sports', title: 'WILSON Evolution Game Basketball - Game Ball, Size 7 - 29.5"' },
  toys: { leaf: 'toys/lego', title: 'LEGO City 60485 Hot Rod' },
  jewelry: { leaf: 'jewelry/watches/wristwatches', title: 'Omega Speedmaster 324.30.38.50.04.001 White' },
  home: { leaf: 'home/furniture/sofas', title: 'POANG Armchair, Birch veneer & knisa light beige' },
  auto: { leaf: 'auto/tyres', title: 'Wideway Tyre 245/70R16 XL 111H' },
  media: { leaf: 'media/books', title: 'The Intelligent Investor...Hardcover' },
  pets: { leaf: 'pets/cats', title: 'The Curved Nook Cat Tree' },
  gifts: { leaf: 'gifts/flowers', title: 'Festive Red Roses & Eucalyptus' },
  beauty: { leaf: 'beauty/beauty/skincare', title: 'Clinique Happy by Clinique for Women' },
  food: { leaf: 'food/drinks/coffee', title: 'El Salvador Coffee – San Pacho Black Honey' },
  office: { leaf: 'office', title: 'Field Notes: Clic Pen 6-Pack' },
  travel: { leaf: 'travel/travel-gear', title: 'Paklite Vortex Trolley Spinner Luggage' },
}

const norm = (s: string) => s.replace(/\s+/g, ' ').trim().toLowerCase()

/** Resolve picks to products (keeps pick order). Skips sold-out, imageless, excluded and same-shop repeats. */
export async function resolvePicks(picks: Pick[], opts: { onePerShop?: boolean; limit?: number; dept?: string } = {}): Promise<PublicProduct[]> {
  const leaves = [...new Set(picks.map(p => p.leaf))]
  const loaded = new Map<string, Leaf | null>()
  await Promise.all(leaves.map(async k => { loaded.set(k, await loadLeaf(k)) }))
  const gids = new Set<number>()
  for (const lf of loaded.values()) if (lf) lf.g.forEach((g, i) => { if (lf.o[i] < 3) gids.add(g) })
  const prods = await productMapByIds([...gids])
  const out: PublicProduct[] = []
  const shops = new Map<string, number>()
  const used = new Set<string>()
  const families = new Set<string>()
  const cap = opts.onePerShop === false ? 99 : 2
  for (const pick of picks) {
    const lf = loaded.get(pick.leaf)
    if (!lf) continue
    const t = norm(pick.title)
    let exact: PublicProduct | null = null, prefix: PublicProduct | null = null
    for (let i = 0; i < lf.g.length && !exact; i++) {
      if (lf.o[i] >= 3) continue
      const p = prods.get(lf.g[i])
      if (!p || !p.img || p.stock === 'out') continue
      if (HOME_EXCLUDE.test(p.title) || EXCLUDE_SHOP.test(p.shop.name)) continue
      if (opts.dept && !homeRowFitsDept(opts.dept, p.title)) continue
      if ((shops.get(p.shop.id) || 0) >= cap) continue
      const pt = norm(p.title)
      if (pt === t) exact = p
      else if (!prefix && pt.startsWith(t)) prefix = p
    }
    const hit = exact || prefix
    if (!hit || used.has(hit.url || hit.title) || isCollageItem(hit)) continue
    const fam = productFamily(hit.title)
    if (families.has(fam)) continue
    used.add(hit.url || hit.title)
    families.add(fam)
    shops.set(hit.shop.id, (shops.get(hit.shop.id) || 0) + 1)
    out.push(hit)
    if (opts.limit && out.length >= opts.limit) break
  }
  return out
}
