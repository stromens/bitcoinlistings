import fs from 'fs'
import path from 'path'

export type BrowseNode = { k: string; l: string; d: number; p: string | null; n: number; own: number; pg?: number; pgs?: number[]; top?: number[] }
export type BrowseTree = { built?: string; total: number; curs: string[]; nodes: BrowseNode[] }
type Leaf = { g: number[]; s: number[]; p: (number | null)[]; c: number[]; o: number[]; i?: number[] }
export type BrowseItem = { g: number; s: number; p: number | null; cur: string; o: number }

const gc = globalThis as unknown as { __browseC?: Map<string, unknown> }
function cache() { if (!gc.__browseC) gc.__browseC = new Map(); return gc.__browseC }

async function load<T>(rel: string): Promise<T | null> {
  const c = cache()
  if (c.has(rel)) return c.get(rel) as T
  let data: T | null = null
  const fp = path.join(process.env.BROWSE_DIR || path.join(process.cwd(), 'public', 'ps', 'c'), rel)
  try {
    if (fs.existsSync(fp)) data = JSON.parse(fs.readFileSync(fp, 'utf8')) as T
    else if (process.env.VERCEL_URL) {
      const r = await fetch(`https://${process.env.VERCEL_URL}/ps/c/${rel}`, { cache: 'force-cache' })
      if (r.ok) data = (await r.json()) as T
    }
  } catch { data = null }
  if (data) c.set(rel, data)
  return data
}

export async function loadTree(): Promise<BrowseTree | null> {
  return load<BrowseTree>('tree.json')
}

export function children(tree: BrowseTree, key: string | null): BrowseNode[] {
  return tree.nodes.filter(n => n.p === key && n.n > 0)
}

/** All items under a node (its own + descendants), leaves interleaved so no single subcategory fills page 1. */
export async function nodeItems(tree: BrowseTree, key: string): Promise<BrowseItem[]> {
  const memo = cache(), mk = 'items:' + key
  if (memo.has(mk)) return memo.get(mk) as BrowseItem[]
  // Finished goods before parts. Do not rank by leaf size (components would always win).
  const LEAF_IMP: Record<string, number> = {
    'tech/phones/smartphones': 0, 'tech/tv/tvs': 1, 'tech/computers/laptops': 2, 'tech/gaming/consoles': 3, 'tech/computers/desktops': 4,
    'tech/tablets/tablets': 1, 'tech/tablets/ereaders': 1, 'tech/phones/smartwatches': 1, 'tech/computers/monitors': 1,
    'tech/cameras/cameras': 1, 'tech/cameras/drones': 1, 'tech/cameras/action-cameras': 1, 'tech/audio/headphones': 1, 'tech/audio/speakers': 1, 'tech/audio/hifi': 1,
    'tech/cameras/lenses': 2, 'tech/tv/projectors': 2, 'tech/gaming/video-games': 2, 'tech/gaming/controllers': 2, 'tech/gaming/gaming-gear': 2,
    'tech/smart-home/security': 2, 'tech/smart-home/smart-devices': 2, 'tech/bitcoin/hardware-wallets': 2, 'tech/bitcoin/nodes': 2,
    'tech/tv/media-players': 3, 'tech/smart-home': 3, 'tech/bitcoin/mining': 3, 'tech/bitcoin': 3, 'tech/computers': 5, 'tech/audio': 5, 'tech/audio/pro-audio': 6,
    'tech/computers/components': 8, 'tech/computers/networking': 8, 'tech/computers/storage': 8, 'tech/computers/peripherals': 8, 'tech/computers/printers': 8,
    'tech/electrical/electronic-components': 8, 'tech/electrical/electrical': 8, 'tech/electrical/batteries': 8, 'tech/electrical': 8,
    'tech/tv/tv-accessories': 9, 'tech/phones/phone-accessories': 9, 'tech/tablets/tablet-accessories': 9, 'tech/computers/computer-accessories': 9, 'tech/cameras/camera-accessories': 9,
    'media/books': 0, 'media/music': 1, 'media/movies': 1, 'media/art': 2, 'media/instruments': 2, 'media/crafts': 6,
    'auto/tyres': 0, 'auto/moto': 1, 'auto/car-parts': 2, 'auto/car-accessories': 3,
    'sports/cycling': 0, 'sports/fitness': 1, 'sports/team-sports': 1, 'sports/outdoor': 2, 'sports/water-sports': 2, 'sports/hunting': 4,
    'travel/travel-gear': 0, 'travel/trips': 1, 'travel/digital': 6,
    'fashion/clothing/tops': 0, 'fashion/clothing/trousers': 0, 'fashion/clothing/jackets': 0, 'fashion/clothing/dresses': 0, 'fashion/clothing/shirts': 0, 'fashion/clothing/underwear': 0, 'fashion/clothing': 1,
    'fashion/shoes/sneakers': 1, 'fashion/shoes': 1, 'fashion/bags/handbags': 2, 'fashion/bags': 2,
  }
  const score = (k: string) => {
    if (LEAF_IMP[k] != null) return LEAF_IMP[k]
    if (k.includes('accessor') || k.endsWith('/digital')) return 9
    if (/component|storage|network|peripheral|printer|batter/.test(k)) return 8
    const d = k.split('/').length
    return d >= 3 ? 4 : d === 2 ? 5 : 6
  }
  const sub = tree.nodes.filter(n => n.own > 0 && n.k.startsWith(key + '/')).sort((a, b) => score(a.k) - score(b.k) || a.k.localeCompare(b.k)).map(n => n.k)
  const self = tree.nodes.some(n => n.k === key && n.own > 0) ? [key] : []
  const out: BrowseItem[] = []
  // subcategorised items first, then items that only reached this level
  for (const keys of [sub, self]) {
  const leaves = (await Promise.all(keys.map(k => load<Leaf>(k.replace(/\//g, '~') + '.json')))).filter((x): x is Leaf => !!x)
  // bands: in stock with a photo, in stock without, sold out
  const bandOf = (lf: Leaf, i: number) => (lf.o[i] >= 3 ? 3 : (lf.i && lf.i[i] === 2) ? 0 : (lf.i && lf.i[i] === 1) ? 1 : 2)
  for (const band of [0, 1, 2, 3]) {
    const idx = leaves.map(() => 0)
    let more = true
    while (more) {
      more = false
      leaves.forEach((lf, li) => {
        let i = idx[li]
        while (i < lf.g.length && bandOf(lf, i) !== band) i++
        // take up to 4 at a time from each leaf, keeps big leaves from being starved
        let took = 0
        while (i < lf.g.length && took < 4) {
          if (bandOf(lf, i) === band) { out.push({ g: lf.g[i], s: lf.s[i], p: lf.p[i], cur: tree.curs[lf.c[i]] || '', o: lf.o[i] }); took++ }
          i++
        }
        idx[li] = i
        if (i < lf.g.length) more = true
      })
    }
  }
  }
  memo.set(mk, out)
  return out
}

/** gid -> product photo URL for tiles. */
export async function tileImages(nodes: BrowseNode[]): Promise<Map<number, string>> {
  const { productMapByIds } = await import('@/lib/search/product-store')
  const ids = nodes.flatMap(n => n.pgs || (n.pg != null ? [n.pg] : []))
  const m = await productMapByIds(ids)
  const out = new Map<number, string>()
  m.forEach((p, id) => { if (p.img) out.set(id, p.img) })
  return out
}

/** Photo candidates for a tile: first is the src, the rest go to data-fb (SiteShell swaps on load error). */
export function tileSrcs(n: BrowseNode, imgs: Map<number, string>): string[] {
  return (n.pgs || (n.pg != null ? [n.pg] : [])).map(id => imgs.get(id)).filter((x): x is string => !!x)
}
