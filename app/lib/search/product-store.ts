/**
 * Sharded product catalog + inverted index, served from /ps/ (CDN),
 * not bundled into the serverless function. Scales past a 1,500-per-shop cap.
 */
import { xtVariants, xtKnown, specQuery, xtConcept } from './xterms'
import fs from 'fs'
import path from 'path'
import { AsyncLocalStorage } from 'async_hooks'
import { DOCS, outboundProductUrl, bigImg, thumbUrl, makeFilter } from '@/lib/listings'
import { getVet } from '@/lib/vet'
import { hasAffiliate, AFFILIATE_RANK_MULT } from '@/lib/affiliates'
import { shopShipsTo, isCountryCode } from '@/lib/ships'
import { shipState } from '@/lib/shipto'
import { shipTier, orderByShipTier } from '@/lib/visitor-ship'
import { getIndex, ensureIndex } from '@/lib/listings'
import { tokens, type SearchDoc } from '@/lib/search/engine'
import { STOPWORDS } from '@/lib/search/synonyms'
import { XL_PIVOT, xlHas } from '@/lib/search/xlang'
import type { PublicProduct, CatalogQuery, CatalogPage } from '@/lib/products'
import { browseHourSeed, rotateBrowseIds, shopIndexForId, interleaveShopRanges } from '@/lib/search/browse-order'
import { adultIntent, isAdultCategory } from '@/lib/adult'
import { applySearchFacets } from '@/lib/search/product-facets'
import { canonCategoryParam } from '@/lib/categories'

export type ShopMeta = {
  id: string
  name: string
  base: string
  imgp: string
  start: number
  count: number
  catn: number
  priceCheckedAt: string
  catalogSrc: string
  fav: string
  category: string
  shipsTo: string
  createdAt: string
  countryId: string
  countryCode: string
  adult?: number
}

export type PsMeta = {
  builtAt: string
  productCount: number
  shopCount: number
  shardSize: number
  shardCount: number
  prefixes: string[]
  shops: ShopMeta[]
}

type Rec = [string, string, string, string, string, string, number, number, number]
// title, path, imgSuffix, price, currency, stock, shopIndex, node, flags
// flags: 1=accessory, 2=collection

const MUSIC_MARK_RE = /\(\((?:cd|vinyl|lp|cassette|t-shirt|digital)[^)]*\)\)/i
const ACCESSORY_TERMS = new Set(['case', 'cover', 'protector', 'charger', 'cable', 'holder', 'mount', 'skin', 'strap', 'sleeve', 'stand', 'pouch', 'grip', 'adapter', 'dock', 'hub', 'accessory', 'accessorie', 'pad', 'bag', 'repair', 'part'])
const MERCH_TERMS = new Set(['shirt', 't-shirt', 'tshirt', 'tee', 'hoodie', 'sweatshirt', 'mug', 'cup', 'sticker', 'cap', 'hat', 'beanie', 'poster', 'magazine', 'sock', 'tote', 'keychain', 'pin', 'patch', 'apron'])
const QUERY_ACC_RE = /\b(case|cover|protector|screen ?guard|glass|film|charger|charging|cable|adapter|adaptor|hub|dock|sleeve|strap|band|holder|mount|stand|skin|pouch|stylus|pencil|keyboard|power ?bank|magsafe|accessor\w*|capa|funda|coque|housse|h[uü]lle|belkin|spigen|otterbox)\b/i

// Two stores with the same layout: the main product search (/ps) and eSIM data plans (/es, shown on /esims,
// written by tools/write_product_search.py + tools/esim.py). withStore('es', fn) runs fn against /es.
export type StoreRoot = 'ps' | 'es'
const storeCtx = new AsyncLocalStorage<StoreRoot>()
function root(): StoreRoot { return storeCtx.getStore() || 'ps' }
export function withStore<T>(r: StoreRoot, fn: () => Promise<T>): Promise<T> {
  return storeCtx.run(r, fn)
}
// per-store memo slots for the module-level caches below
function perStore<T>(init: () => T): () => T {
  const m = new Map<StoreRoot, T>()
  return () => { const r = root(); let v = m.get(r); if (v === undefined) { v = init(); m.set(r, v) } return v }
}

const g = globalThis as unknown as { __psCache?: Map<string, unknown> }
function cache(): Map<string, unknown> {
  if (!g.__psCache) g.__psCache = new Map()
  return g.__psCache
}

function psPath(rel: string) {
  return path.join(process.cwd(), 'public', root(), rel)
}

async function loadJson<T>(rel: string): Promise<T> {
  const c = cache()
  const r0 = root()
  const key = r0 === 'ps' ? rel : `${r0}/${rel}`
  if (c.has(key)) return c.get(key) as T
  const fp = psPath(rel)
  if (fs.existsSync(fp)) {
    const data = JSON.parse(fs.readFileSync(fp, 'utf8')) as T
    c.set(key, data)
    return data
  }
  const origin = process.env.VERCEL_URL ? `https://${process.env.VERCEL_URL}` : ''
  if (!origin) throw new Error(`product-search missing ${r0}/${rel}`)
  const r = await fetch(`${origin}/${r0}/${rel}`, { cache: 'force-cache' })
  if (!r.ok) throw new Error(`product-search ${r0}/${rel} ${r.status}`)
  const data = (await r.json()) as T
  c.set(key, data)
  return data
}

export async function loadMeta(): Promise<PsMeta> {
  return loadJson<PsMeta>('meta.json')
}

export type BrowseOrder = { builtAt?: string; qualityCount?: number; ids: number[] }

async function loadBrowse(): Promise<BrowseOrder | null> {
  try {
    const data = await loadJson<BrowseOrder>('browse.json')
    if (data && Array.isArray(data.ids) && data.ids.length) return data
  } catch {
    /* optional until the next index build writes it */
  }
  return null
}

type IdRow = { id: number; shop: number; score: number }

const browseCache = (globalThis as unknown as { __browseCache?: Map<string, IdRow[]> })
function browseMemo(): Map<string, IdRow[]> {
  if (!browseCache.__browseCache) browseCache.__browseCache = new Map()
  return browseCache.__browseCache
}
const browseKeyPrefix = () => (root() === 'ps' ? '' : root() + ':')

function rowsFromIds(ids: number[], shops: { start: number; count: number }[]): IdRow[] {
  const out: IdRow[] = new Array(ids.length)
  for (let i = 0; i < ids.length; i++) {
    const id = ids[i]
    out[i] = { id, shop: shopIndexForId(id, shops), score: 0 }
  }
  return out
}

function allowedKey(allowed: Set<string>): string {
  return [...allowed].sort().join(',')
}

async function browseOrderedIds(meta: PsMeta, allowed: Set<string>, seed: number, exclude?: Set<number>, only?: Set<number> | null, onlyKey = ''): Promise<IdRow[]> {
  const key = `${browseKeyPrefix()}b:${seed}:${exclude ? 'na:' : ''}${only ? 'c' + onlyKey + ':' : ''}${allowedKey(allowed)}`
  const memo = browseMemo()
  const hit = memo.get(key)
  if (hit) return hit
  const browse = await loadBrowse()
  let ids: number[]
  if (browse) {
    ids = rotateBrowseIds(browse.ids, seed, browse.qualityCount)
    ids = ids.filter(id => {
      const si = shopIndexForId(id, meta.shops)
      const shop = si >= 0 ? meta.shops[si] : undefined
      return !!shop && allowed.has(shop.id)
    })
  } else {
    ids = interleaveShopRanges(meta.shops, allowed, seed)
  }
  if (exclude && exclude.size) ids = ids.filter(id => !exclude.has(id))
  if (only) ids = ids.filter(id => only.has(id))
  const rows = rowsFromIds(ids, meta.shops)
  memo.set(key, rows)
  return rows
}

export function storeExists(): boolean {
  try {
    return fs.existsSync(psPath('meta.json')) || cache().has(root() === 'ps' ? 'meta.json' : `${root()}/meta.json`)
  } catch {
    return false
  }
}

async function loadShard(i: number): Promise<Rec[]> {
  return loadJson<Rec[]>(`p/${i}.json`)
}

async function loadInv(term: string): Promise<Record<string, number[]>> {
  return loadJson<Record<string, number[]>>(`inv/${shardName(term)}.json`).catch(() => ({}))
}

function shardName(term: string): string {
  const p = term.length >= 2 ? term.slice(0, 2) : (term || '_')
  const safe = p.replace(/[^a-z0-9]+/g, '_')
  if (!safe || safe === '_') {
    const ch = term.slice(0, 1) || '_'
    const hx = '_u' + [...ch].map(c => c.codePointAt(0)!.toString(16)).join('_')
    return hx.slice(0, 40)
  }
  return safe
}

async function loadRecord(id: number, meta: PsMeta): Promise<Rec | null> {
  const si = Math.floor(id / meta.shardSize)
  const shard = await loadShard(si)
  return shard[id - si * meta.shardSize] || null
}

async function loadRecords(ids: number[], meta: PsMeta): Promise<Map<number, Rec>> {
  const groups = new Map<number, number[]>()
  for (const id of ids) {
    const si = Math.floor(id / meta.shardSize)
    if (!groups.has(si)) groups.set(si, [])
    groups.get(si)!.push(id)
  }
  const out = new Map<number, Rec>()
  await Promise.all([...groups.entries()].map(async ([si, gids]) => {
    const shard = await loadShard(si)
    for (const id of gids) {
      const rec = shard[id - si * meta.shardSize]
      if (rec) out.set(id, rec)
    }
  }))
  return out
}

const docById = new Map<string, SearchDoc>()
function docOf(id: string): SearchDoc | undefined {
  if (!docById.size) for (const d of DOCS) docById.set(d.id, d)
  return docById.get(id)
}

function recToPublic(rec: Rec, shop: ShopMeta, prefixes: string[]): PublicProduct | null {
  const [title, pth, imgS, price, currency, stock] = rec
  if (!pth) return null
  const d = docOf(shop.id)
  if (!d) return null
  const imgFull = imgS ? (shop.imgp || '') + imgS : ''
  const [img, imgFallback] = bigImg(imgFull)
  const vet = getVet(shop.id)
  const url = outboundProductUrl({ ...d, base: shop.base || d.base } as SearchDoc, pth)
  return {
    title,
    url,
    path: pth,
    img: img || thumbUrl(imgFull),
    imgFallback,
    price: price || '',
    currency: currency || '',
    stock: stock || '',
    priceCheckedAt: shop.priceCheckedAt || d.priceCheckedAt,
    catalogSrc: shop.catalogSrc || d.catalogSrc,
    node: rec[7] >= 0 ? rec[7] % 100 : -1,
    shop: {
      id: d.id,
      name: d.name.trim(),
      fav: d.fav,
      vetStatus: vet?.status || null,
      country: d.country,
      category: d.category,
      shipsTo: d.shipsTo,
      createdAt: d.createdAt,
    },
  }
}


// Product ids filed under the Adult taxonomy node (taxo is sorted, so 'adult' is index 0).
const ADULT_IDS_S = perStore<{ v: { at: string; ids: Set<number> } | null }>(() => ({ v: null }))
async function adultProductIds(meta: PsMeta): Promise<Set<number>> {
  const slot = ADULT_IDS_S()
  if (slot.v && slot.v.at === meta.builtAt) return slot.v.ids
  try {
    const nodes = await loadJson<Record<string, number[]>>('nodes.json')
    const ids = new Set(nodes['0'] || [])
    slot.v = { at: meta.builtAt, ids }
    return ids
  } catch {
    return new Set()
  }
}

// Adult products: the adult node plus every product of an adult shop (meta flag, or business category Adult).
const ADULT_ALL_S = perStore<{ v: { at: string; ids: Set<number> } | null }>(() => ({ v: null }))
async function adultAllIds(meta: PsMeta): Promise<Set<number>> {
  const slot = ADULT_ALL_S()
  if (slot.v && slot.v.at === meta.builtAt) return slot.v.ids
  const ids = new Set(await adultProductIds(meta))
  for (const s of meta.shops) {
    if (!s.adult && !isAdultCategory(s.category)) continue
    for (let id = s.start; id < s.start + s.count; id++) ids.add(id)
  }
  slot.v = { at: meta.builtAt, ids }
  return ids
}

// Product-level category (tools/product_category.py -> pcat.json): one filter category per product, so the category
// filter looks at the product itself and not at the shop it sits in. Absent store file = shop-level filtering.
const CAT_IDS_S = perStore<{ at: string; m: Map<string, Set<number> | null>; pc: Promise<{ cats: string[]; b: Buffer } | null> | null }>(() => ({ at: '', m: new Map(), pc: null }))
async function categoryProductIds(meta: PsMeta, category: string): Promise<Set<number> | null> {
  const slot = CAT_IDS_S()
  if (slot.at !== meta.builtAt) { slot.at = meta.builtAt; slot.m = new Map(); slot.pc = null }
  const key = category.toLowerCase()
  if (slot.m.has(key)) return slot.m.get(key) as Set<number> | null
  if (!slot.pc) {
    slot.pc = loadJson<{ builtAt?: string; cats: string[]; b64: string }>('pcat.json').then(d => (d && Array.isArray(d.cats) && d.b64 && d.builtAt === meta.builtAt ? { cats: d.cats, b: Buffer.from(d.b64, 'base64') } : null)).catch(() => null)
  }
  const pc = await slot.pc
  if (!pc) { slot.m.set(key, null); return null }
  const ci = pc.cats.findIndex(c => c.toLowerCase() === key)
  const ids = new Set<number>()
  if (ci >= 0) for (let i = 0; i < pc.b.length; i++) if (pc.b[i] === ci) ids.add(i)
  slot.m.set(key, ids)
  return ids
}

function shopOk(shop: ShopMeta, opts: { country: string; payment: string; category: string; ships: string; shipu?: string }, shopId?: string, productLevel = false) {
  if (shopId && shop.id !== shopId) return false
  const d = docOf(shop.id)
  if (!d || d.siteStatus === 'dead') return false
  // Adult is a product category as well as a shop category: when it is selected, do not
  // restrict to Adult shops here; adult-node products from mixed shops are kept below.
  const shopCat = (opts.category || 'all').toLowerCase() === 'adult' || productLevel ? 'all' : opts.category
  const filter = makeFilter(opts.country, 'all', shopCat, opts.payment)
  if (!filter(d)) return false
  if (opts.ships && opts.ships !== 'all') {
    const m = shopShipsTo(opts.ships, { shopId: shop.id, ship: d.ship, shipsTo: d.shipsTo, countryCode: d.country?.code })
    if (!m) return false
    // unknown shipping never counts as shipping there; included only while the low-key toggle is on (default)
    if (m.level === 'unknown' && opts.shipu === '0') return false
  }
  return true
}

// ---------------------------------------------------------------------------------------------
// Product relevance (deterministic, zero AI). Tiers first, then a within-tier score:
//   6 all query words, adjacent (phrase), exact words, not an accessory
//   5 all query words, exact, not adjacent
//   4 all query concepts, at least one only through a synonym / model name
//   3 all query words but the item is an accessory of the thing (case for X, X stand, filament, merch...)
//   2 item filed under the asked-for category (broad words) with no / partial title match
//   1 partial title match (some query words)          0 partial accessory
// Titles decide the tier; the shop's own text only nudges inside a tier (x0.7..1), so a shop name can't outrank a real title match.
const NAV_TITLE_RE = /^\s*(learn more|browse all|shop all|view all|our )/i
const SOFT_TERMS = new Set(['bitcoin', 'btc', 'lightning', 'sat', 'satoshi'])
const SOFT_TOPIC = new Set(['book', 'books', 'ebook', 'magazine', 'course', 'guide', 'poster', 'print', 'art', 'painting', 'sticker', 'stickers', 'shirt', 'tshirt', 'hoodie', 'mug', 'hat', 'cap', 'socks', 'flag', 'comic', 'novel', 'documentary', 'movie', 'film'].flatMap(w => tokens(w)))
const BTC_T = /\b(bitcoin|btc|satoshi|sats|nakamoto|genesis block|hodl|21 ?million)\b/i
const FOR_WORDS = new Set(['for', 'fur', 'pour', 'para', 'per', 'voor', 'til', 'compatible', 'fit', 'fits', 'fitting', 'fuer', 'za', 'in', 'with', 'mit', 'avec', 'con'])
const ACC_EXTRA = new Set(['filament', 'nozzle', 'hotend', 'extruder', 'toolhead', 'spare', 'replacement', 'upgrade', 'conversion', 'enclosure', 'toner', 'cartridge', 'maintenance', 'spool', 'protector', 'accessory', 'accessorie', 'ovitek', 'etui', 'funda', 'capa', 'coque', 'housse', 'hulle', 'dualsense', 'controller', 'gamepad', 'joystick', 'warranty', 'hardcase', 'carepack', 'lapdesk', 'handle', 'caddy', 'backpack', 'rucksack', 'rugzak', 'laptoptasche', 'notebooktasche', 'laptoptas', 'blickschutzfilter', 'privacyfilter'])
const AFTER_ACC = new Set([...ACCESSORY_TERMS, ...ACC_EXTRA, 'stand', 'table', 'cabinet', 'sheet', 'bed', 'plate', 'lock', 'ink', 'paper', 'label', 'tape', 'ribbon', 'belt', 'mat', 'cleaner', 'tool', 'manual', 'guide', 'book', 'briefcase', 'backpack', 'powerbank', 'docking', 'tas', 'tasche', 'shield', 'cooler', 'tray', 'tube', 'cellar', 'grinder', 'canister', 'scoop', 'container', 'dispenser', 'rack', 'organizer', 'spoon', 'dipper', 'warmer', 'roaster', 'mill', 'lesson', 'soap', 'candle', 'scrub', 'shampoo', 'lotion', 'topload', 'aktetas', 'rugzak', 'hoes', 'compost', 'maker', 'machine', 'filter', 'buckle', 'winder', 'loop', 'memory', 'dimm', 'sodimm', 'bracket', 'riser', 'pod', 'sconce', 'amp', 'amplifier', 'desk', 'backplate', 'waterblock', 'decal', 'wrap', 'opener', 'charm', 'rub', 'seasoning', 'knife', 'knives'])
// Query concept knowledge (deterministic, zero AI). keys = what people type; members = model / brand / type names that
// ARE that thing even when the title never says so ("Prusa CORE One L+", "Trezor Safe 5"). Members count as exact.
//   nodes   taxonomy prefixes the thing lives under. strict: a title match filed elsewhere (MTG "Ledger Shredder",
//           "Ledger wall sconce", "Gold Miner pendant") drops to the accessory tier; otherwise only a within-tier nudge.
//   dropSyn don't use the generic synonym list (hardware wallet != steel backup; seed storage != gardening)
//   notWith titles that mention the thing as a spec / add-on ("MacBook ... 20C GPU", "warranty for gaming laptops")
//   accAfter extra "X <word>" accessory words for this thing ("watch box", "jewelry box")
//   boost   words that mark the core product inside a broad word ("gold" -> bar, coin, bullion)
//   demote  words that push a listing down inside its tier without hiding it ('A Test Gift Card' below real gift cards)
type KB = { members?: string[]; nodes?: string[]; strict?: boolean; dropSyn?: boolean; notWith?: string[]; accAfter?: string[]; boost?: string[]; demote?: string[] }
const HW_MEMBERS = ['trezor', 'coldcard', 'ledger nano', 'ledger stax', 'ledger flex', 'bitbox02', 'bitbox', 'blockstream jade', 'jade plus', 'jade classic',
  'seedsigner', 'foundation passport', 'passport prime', 'passport core', 'passport batch', 'keystone 3', 'keystone pro', 'keepkey', 'satochip', 'tapsigner',
  'specter diy', 'krux', 'ngrave', 'ellipal', 'safepal', 'onekey', 'cypherock', 'signing device', 'hardware wallet', 'cold wallet', 'portal wallet']
const HW_NOT = ['keep', 'case', 'hardcase', 'pod', 'sleeve', 'pouch', 'cable', 'skin', 'protector', 'battery', 'tin', 'stand']
const KB_RAW: [string[], KB][] = [
  [['3d printer', '3d printers'], { members: ['prusa core', 'core one', 'prusa xl', 'prusa mk4', 'prusa mini', 'prusa sl1', 'bambu lab', 'flashforge', 'creality', 'elegoo', 'anycubic', 'formlabs', 'qidi', 'snapmaker', 'resin printer'] }],
  [['hardware wallet', 'hardware wallets', 'signing device', 'cold wallet', 'cold storage wallet', 'crypto hardware wallet'], { members: HW_MEMBERS, nodes: ['electronics'], strict: true, dropSyn: true, accAfter: HW_NOT }],
  [['ledger'], { members: ['ledger nano', 'ledger stax', 'ledger flex', 'nano x', 'nano s plus'], nodes: ['electronics'], strict: true, accAfter: HW_NOT,
    notWith: ['sconce', 'lamp', 'light', 'pendant', 'chandelier', 'fixture', 'paper', 'journal', 'accounting', 'binder', 'planner', 'leather', 'shredder'] }],
  [['trezor'], { members: ['trezor safe', 'trezor model'], nodes: ['electronics'], strict: true, accAfter: HW_NOT }],
  [['coldcard'], { members: ['coldcard q', 'coldcard mk4', 'coldcard mk3'], nodes: ['electronics'], strict: true, accAfter: HW_NOT }],
  [['seed storage', 'seed backup', 'steel backup', 'seed plate', 'seed phrase', 'seed phrase backup', 'metal backup', 'steel plate', 'steel wallet', 'seed phrase storage', 'metal seed', 'seed steel', 'backup plate'],
    { members: ['steel backup', 'seed plate', 'seedplate', 'seed phrase', 'seed backup', 'seed storage', 'cryptosteel', 'billfodl', 'blockplate', 'seedfan', 'seed stamper', 'steel wallet',
      'metal backup', 'metal seed', 'titanium seed', 'titanium backup', 'keep metal', 'coldti', 'seedor', 'seedkeeper', 'cryptotag', 'steel plate', 'backup plate', 'punch plate', 'stamp plate', 'bip39 plate', 'mnemonic plate', 'washer backup', 'seed card', 'seed washer'],
      nodes: ['electronics', 'tools', 'home', 'office', 'gifts', 'fashion/accessories'], strict: true, dropSyn: true }],
  [['miner', 'asic miner', 'home miner', 'mining rig', 'mining', 'asic', 'solo miner', 'lottery miner'],
    { members: ['bitaxe', 'nerdminer', 'nerd miner', 'nerdaxe', 'nerdqaxe', 'nerdoctaxe', 'antminer', 'whatsminer', 'avalon nano', 'avalon mini', 'avalon q', 'canaan avalon', 'heatbit', 'braiins mini',
      'asic miner', 'home miner', 'solo miner', 'lucky miner', 'lottery miner', 'bitcoin miner', 'mining rig', 'mining machine', 'hashboard'], nodes: ['electronics', 'home/energy', 'tools', 'office'], strict: true }],
  [['node', 'full node', 'bitcoin node', 'lightning node', 'node box'],
    { members: ['start9', 'umbrel', 'raspiblitz', 'mynode', 'nodl', 'start9 server', 'umbrel home', 'full node', 'bitcoin node', 'lightning node', 'embassy pro', 'server one', 'server pure', 'node box'],
      nodes: ['electronics/bitcoin', 'electronics/computers', 'electronics/components', 'electronics/smarthome', 'electronics/accessories', 'services'], strict: true, dropSyn: true }],
  [['laptop', 'laptops', 'notebook computer'], { members: ['notebook', 'macbook', 'thinkpad', 'chromebook', 'ultrabook', 'zenbook', 'vivobook', 'ideapad', 'elitebook', 'probook', 'starbook', 'starfighter', 'framework laptop', 'xps 13', 'xps 15', 'yoga slim'],
    nodes: ['electronics/computers'], strict: true, dropSyn: true, notWith: ['memory', 'ram', 'dimm', 'sodimm', 'warranty', 'lapdesk', 'backpack', 'bag', 'sleeve', 'battery', 'charger', 'adapter', 'stand', 'cooler', 'dock', 'lock', 'skin', 'cable', 'tas', 'rugzak', 'hoes', 'paper', 'journal', 'planner'] }],
  [['gaming laptop', 'gaming laptops', 'gaming notebook'], { members: ['rog strix', 'rog zephyrus', 'tuf gaming a', 'tuf gaming f', 'legion pro', 'legion 5', 'legion 7', 'predator helios', 'nitro v', 'omen 16', 'omen transcend', 'victus 15', 'victus 16', 'alienware m', 'alienware x', 'msi katana', 'msi raider', 'msi stealth', 'msi titan', 'msi sword', 'msi cyborg', 'msi vector', 'msi crosshair', 'aorus 15', 'aorus 16', 'gaming notebook', 'gaming laptop'],
    nodes: ['electronics/computers'], strict: true, notWith: ['warranty', 'extension', 'care', 'backpack', 'bag', 'sleeve', 'cooler', 'stand', 'charger', 'mouse', 'motherboard', 'pc'] }],
  [['gpu', 'gpus', 'graphics card', 'graphic card', 'video card', 'graphics cards', 'grafikkarte', 'videokaart'], { members: ['graphics card', 'graphic card', 'video card', 'geforce rtx', 'geforce gtx', 'radeon rx', 'radeon pro', 'grafikkarte', 'videokaart', 'karta graficzna', 'nvidia rtx', 'quadro'],
    nodes: ['electronics/computers', 'electronics/components'], strict: true, dropSyn: true,
    notWith: ['macbook', 'laptop', 'notebook', 'server', 'imac', 'mac', 'tablet', 'ipad', 'playstation', 'xbox', 'console', 'workstation', 'pc', 'computer', 'bracket', 'riser', 'holder', 'sync', 'ram', 'ssd', 'ocp', 'cpu', 'cooler', 'waterblock', 'backplate', 'cable', 'nuc', 'chromebook', 'phone', 'iphone', 'galaxy'] }],
  [['iphone', 'iphones'], { nodes: ['electronics/phones'] }],
  [['phone', 'phones', 'smartphone', 'smartphones', 'mobile phone'], { nodes: ['electronics/phones'] }],
  [['headphone', 'headphones', 'headset', 'wireless headphones', 'earbuds'], { nodes: ['electronics/audio'], accAfter: ['amp', 'amplifier', 'dac', 'cushion', 'earpad', 'earpads', 'hanger', 'extension'] }],
  [['monitor', 'monitors', 'computer monitor', 'gaming monitor', '4k monitor', '4k monitors', 'uhd monitor', 'oled monitor', 'ultrawide monitor', 'curved monitor', '144hz monitor', '27 inch monitor'],
    { nodes: ['electronics/computers', 'electronics/accessories', 'office'], strict: true, accAfter: ['bracket', 'arm', 'riser', 'light', 'lightbar'],
      // a graphics card that "supports 4 monitors", in-ear monitors
      notWith: ['studio', 'baby', 'heart', 'glucose', 'pressure', 'pcie', 'pci', 'gpu', 'graphics', 'geforce', 'radeon', 'quadro', 'matrox', 'rtx', 'gtx', 'videokaart', 'grafikkarte', 'earphone', 'earphones', 'earbuds', 'iem', 'headphone', 'headphones'] }],
  [['keyboard', 'keyboards', 'mechanical keyboard', 'gaming keyboard', 'wireless keyboard'], { nodes: ['electronics', 'office'],
    accAfter: ['stand', 'bench', 'case', 'bag', 'cover', 'amp', 'tray', 'drawer', 'cleaner', 'brush', 'keycap', 'keycaps', 'switch', 'switches', 'wrist', 'rest', 'mat'],
    notWith: ['folio', 'ipad', 'tablet', 'tab', 'smart'] }],
  [['coffee'], { nodes: ['food'], notWith: ['mat', 'nib', 'nibs', 'dripper', 'grinder', 'scale', 'kettle', 'filter', 'mug', 'cup', 'tamper', 'compost', 'scrub', 'soap', 'candle', 'table', 'machine', 'maker', 'press', 'brewer'] }],
  [['tea', 'teas'], { nodes: ['food'], accAfter: ['caddy', 'infuser', 'strainer', 'ball', 'cup', 'pot', 'set', 'cards', 'card', 'towel', 'light', 'tree', 'straining', 'fortune', 'tray', 'scoop', 'whisk'], notWith: ['gaiwan', 'teapot', 'kettle', 'teacup', 'cups', 'infuser', 'strainer', 'fortune', 'towel', 'candle'] }],
  [['wine', 'wines'], { nodes: ['food'], strict: true, accAfter: ['glass', 'glasses', 'opener', 'aerator', 'chiller', 'stopper', 'club'] }],
  [['red wine'], { members: ['cabernet', 'merlot', 'pinot noir', 'syrah', 'shiraz', 'malbec', 'tempranillo', 'sangiovese', 'chianti', 'rioja', 'barolo', 'zinfandel', 'grenache', 'nebbiolo', 'primitivo', 'montepulciano', 'carmenere', 'vino rosso', 'rotwein', 'vin rouge', 'vino tinto', 'rode wijn', 'bordeaux rouge', 'cotes du rhone'],
    nodes: ['food'], strict: true, dropSyn: true }],
  [['white wine'], { members: ['chardonnay', 'sauvignon blanc', 'riesling', 'pinot grigio', 'pinot gris', 'gruner veltliner', 'albarino', 'chenin blanc', 'viognier', 'weisswein', 'vin blanc', 'vino bianco', 'vino blanco', 'witte wijn'], nodes: ['food'], strict: true, dropSyn: true }],
  [['beef', 'steak'], { nodes: ['food'], strict: true }],
  [['honey'], { nodes: ['food', 'health'], strict: true }],
  [['chocolate', 'dark chocolate', 'milk chocolate'], { nodes: ['food', 'health'], strict: true }],
  [['supplement', 'supplements', 'vitamin', 'vitamins'], { nodes: ['health', 'food', 'beauty'], strict: true }],
  [['toy', 'toys'], { nodes: ['toys', 'baby', 'gifts'] }],
  [['book', 'books', 'ebook'], { nodes: ['books'] }],
  [['art', 'artwork', 'painting', 'print'], { nodes: ['art', 'home/decor'] }],
  [['jewelry', 'jewellery', 'jewel'], { nodes: ['fashion', 'art', 'gifts'], strict: true, accAfter: ['box', 'cleaner', 'organizer', 'display', 'tray', 'roll', 'case'],
    // a 'High Jewelry' watch, a card named 'Jewelry Bonney'
    notWith: ['watch', 'watches', 'wristwatch', 'chronograph', 'timepiece', 'audemars', 'piguet', 'rolex', 'patek', 'bonney', 'card', 'cards'] }],
  [['watch', 'watches', 'wristwatch'], { nodes: ['fashion', 'electronics/wearables'], accAfter: ['box', 'roll', 'case', 'winder', 'strap', 'band', 'tool', 'pouch', 'stand', 'cushion', 'service'] }],
  [['gold'], { boost: ['bar', 'coin', 'bullion', 'krugerrand', 'oz', 'ounce', 'gram', 'g', 'kg', 'kilo', 'ring', 'necklace', 'chain', 'bracelet', 'earring', 'pendant', '14k', '18k', '22k', '24k', '9k', 'karat', 'carat', 'sovereign', 'eagle', 'maple', 'philharmonic', 'britannia', 'kangaroo', 'nugget'] }],
  [['silver coin', 'silver coins', 'silver round', 'silver rounds'], { boost: ['bar', 'coin', 'bullion', 'oz', 'ounce', 'gram', 'kilo', 'kg', 'round', '999', '9999', 'eagle', 'maple', 'britannia', 'kangaroo', 'koala', 'philharmonic'], nodes: ['fashion', 'art', 'gifts'],
    notWith: ['village', 'bake', 'figurine', 'ornament', 'dicken', 'dickens', 'christmas', 'holder', 'capsule', 'capsules', 'album', 'tube', 'tubes', 'necklace', 'pendant', 'bezel', 'ring', 'earrings', 'cufflinks'] }],
  [['silver', 'silver bar'], { boost: ['bar', 'coin', 'bullion', 'oz', 'ounce', 'gram', 'kilo', 'kg', 'round', '999', '9999', 'eagle', 'maple', 'britannia', 'kangaroo', 'koala', 'philharmonic'], nodes: ['fashion', 'art', 'gifts'] }],
  [['sneaker', 'sneakers', 'running shoes', 'shoes', 'trainers'], { nodes: ['fashion', 'sports'] }],
  [['tshirt', 't shirt', 't shirts', 'tee', 'hoodie', 'hoodies', 'sweatshirt'], { nodes: ['fashion'] }],
  [['gift card', 'gift cards', 'giftcard', 'voucher'], { nodes: ['gifts', 'services'], demote: ['test', 'testing', 'sample', 'demo', 'dummy'] }],
  [['esim', 'esims'], { nodes: ['services', 'electronics'], notWith: ['iphone', 'phone', 'router', 'galaxy', 'pixel', 'smartphone', 'tablet', 'ipad', 'watch', 'modem', 'hotspot'] }],
  [['vpn', 'vpns', 'vpn service', 'vpn subscription'], { members: ['nordvpn', 'nord vpn', 'expressvpn', 'express vpn', 'protonvpn', 'proton vpn', 'surfshark', 'mullvad', 'ivpn', 'cyberghost', 'windscribe', 'private internet access',
      'hidemyass', 'hma vpn', 'purevpn', 'ipvanish', 'tunnelbear', 'hotspot shield', 'privadovpn', 'airvpn', 'azirevpn', 'ovpn', 'vyprvpn', 'astrill', 'mozilla vpn', 'freedome vpn'],
    nodes: ['services', 'electronics'], notWith: ['router', 'routers', 'firewall', 'gateway', 'switch', 'modem', 'wifi', 'wi-fi', 'lan', 'wan', 'poe', 'mesh', 'omada', 'draytek', 'vigor', 'ethernet', 'sfp', 'gbe', 'gigabit', 'rj45'] }],
  [['vps'], { nodes: ['services', 'electronics'], notWith: ['router', 'firewall', 'gateway', 'switch'] }],
  [['chair', 'chairs', 'office chair', 'gaming chair', 'armchair', 'dining chair'], { nodes: ['home', 'office', 'electronics/gaming', 'health'],
    accAfter: ['cushion', 'cushions', 'cover', 'covers', 'mat', 'pad', 'pads', 'leg', 'legs', 'caster', 'casters', 'glides', 'wheels', 'part', 'parts'],
    notWith: ['trek', 'lego', 'miniature', 'miniatures', 'figure', 'figurine', 'dollhouse', 'doll', 'toy', 'game', 'puzzle', 'poster', 'print', 'sticker', 'ornament', 'card', 'cards', 'expansion'] }],
]
let KBMAP: Map<string, KB> | null = null
function kbFor(label: string): KB | undefined {
  if (!KBMAP) {
    KBMAP = new Map()
    for (const [keys, kb] of KB_RAW) {
      const norm: KB = { ...kb, members: (kb.members || []).map(x => tokens(x).join(' ')).filter(Boolean) }
      for (const k of keys) { const t = tokens(k).join(' '); if (t && !KBMAP.has(t)) KBMAP.set(t, norm) }
    }
  }
  return KBMAP.get(label) || KBMAP.get(label.replace(/ /g, ''))
}
const ADULT_T = /\b(anal|anale|c-ring|cock ?ring|dildo|vibrator|butt ?plug|strap-on|bdsm|bondage|fetish|sex ?toy|sextoy|masturbat\w*|penis|erotic|sex doll)\b/i
// trading-card listings carry a set code: 'Ledger Shredder (SNC-046)', 'Jewelry Bonney (OP10-107)'
const TCG_RE = /\((?:[A-Z]{1,4}\d{0,2})-\d{2,4}\)|\b(starter deck|booster|foil|reprint|extended art)\b/i
const TCG_Q = /\b(cards?|tcg|ccg|mtg|magic|pokemon|pok[eé]mon|yugioh|yu-gi-oh|one piece|deck|booster|foil|lorcana|starter)\b/i
const ADULT_Q = /\b(adult|sex|sexy|erotic|lingerie|bdsm|fetish|vibrator|dildo|kink|intimate|condom|lube|harness|plug)\b/i
// 'tshirt' == 't shirt', 'esim' == 'e sim', 'giftcard' == 'gift card'
const sameCompound = (a: string, b: string) => a.replace(/ /g, '') === b.replace(/ /g, '')
// 'm2' -> 'm 2', '5g' stays (digits+letters are kept whole by the tokenizer; titles like 'M.2' index as 'm 2')
function splitAlnum(t: string): string {
  const m = /^([a-z]{1,3})(\d{1,2})$/.exec(t)
  return m ? `${m[1]} ${m[2]}` : ''
}

type Concept = { full: Map<string, number>; parts: Map<string, number>[]; words: number }

function buildConcepts(q: string, kbWhole?: KB, wholeLabel?: string, lang?: string): Concept[] {
  const idx = getIndex()
  const out: Concept[] = []
  const put = (m: Map<string, number>, t: string, w: number) => { if (!t) return; w = Math.min(1, w); if ((m.get(t) || 0) < w) m.set(t, w) }
  // translations keep their own weight: native-language matches rank first (XL_PIVOT, XL_FORM in lib/search/xlang.ts)
  const lift = (w: number) => (w >= 0.9 && w !== XL_PIVOT && Math.abs(w - 0.92) > 1e-6 ? 1 : w)
  const wordParts = (label: string, syn: boolean) => {
    const parts: Map<string, number>[] = []
    if (label.includes(' ')) {
      for (const w of label.split(' ')) {
        const m = new Map<string, number>([[w, 1]])
        const e = syn ? idx.expand(w, { lang, xlForms: true })[0] : undefined
        if (e && e.label === w) for (const [t, ww] of e.variants) put(m, t, sameCompound(t, w) ? 1 : lift(ww))
        put(m, splitAlnum(w), 1)
        for (const [t, ww] of xtVariants(w, XL_PIVOT)) put(m, t, ww)   // other-language titles + compounds (index-time ~terms)
        parts.push(m)
      }
    }
    return parts
  }
  if (kbWhole && wholeLabel) {
    // the whole query is a known thing: one concept = its own words + its members (+ generic synonyms unless dropSyn)
    const full = new Map<string, number>()
    put(full, wholeLabel, 1)
    for (const t of kbWhole.members || []) put(full, t, 0.98)
    if (!kbWhole.dropSyn) for (const c of idx.expand(wholeLabel, { lang, xlForms: true })) if (c.label === wholeLabel) for (const [t, w] of c.variants) put(full, t, sameCompound(t, c.label) ? 1 : lift(w))
    put(full, splitAlnum(wholeLabel), 1)
    if (!wholeLabel.includes(' ')) for (const [t, w] of xtVariants(wholeLabel, XL_PIVOT)) put(full, t, w)
    else put(full, '~' + wholeLabel, XL_PIVOT)
    const parts = wordParts(wholeLabel, !kbWhole.dropSyn)
    out.push({ full, parts, words: Math.max(1, parts.length) })
    return out
  }
  const expanded = idx.expand(q, { lang, xlForms: true })
  for (const c of expanded) {
    const full = new Map<string, number>()
    put(full, c.label, 1)
    for (const [t, w] of c.variants) put(full, t, sameCompound(t, c.label) ? 1 : lift(w))
    for (const t of kbFor(c.label)?.members || []) put(full, t, 0.98)
    put(full, splitAlnum(c.label), 1)
    if (!c.label.includes(' ')) for (const [t, w] of xtVariants(c.label, XL_PIVOT)) put(full, t, w)
    else put(full, '~' + c.label, XL_PIVOT)   // '~olive oil': one-word foreign titles (olijfolie, Olivenöl)
    const parts = wordParts(c.label, true)
    out.push({ full, parts, words: Math.max(1, parts.length) })
  }
  const labels = expanded.map(c => c.label)
  out.forEach((c, i) => { for (const [j, l] of labels.entries()) if (j !== i) c.full.delete(l) })
  return out
}

/** Typo fix before ranking: a query word (4+ letters, no digits) that no product title contains is replaced by the
 *  engine's closest known word ("hardwre" -> "hardware", "trezr" -> "trezor"). Deterministic; no AI. */
export async function correctQuery(q0: string, lang?: string): Promise<string> {
  const idx = getIndex()
  // sizes as the index writes them ('4,0 x 60 mm' -> '4x60mm'), model codes joined when the index has the joined form
  let q = specQuery(q0)
  const toks = tokens(q)
  if (q !== q0) q0 = q
  let changed = false
  const out: string[] = []
  // words of a known phrase in another language ('dárková karta', 'cartão presente') are not typos
  const content = toks.filter(t => !STOPWORDS.has(t))
  const inPhrase = new Set<string>()
  for (let i = 0; i + 1 < content.length; i++) {
    const bg = content[i] + ' ' + content[i + 1]
    if (xlHas(bg) || idx.translate.has(bg)) { inPhrase.add(content[i]); inPhrase.add(content[i + 1]) }
  }
  for (const t of toks) {
    if (t.length >= 4 && !/\d/.test(t) && !STOPWORDS.has(t) && !inPhrase.has(t) && !xtKnown(t)) {
      const shard = await loadInv(t)
      if (!shard[t]) {
        const e = idx.expand(t, { lang })[0]
        let best = '', bw = 0
        if (e) for (const [v, w] of e.variants) if (!v.includes(' ') && w >= 0.6 && w <= 0.85 && w > bw) { best = v; bw = w }
        if (best) { const sh = await loadInv(best); if (sh[best]) { out.push(best); changed = true; continue } }
      }
    }
    out.push(t)
  }
  return changed ? out.join(' ') : q0
}

type Scored = { id: number; shop: number; score: number; aff?: boolean; ord?: number; xl?: boolean }

function containsSeq(tt: string[], seq: string[]): number {
  if (!seq.length || seq.length > tt.length) return -1
  outer: for (let i = 0; i + seq.length <= tt.length; i++) {
    for (let j = 0; j < seq.length; j++) if (tt[i + j] !== seq[j]) continue outer
    return i
  }
  return -1
}

// Per-shop category profile (how many of its items sit under each taxonomy node), from nodes.json once per instance.
// Used as a product-type signal: a lamp shop's 'Ledger' sconce or a card shop's 'Ledger Shredder' isn't a Ledger.
type ShopProfile = { byShop: Map<number, Map<number, number>>; adult: Set<number>; nopath: Set<number> }
const PROFILE_S = perStore<{ p: Promise<ShopProfile> | null }>(() => ({ p: null }))
function shopProfile(meta: PsMeta): Promise<ShopProfile> {
  const slot = PROFILE_S()
  if (!slot.p) slot.p = (async () => {
    const byShop = new Map<number, Map<number, number>>(), adult = new Set<number>(), nopath = new Set<number>()
    // deploy-time profile (scripts/build-search-snapshot.ts), 30 KB instead of the 3 MB nodes.json
    try {
      const sp = await loadJson<{ s: string; adult: number[]; nopath: number[]; byShop: [number, number[]][] }>('shopprof.json')
      if (sp && sp.s === meta.builtAt) {
        for (const [si, flat] of sp.byShop) { const m = new Map<number, number>(); for (let k = 0; k < flat.length; k += 2) m.set(flat[k], flat[k + 1]); byShop.set(si, m) }
        for (const si of sp.adult) adult.add(si)
        for (const id of sp.nopath) nopath.add(id)
        return { byShop, adult, nopath }
      }
    } catch { /* fall back to nodes.json */ }
    try {
      const nodes = await loadJson<Record<string, number[]>>('nodes.json')
      const starts = meta.shops.map(s => s.start)
      for (const [nk, ids] of Object.entries(nodes)) {
        const n = +nk
        for (const id of ids) {
          let lo = 0, hi = starts.length - 1
          while (lo < hi) { const m = (lo + hi + 1) >> 1; if (starts[m] <= id) lo = m; else hi = m - 1 }
          let mm = byShop.get(lo); if (!mm) { mm = new Map(); byShop.set(lo, mm) }
          mm.set(n, (mm.get(n) || 0) + 1)
        }
      }
      for (const [i, mm] of byShop) { const c = mm.get(0) || 0; if (c >= 50 && c / Math.max(1, meta.shops[i].count) >= 0.5) adult.add(i) }
    } catch { slot.p = null }
    return { byShop, adult, nopath }
  })()
  return slot.p
}

/** Ranking needs only title / shop / node / flags: read the deploy-time rank/<i>.json copy (1/3 the bytes of p/<i>.json)
 *  when its stamp matches the index, else the full shard. Returned in the Rec layout the ranker reads. */
const RANK_OK_S = perStore(() => new Map<number, boolean>())
async function loadRankShard(si: number, meta: PsMeta): Promise<Rec[]> {
  const RANK_OK = RANK_OK_S()
  if (RANK_OK.get(si) !== false) {
    try {
      const key = `${root() === 'ps' ? '' : root() + ':'}rank:${si}`
      const c = cache()
      if (c.has(key)) return c.get(key) as Rec[]
      const raw = await loadJson<{ s: string; r: (0 | [string, number, number, number, number, number])[] }>(`rank/${si}.json`)
      if (raw && raw.s === meta.builtAt && Array.isArray(raw.r)) {
        const out = raw.r.map(x => (x ? [x[0], x[1] ? '1' : '', '', x[2] ? '1' : '', '', '', x[3], x[4], x[5]] as unknown as Rec : (null as unknown as Rec)))
        c.set(key, out); c.delete(root() === 'ps' ? `rank/${si}.json` : `${root()}/rank/${si}.json`); RANK_OK.set(si, true)
        return out
      }
    } catch { /* fall through */ }
    RANK_OK.set(si, false)
  }
  return loadShard(si)
}
async function loadRankRecords(ids: number[], meta: PsMeta): Promise<Map<number, Rec>> {
  const groups = new Map<number, number[]>()
  for (const id of ids) { const si = Math.floor(id / meta.shardSize); let g = groups.get(si); if (!g) { g = []; groups.set(si, g) } g.push(id) }
  const out = new Map<number, Rec>()
  await Promise.all([...groups.entries()].map(async ([si, gids]) => {
    const shard = await loadRankShard(si, meta)
    for (const id of gids) { const rec = shard[id - si * meta.shardSize]; if (rec) out.set(id, rec) }
  }))
  return out
}

async function rankProducts(q: string, meta: PsMeta, allowed: Set<string>, hitF: Map<string, number>, nodeW: Map<number, number>, T: SearchTiming = {}, need = 160, lang?: string, only?: Set<number> | null): Promise<Scored[]> {
  let t0 = nowMs()
  const lap = (k: string) => { const t = nowMs(); T[k] = (T[k] || 0) + (t - t0); t0 = t }
  const isBroad = nodeW.size > 0
  const allToks = tokens(q)
  const soft = allToks.filter(t => SOFT_TERMS.has(t))
  // 'bitcoin book' / 'bitcoin poster' / 'bitcoin hoodie' = something ABOUT bitcoin; 'bitcoin miner' = a bitcoin thing itself
  const softTopic = soft.length > 0 && allToks.some(t => SOFT_TOPIC.has(t))
  const content = allToks.filter(t => !STOPWORDS.has(t))
  const qToks = content.length ? content : allToks
  const qt = new Set(allToks)
  const wholeLabel = qToks.join(' ')
  const kb = kbFor(wholeLabel)
  const concepts = buildConcepts(q, kb, wholeLabel, lang)
  lap('concepts')
  const kbNodes = kb?.nodes || []
  const notWith = new Set((kb?.notWith || []).flatMap(w => tokens(w)))
  const accAfter = new Set((kb?.accAfter || []).flatMap(w => tokens(w)))
  const boost = new Set((kb?.boost || []).flatMap(w => tokens(w)))
  const demote = new Set((kb?.demote || []).flatMap(w => tokens(w)))
  const adultOk = ADULT_Q.test(q) || adultIntent(q)
  const tcgOk = TCG_Q.test(q)
  const kbFood = kbNodes.some(p => p === 'food' || p.startsWith('food/')), kbFashion = kbNodes.some(p => p === 'fashion' || p.startsWith('fashion/'))
  const profile = await shopProfile(meta)
  lap('profile')
  const adultShop = adultOk ? new Set<number>() : profile.adult
  const idxT = getIndex()
  const nodeName = (n: number) => (n >= 0 ? idxT.taxo[n] || '' : '')
  const inPrefixes = (n: number, pres: string[]) => { const nm = nodeName(n); return pres.some(p => nm === p || nm.startsWith(p + '/')) }
  // share of a shop's catalogue filed under the thing's categories (memoised per query)
  const shopFit = new Map<number, number>()
  const fitOf = (si: number) => {
    let v = shopFit.get(si)
    if (v === undefined) {
      const mm = profile.byShop.get(si); let hit = 0
      if (mm) for (const [n, c] of mm) if (inPrefixes(n, kbNodes)) hit += c
      v = mm ? hit / Math.max(1, meta.shops[si]?.count || 1) : 1
      shopFit.set(si, v)
    }
    return v
  }
  const kbThing = new Set<string>()
  for (const m of kb?.members || []) for (const w of m.split(' ')) if (w.length > 2 && !/^\d/.test(w)) kbThing.add(w)
  // a query that is itself a known thing ('keyboard') is not an accessory search, even if the word is an accessory of something else
  const accWordQ = qToks.some(t => ACCESSORY_TERMS.has(t) || ACC_EXTRA.has(t)) || QUERY_ACC_RE.test(q)
  const wantsAcc = !kb && accWordQ
  const accThing = !!kb && accWordQ // the thing is itself an accessory word: index-time accessory flags don't apply
  const wantsMerch = qToks.some(t => MERCH_TERMS.has(t))
  const nC = concepts.length
  if (!nC) return []

  // slot layout: per concept [full, part0, part1, ...]
  const slotBase: number[] = []
  let nSlots = 0
  for (const c of concepts) { slotBase.push(nSlots); nSlots += 1 + c.parts.length }
  const termSlots = new Map<string, { slot: number; w: number }[]>()
  concepts.forEach((c, ci) => {
    const add = (t: string, slot: number, w: number) => { const L = termSlots.get(t) || []; L.push({ slot, w }); termSlots.set(t, L) }
    for (const [t, w] of c.full) add(t, slotBase[ci], w)
    c.parts.forEach((m, pi) => { for (const [t, w] of m) add(t, slotBase[ci] + 1 + pi, w) })
  })
  lap('setup')
  const postings = new Map<string, number[]>()
  await Promise.all([...termSlots.keys()].map(async t => {
    const shard = await loadInv(t)
    if (shard[t]) postings.set(t, shard[t])
  }))
  const acc = new Map<number, Float32Array>()
  for (const [t, ids] of postings) {
    const slots = termSlots.get(t)!
    for (const id of ids) {
      let a = acc.get(id)
      if (!a) { a = new Float32Array(nSlots); acc.set(id, a) }
      for (const { slot, w } of slots) if (a[slot] < w) a[slot] = w
    }
  }
  const wordsTotal = concepts.reduce((n, c) => n + c.words, 0)
  type Ev = { value: number; matched: boolean; exact: boolean; words: number; full: boolean }
  const evalConcept = (a: Float32Array, ci: number): Ev => {
    const c = concepts[ci], b = slotBase[ci]
    if (a[b] > 0) return { value: a[b], matched: true, exact: a[b] >= 0.97, words: c.words, full: a[b] >= 0.999 }
    if (c.parts.length) {
      let mn = 1, sum = 0, n = 0, ex = true
      for (let k = 0; k < c.parts.length; k++) { const v = a[b + 1 + k]; if (v > 0) { n++; sum += v } mn = Math.min(mn, v); if (v < 0.97) ex = false }
      if (n === c.parts.length) return { value: mn * 0.95, matched: true, exact: ex, words: c.words, full: false }
      return { value: (sum / c.parts.length) * 0.5, matched: false, exact: false, words: n, full: false }
    }
    return { value: 0, matched: false, exact: false, words: 0, full: false }
  }

  const minFrac = isBroad ? 0.45 : 0.5
  const cand: [number, Ev[]][] = []
  for (const [id, a] of acc) {
    const evs = concepts.map((_, ci) => evalConcept(a, ci))
    const words = evs.reduce((n, e) => n + e.words, 0)
    if (words / wordsTotal >= minFrac) cand.push([id, evs])
  }
  if (isBroad) {
    try {
      const nodeMap = await loadJson<Record<string, number[]>>('nodes.json')
      const zero = concepts.map(() => ({ value: 0, matched: false, exact: false, words: 0, full: false }))
      const have = new Set(cand.map(c => c[0]))
      for (const n of nodeW.keys()) for (const id of nodeMap[String(n)] || []) if (!have.has(id)) { have.add(id); cand.push([id, zero]) }
    } catch { /* nodes optional */ }
  }

  lap('postings')
  // Early termination (exact for everything above the cut): order candidates by the best tier they could reach
  // (all words exact -> 6, all concepts via synonyms -> 4, partial -> 2/1), then by how relevant their shop is,
  // and score them in batches. Stop once `need` scored items sit in tiers no unscored candidate can reach, or -
  // inside one huge tier ('art': 9.7k exact titles) - once 4000 were scored and `need` of them are in that tier.
  const allowedIdx = new Set<number>()
  meta.shops.forEach((sh, i) => { if (allowed.has(sh.id)) allowedIdx.add(i) })
  type Item = { id: number; evs: Ev[]; ub: number; hf: number }
  const items: Item[] = []
  for (const [id, evs] of cand) {
    const si = shopIndexForId(id, meta.shops)
    if (si < 0 || !allowedIdx.has(si) || profile.nopath.has(id) || (only && !only.has(id))) continue
    const all = evs.every(e => e.matched)
    const ub = all ? (evs.every(e => e.exact) ? 6 : 4) : isBroad ? 2 : 1
    items.push({ id, evs, ub, hf: hitF.get(meta.shops[si].id) || 0 })
  }
  items.sort((x, y) => y.ub - x.ub || y.hf - x.hf || x.id - y.id)
  T.cand = items.length
  lap('order')
  // the words that count as "the thing" in a title: query words + words of every whole-concept variant
  const thingWords = new Set<string>(qToks)
  for (const c of concepts) for (const t of c.full.keys()) for (const w of t.split(' ')) if (!kb || !kb.members?.includes(t) || kbThing.has(w)) thingWords.add(w)
  // query intent from the data: which categories hold the exact matches of shops that are about this query.
  // Curated kb.nodes win; this only nudges inside a tier.
  let autoPref: number[] = []
  const recs = await loadRankRecords(items.slice(0, 1500).map(x => x.id), meta)
  lap('records')
  if (!kbNodes.length) {
    const w = new Map<number, number>()
    let tot = 0, strong = 0
    for (const { id, evs } of items.slice(0, 1500)) {
      if (!evs.every(e => e.matched && e.exact)) continue
      const r = recs.get(id); if (!r) continue
      const n = r[7] >= 0 ? r[7] % 100 : -1; if (n < 0) continue
      const f = hitF.get(meta.shops[r[6]]?.id || '') || 0
      w.set(n, (w.get(n) || 0) + f + 0.02); tot += f + 0.02; if (f >= 0.3) strong += f
    }
    if (strong >= 2) autoPref = [...w.entries()].filter(([, v]) => v / tot >= 0.2).map(([n]) => n)
  }
  const affMemo = new Map<number, boolean>()
  const affShop = (si: number) => {
    let v = affMemo.get(si)
    if (v === undefined) { const sh = meta.shops[si]; v = !!sh && hasAffiliate(sh.id, sh.base); affMemo.set(si, v) }
    return v
  }
  const xlQC = qToks.length === 1 ? xtConcept(qToks[0]) : ''
  const scored: Scored[] = []
  let pos = 0
  const scoreOne = (id: number, evs: Ev[], rec: Rec | undefined) => {
    if (!rec || !rec[1]) return
    const shop = meta.shops[rec[6]]
    if (!shop || !allowed.has(shop.id)) return
    const title = rec[0] || ''
    const flags = rec[8] || 0
    const node = rec[7] >= 0 ? rec[7] % 100 : -1
    const tt = tokens(title)
    const ttSet = new Set(tt)
    const inNode = isBroad && node >= 0 && nodeW.has(node)
    const allReq = evs.every(e => e.matched)
    const exact = allReq && evs.every(e => e.exact)
    const frac = evs.reduce((n, e) => n + e.value, 0) / nC
    const anyMatch = evs.some(e => e.value > 0)
    const phrase = exact && (qToks.length <= 1 ? true : containsSeq(tt, qToks) >= 0 || (nC === 1 && evs[0].full))
    // where "the thing" sits in the title (head-noun checks)
    let first = -1, last = -1, qFirst = -1
    for (let i = 0; i < tt.length; i++) {
      if (thingWords.has(tt[i])) { if (first < 0) first = i; last = i }
      if (qFirst < 0 && qt.has(tt[i])) qFirst = i
    }
    let isAcc = !wantsMerch && tt.some(t => MERCH_TERMS.has(t) && !qt.has(t)) // merch is never the thing (a 'Keyboards' shirt)
    if (!wantsAcc && !isAcc) {
      const head = qFirst >= 0 ? qFirst : first
      const forBefore = head > 0 && tt.slice(Math.max(0, head - 5), head).some(t => FOR_WORDS.has(t))
      // "X <accessory noun>" after any mention of the thing ("Laptop Backpack for 15.6 Laptops", "Watch Box")
      let nounAfter = false
      for (let i = 0; i + 1 < tt.length && !nounAfter; i++) {
        if (!thingWords.has(tt[i]) || thingWords.has(tt[i + 1]) || qt.has(tt[i + 1])) continue
        if (AFTER_ACC.has(tt[i + 1]) || accAfter.has(tt[i + 1])) nounAfter = true
      }
      const extraAcc = !accThing && tt.some(t => (ACC_EXTRA.has(t) || ACCESSORY_TERMS.has(t)) && !qt.has(t))
      const flagAcc = !accThing && !!(flags & 1)
      const spec = notWith.size > 0 && tt.some(t => notWith.has(t) && !qt.has(t))
      isAcc = forBefore || nounAfter || extraAcc || flagAcc || spec
    }
    let tier: number
    if (allReq) {
      tier = isAcc ? 3 : phrase ? 6 : exact ? 5 : 4
      // matched only through a translation (XL_PIVOT): after the titles in the query's own language
      if (tier === 6 && evs.some(e => !e.full && e.value < 0.979)) tier = 5
      // broad words ("coffee", "food"): a title match filed under another category ("Coffee Compost") drops below
      // the asked-for category's own items with the same words
      if (isBroad && !inNode && !isAcc) tier = node >= 0 ? Math.min(tier, 4) : Math.min(tier, 5)
      // known thing filed in an unrelated category: MTG 'Ledger Shredder', 'Gold Miner' pendant, 'Node' hoodie
      if (kb?.strict && kbNodes.length && node >= 0 && !inPrefixes(node, kbNodes)) tier = Math.min(tier, 3)
      // ...or not filed at all, in a shop that has nothing to do with the query (card game 'Ledger Shredder', 'Golden Honey' bikini)
      if (kb?.strict && kbNodes.length && (hitF.get(shop.id) || 0) < 0.1 && (node < 0 || fitOf(rec[6]) < 0.03)) tier = Math.min(tier, 3)
      // the shop's own category as a type signal: 'Golden Honey' bikini in an apparel shop, 'Bitcoin Miner' blend at a roaster
      const cat = (shop as { category?: string }).category?.toLowerCase() || ''
      if (kb?.strict && kbNodes.length && ((cat === 'apparel' && !kbFashion) || (cat.startsWith('food') && !kbFood))) tier = Math.min(tier, 3)
      // a trading card named after the thing ('Ledger Shredder (SNC-046)') unless cards were asked for
      if (!tcgOk && TCG_RE.test(title)) tier = Math.min(tier, 3)
    } else if (inNode) tier = isAcc ? 0 : 2
    else if (anyMatch) tier = isAcc ? 0 : 1
    else return // filed outside the asked-for category, no title match
    // translated match (the query word is not in the title): music-release listings ('SHED - Killer ((CD))') are no 'tuinhuis'
    const literal = qToks.every(t => ttSet.has(t))
    if (tier >= 4 && !literal && MUSIC_MARK_RE.test(title) && !qt.has('cd') && !qt.has('vinyl') && !qt.has('lp') && !qt.has('album')) tier = Math.min(tier, 3)
    // a strong translated match: the title's name starts or ends with the translated thing ('Houtdraadbout 8x50mm', 'Holzschrauben T30')
    let xl = false
    if (tier === 5 && qToks.length === 1 && !literal && xlQC) {
      const name = tokens(title.split(/\s[|\-\u2013\u2014:]\s|[,(|]/)[0] || title)
      if (name.length && (name.length <= 3 || xtConcept(name[0]) === xlQC || xtConcept(name[name.length - 1]) === xlQC)
          && name.some(t => t !== qToks[0] && xtConcept(t) === xlQC)) xl = true
    }
    let s = allReq ? frac : tier === 2 ? 0.6 * (nodeW.get(node) || 1) * Math.max(0.5, frac + 0.5) : frac * frac
    s *= 0.7 + 0.3 * (hitF.get(shop.id) || 0)
    if (flags & 2) s *= 0.7 // collection page
    s *= 1 - Math.min(0.25, title.length / 400)
    if (soft.length) {
      // 'bitcoin book': books about bitcoin first (also 'The Bitcoin Standard' filed under books), then other books (only lowers a tier, so the early-termination bound holds)
      if (soft.some(t => ttSet.has(t)) || BTC_T.test(title)) s *= 2
      else if (softTopic && allReq && tier > 2) tier = 2
    }
    if (!rec[3]) s *= 0.85 // no price on the listing
    if (inNode && allReq) s *= 1.1
    if (phrase && first === 0) s *= 1.03
    if (NAV_TITLE_RE.test(title)) s *= 0.6 // 'Learn more — ...', 'Browse all ...' info pages
    // adult items only when asked for: below every normal product of the same match
    if (!adultOk && (node === 0 || adultShop.has(rec[6]) || ADULT_T.test(title))) { tier = Math.min(tier, 1); s *= 0.3 }
    let offNode = false // filed outside the category the query points at: never lifted by the affiliate tie-break
    if (node >= 0) {
      const pref = kbNodes.length ? inPrefixes(node, kbNodes) : autoPref.length ? autoPref.includes(node) : null
      if (pref === true) s *= 1.15
      else if (pref === false) { s *= 0.75; offNode = true }
    }
    if (boost.size && tt.some(t => boost.has(t))) s *= 1.4
    if (demote.size && tt.some(t => demote.has(t) && !qt.has(t))) s *= 0.3
    scored.push({ id, shop: rec[6], score: tier * 10 + Math.min(9.9, s * 5), ...(tier >= 5 && !offNode && affShop(rec[6]) ? { aff: true } : {}), ...(xl ? { xl: true } : {}) })
  }
  let batchRecs = recs
  while (pos < items.length) {
    const end = Math.min(items.length, pos + (pos === 0 ? 1500 : 2500))
    if (pos > 0) { lap('score'); batchRecs = await loadRankRecords(items.slice(pos, end).map(x => x.id), meta); lap('records') }
    for (let i = pos; i < end; i++) scoreOne(items[i].id, items[i].evs, batchRecs.get(items[i].id))
    pos = end
    if (pos >= items.length) break
    const nextUB = items[pos].ub
    let sure = 0, same = 0
    for (const x of scored) { if (x.score >= (nextUB + 1) * 10) sure++; if (x.score >= nextUB * 10) same++ }
    if (sure >= need) break
    if (pos >= 4000 && same >= need) break
    if (pos >= 12000) break
  }
  T.scored = pos
  lap('score')
  // Affiliate tie-break (x1.04, see lib/affiliates.ts): only an item of a shop with an affiliate entry, only in tier 5-6
  // (every query word in the title, not an accessory) and only when it already scores within 8% of the best item of
  // its own tier. It can pass an almost equally good item, never a weaker match, and never crosses a tier.
  if (scored.some(x => x.aff)) {
    const tmax = new Map<number, number>()
    for (const x of scored) { const t = Math.floor(x.score / 10); if (t >= 5) tmax.set(t, Math.max(tmax.get(t) || 0, x.score - t * 10)) }
    for (const x of scored) {
      if (!x.aff) continue
      const t = Math.floor(x.score / 10), w = x.score - t * 10
      if (w >= 0.9 * (tmax.get(t) || 10)) x.ord = t * 10 + Math.min(9.99, w * AFFILIATE_RANK_MULT)
    }
  }
  // x.ord only decides the order; x.score stays the plain relevance so the shop-variety rules below judge items on real relevance
  scored.sort((a, b) => (b.ord ?? b.score) - (a.ord ?? a.score) || a.id - b.id)
  const dv = diversifyTiered(scored)
  // candidates never scored (below the cut): kept in candidate order so totals and deep pages stay complete
  for (let i = pos; i < items.length; i++) dv.push({ id: items[i].id, shop: shopIndexForId(items[i].id, meta.shops), score: -1 })
  lap('sortdiv')
  return dv
}

/** Shop variety without hurting relevance: at most 3 items per shop in the top 10, 5 in the top 20, 8 in the top 40,
 *  12 in the top 120. When a shop is at its cap, the next item comes from another shop in the same tier, or one tier
 *  lower (never crossing from products into accessories / partial matches). If nothing qualifies, relevance wins. */
function diversifyTiered(sorted: Scored[]): Scored[] {
  const HEAD = 120, POOL = 6000
  const pool = sorted.slice(0, POOL), tail = sorted.slice(POOL)
  // per-shop queues (already in score order)
  const queues = new Map<number, Scored[]>()
  for (const r of pool) { let L = queues.get(r.shop); if (!L) { L = []; queues.set(r.shop, L) } L.push(r) }
  const ptr = new Map<number, number>()
  const taken = new Set<Scored>()
  const head = (shop: number) => { const q = queues.get(shop)!; let p = ptr.get(shop) || 0; while (p < q.length && taken.has(q[p])) p++; ptr.set(shop, p); return q[p] }
  const out: Scored[] = []
  const count = new Map<number, number>()
  const xlQ = new Map<number, Scored[]>()
  for (const r of pool) if (r.xl) { let L = xlQ.get(r.shop); if (!L) { L = []; xlQ.set(r.shop, L) } L.push(r) }
  const xlShops = new Set(xlQ.keys()), xlUsed = new Set<number>(), xlLeft = new Map([...xlQ].map(([k, v]) => [k, v.length]))
  const xlHead = (shop: number) => xlQ.get(shop)!.find(r => !taken.has(r))
  const capAt = (n: number) => (n < 10 ? 3 : n < 20 ? 5 : n < 40 ? 8 : 12)
  let gi = 0
  while (out.length < HEAD) {
    while (gi < pool.length && taken.has(pool[gi])) gi++
    if (gi >= pool.length) break
    const top = pool[gi]
    let pick = top
    const cap = capAt(out.length)
    // other-language shops: slots 14, 16, 18, 20, 22, then every 3rd, up to 40 (the first 12 are untouched) goes to a strong translated match (one per shop first, shops with
    // the most such items first) while the next item is still an English/native exact match
    if (out.length >= 13 && out.length < 40 && (out.length <= 21 ? (out.length - 13) % 2 === 0 : (out.length - 21) % 3 === 0) && !top.xl && Math.floor(top.score / 10) >= 6 && xlShops.size) {
      let bs = -1, bn = -1
      for (const shop of xlShops) {
        if ((count.get(shop) || 0) >= cap) continue
        const h = xlHead(shop); if (!h) continue
        const n = xlLeft.get(shop) || 0, used = xlUsed.has(shop) ? 1 : 0
        const key = -used * 1000 + Math.min(n, 50)
        if (bs < 0 || key > bn) { bs = shop; bn = key }
      }
      if (bs >= 0) { pick = xlHead(bs)!; xlUsed.add(bs); xlLeft.set(bs, (xlLeft.get(bs) || 1) - 1) }
    }
    if (pick === top && (count.get(top.shop) || 0) >= cap) {
      const tier = Math.floor(top.score / 10), within = top.score - tier * 10
      const minTier = tier === 6 ? 5 : tier // phrase -> non-adjacent exact only; never into synonyms / accessories
      let best: Scored | null = null
      for (const shop of queues.keys()) {
        if (shop === top.shop || (count.get(shop) || 0) >= cap) continue
        const h = head(shop)
        if (h && (!best || h.score > best.score)) best = h
      }
      if (best) {
        const bt = Math.floor(best.score / 10)
        // only a comparably strong item from another shop takes the slot (no junk for variety's sake)
        if (bt >= minTier && best.score - bt * 10 >= (bt === tier ? 0.5 : 0.6) * within) pick = best
      }
    }
    taken.add(pick)
    out.push(pick)
    count.set(pick.shop, (count.get(pick.shop) || 0) + 1)
    // keep per-shop pointer in sync when the global top was taken from its queue
  }
  const rest = pool.filter(r => !taken.has(r))
  return out.concat(rest, tail)
}

export type SearchTiming = Record<string, number>
type RankMemo = Map<string, { ordered: Scored[]; scored: number; complete: boolean }>
const gm = globalThis as unknown as { __rankMemo?: RankMemo }
const gmEs = { m: null as RankMemo | null }
function rankMemo(): RankMemo {
  if (root() !== 'ps') { if (!gmEs.m) gmEs.m = new Map(); return gmEs.m }
  if (!gm.__rankMemo) gm.__rankMemo = new Map(); return gm.__rankMemo
}
const nowMs = () => performance.now()
export async function searchCatalog(opts: CatalogQuery & { shopId?: string; offset?: number } = {}): Promise<CatalogPage> {
  const T: SearchTiming = {}
  let t0 = nowMs()
  const lap = (k: string) => { const t = nowMs(); T[k] = (T[k] || 0) + (t - t0); t0 = t }
  const meta = await loadMeta()
  lap('meta')
  const q = (opts.q || '').trim()
  const page = Math.max(1, opts.page || 1)
  const limit = Math.min(100, Math.max(1, opts.limit || 40))
  const filters = {
    country: opts.country || 'all',
    payment: opts.payment || 'all',
    category: canonCategoryParam(opts.category),
    ships: opts.ships || 'all',
    shipu: opts.shipu === '0' ? '0' : '',
  }
  const shopId = opts.shopId || ''
  const catOnly = (filters.category !== 'all' && !isAdultCategory(filters.category) && !shopId) ? await categoryProductIds(meta, filters.category) : null
  const allowed = new Set(meta.shops.filter(s => shopOk(s, filters, shopId, !!catOnly)).map(s => s.id))
  const shopByIndex = meta.shops
  const shopIndexOf = new Map(meta.shops.map((s, i) => [s.id, i]))
  const sortHint = opts.sort || 'relevance'
  const seed = (typeof opts.seed === 'number' && Number.isFinite(opts.seed))
    ? Math.floor(opts.seed)
    : browseHourSeed()

  let ordered: { id: number; shop: number; score: number }[] = []
  // Default feeds and generic searches leave adult products out; an adult-intent query, the Adult
  // category or a shop's own page shows them (the maintainer, 2026-11-30).
  const catSel = (filters.category || 'all').toLowerCase()
  const hideAdult = !shopId && catSel === 'all' && !adultIntent(q)
  const adultExcl = hideAdult ? await adultAllIds(meta) : undefined

  if (q) {
    // ranked ids per (query, filters) stay in memory per instance (index stamp in the key): repeat queries and
    // the next pages of a query skip ranking entirely
    const need = Math.max(160, page * limit + 40)
    const lang = (opts.lang || '').toLowerCase()
    const key = `${meta.builtAt}|${q.toLowerCase()}|${lang}|${filters.country}|${filters.payment}|${filters.category}|${filters.ships}|${filters.shipu}|${shopId}|${hideAdult ? 'na' : 'a'}`
    const hit = rankMemo().get(key)
    if (hit && (hit.scored >= need || hit.complete)) {
      rankMemo().delete(key); rankMemo().set(key, hit) // LRU touch
      ordered = hit.ordered
      T.memo = 1
      lap('memo')
    } else {
      const idx = await ensureIndex()
      lap('index')
      const qq = await correctQuery(q, lang) // 'hardwre wallet' -> 'hardware wallet'
      lap('correct')
      const nodeW = idx.broadNodes(qq, lang)
      const filter = makeFilter(filters.country, 'all', catOnly ? 'all' : filters.category, filters.payment)
      const hits = idx.search(qq, { filter, lang })
      const hitF = new Map<string, number>()
      const top = hits.reduce((m, h) => Math.max(m, h.score), 0) || 1
      for (const h of hits) hitF.set(h.doc.id, h.score / top)
      lap('shops')
      ordered = await rankProducts(qq, meta, allowed, hitF, nodeW, T, need, lang, catOnly)
      if (adultExcl) ordered = ordered.filter(o => !adultExcl.has(o.id))
      t0 = nowMs()
      const scored = ordered.findIndex(o => o.score < 0)
      const m = rankMemo()
      m.set(key, { ordered, scored: scored < 0 ? ordered.length : scored, complete: scored < 0 })
      while (m.size > 150) m.delete(m.keys().next().value as string)
    }
  } else {
    if (sortHint === 'relevance' && !shopId) {
      ordered = await browseOrderedIds(meta, allowed, seed, adultExcl, catOnly, filters.category.toLowerCase())
    } else {
      // Shop page, or a non-relevance sort: catalog order (collections skipped).
      const ids: { id: number; shop: number; score: number }[] = []
      for (const shop of meta.shops) {
        if (!allowed.has(shop.id)) continue
        const start = shop.start + (shop.catn || 0)
        const end = shop.start + shop.count
        for (let id = start; id < end; id++) { if (catOnly && !catOnly.has(id)) continue; ids.push({ id, shop: shopIndexOf.get(shop.id) ?? 0, score: 0 }) }
      }
      ordered = adultExcl ? ids.filter(o => !adultExcl.has(o.id)) : ids
    }
  }

  // price / stock filters may need money + records; apply stock after hydrate of a window?
  // For stock/price we need the record. If filters/sort require it, use money.json.
  const sort = opts.sort || 'relevance'
  const needMoney = sort === 'price-asc' || sort === 'price-desc' || !!(opts.min && opts.min.trim()) || !!(opts.max && opts.max.trim())
  const inStockOnly = !!opts.inStockOnly

  if (inStockOnly || needMoney) {
    const recs = await loadRecords(ordered.map(o => o.id), meta)
    if (inStockOnly) {
      ordered = ordered.filter(o => {
        const r = recs.get(o.id)
        return r && (r[5] === 'in' || r[5] === 'preorder')
      })
    }
    if (needMoney) {
      const { parseAmount } = await import('@/lib/money')
      const lo = opts.min?.trim() ? parseAmount(opts.min) : null
      const hi = opts.max?.trim() ? parseAmount(opts.max) : null
      const rates = opts.rates || null
      const usdOf = (r: Rec): number | null => {
        if (!rates) return parseAmount(r[3])
        const n = parseAmount(r[3])
        const cur = (r[4] || '').toUpperCase()
        if (n == null || !cur) return null
        const per = rates[cur], usd = rates.USD
        if (!per || !usd) return null
        return (n / per) * usd
      }
      if (lo != null || hi != null) {
        ordered = ordered.filter(o => {
          const r = recs.get(o.id); if (!r) return false
          const u = usdOf(r)
          if (u == null) return false
          if (lo != null && u < lo) return false
          if (hi != null && u > hi) return false
          return true
        })
      }
      if (sort === 'price-asc' || sort === 'price-desc') {
        const dir = sort === 'price-asc' ? 1 : -1
        ordered = [...ordered].sort((a, b) => {
          const ra = recs.get(a.id), rb = recs.get(b.id)
          const ua = ra ? usdOf(ra) : null, ub = rb ? usdOf(rb) : null
          if (ua == null && ub == null) return 0
          if (ua == null) return 1
          if (ub == null) return -1
          return (ua - ub) * dir
        })
      }
    }
  }
  if (sort === 'name') {
    const recs = await loadRecords(ordered.map(o => o.id), meta)
    ordered = [...ordered].sort((a, b) => {
      const ta = recs.get(a.id)?.[0] || '', tb = recs.get(b.id)?.[0] || ''
      return ta.localeCompare(tb)
    })
  } else if (sort === 'new') {
    const created = new Map(meta.shops.map((s, i) => [i, Date.parse(s.createdAt || '') || 0]))
    ordered = [...ordered].sort((a, b) => (created.get(b.shop) || 0) - (created.get(a.shop) || 0))
  }

  // Adult products stay in search, but not under Apparel or other ordinary category filters.
  // Selecting Adult lists adult-node products (including items at mixed shops, e.g. condoms).
  const catl = (filters.category || 'all').toLowerCase()
  if (catl !== 'all' && !shopId) {
    const adultIds = await adultAllIds(meta)
    ordered = catl === 'adult'
      ? ordered.filter(o => adultIds.has(o.id))
      : ordered.filter(o => !adultIds.has(o.id))
  }

  // sold-out last (need stock; skip full hydrate by reading records for all when already loaded... 
  // For the common relevance path, push sold-out down would require all records. Skip global sold-out
  // reorder here; the page hydrate can sink sold-out within the page. For correctness of "total", ok.
  // category facets for the result set (precomputed per-product index, tools/build_facets.py -> ps/pf)
  let facetViews: CatalogPage['facets']
  let facetActive: CatalogPage['facetActive']
  if (opts.withFacets && !(opts.store === 'esim')) {
    const fr = await applySearchFacets(ordered, opts.facets || new Map(), opts.units || 'metric')
    ordered = fr.ordered
    facetViews = fr.facets
    facetActive = fr.active
    lap('facets')
  }

  // Visitor ships-to default order (no-query relevance feed only): known-yes shops first, unknown after;
  // EU visitors see EU-based shops first within each. Query results keep relevance order.
  const shipCC = (filters.ships || '').toUpperCase()
  if (!q && sort === 'relevance' && !shopId && isCountryCode(shipCC)) {
    const tierOf = new Map<number, number>()
    ordered = orderByShipTier(ordered, o => {
      let t = tierOf.get(o.shop)
      if (t === undefined) {
        const shop = shopByIndex[o.shop]
        t = shipTier(shipCC, shipState(shop?.id || '', shipCC), shop?.countryCode)
        tierOf.set(o.shop, t)
      }
      return t
    })
  }
  // 2026-12-04: on a shop page (server-rendered first grid), within the page's ordering, products without an
  // image go after those with one. Stable; nothing is removed. Mirrors the shop-filters API (sf.im).
  if (shopId && ordered.length > 1) {
    const allRecs = await loadRecords(ordered.map(o => o.id), meta)
    const hasImg = (id: number) => { const r = allRecs.get(id); return !!(r && r[2]) }
    const withImg = ordered.filter(o => hasImg(o.id))
    if (withImg.length && withImg.length < ordered.length) ordered = withImg.concat(ordered.filter(o => !hasImg(o.id)))
  }
  const total = ordered.length
  const start = opts.offset != null ? Math.max(0, Math.floor(opts.offset)) : (page - 1) * limit
  const pageIds = ordered.slice(start, start + limit)
  lap('filters')
  const recs = await loadRecords(pageIds.map(o => o.id), meta)
  let products = pageIds.map(o => {
    const rec = recs.get(o.id)
    const shop = rec ? shopByIndex[rec[6]] : undefined
    if (!rec || !shop) return null
    return recToPublic(rec, shop, meta.prefixes)
  }).filter((p): p is PublicProduct => !!p)
  products = [...products].sort((a, b) => Number(a.stock === 'out') - Number(b.stock === 'out'))
  if (isCountryCode(filters.ships)) {
    // tell the card how the shop matched the selected country (country list / region only / worldwide / home country)
    products = products.map(p => {
      const d = docOf(p.shop.id)
      const m = d ? shopShipsTo(filters.ships, { shopId: p.shop.id, ship: d.ship, shipsTo: d.shipsTo, countryCode: d.country?.code }) : null
      return m && m.level !== 'unknown' ? { ...p, shop: { ...p.shop, shipMatch: { ...m, cc: filters.ships } } } : p
    })
  }

  const seedOut = (!q && sortHint === 'relevance' && !shopId) ? seed : undefined
  lap('page')
  return { products, total, page, limit, hasMore: start + limit < total, ...(seedOut != null ? { seed: seedOut } : {}), timing: T,
    ...(facetViews ? { facets: facetViews, facetActive } : {}) }
}

export async function shopCatalogPage(shopId: string, page = 1, limit = 40): Promise<CatalogPage> {
  return searchCatalog({ shopId, page, limit, q: '', sort: 'relevance' })
}

export type EsimMeta = PsMeta & { esimShops?: string[]; esimProductCount?: number }
export async function loadEsimMeta(): Promise<EsimMeta | null> {
  try { return await withStore('es', () => loadMeta()) as EsimMeta } catch { return null }
}
async function esimHasShop(shopId: string): Promise<boolean> {
  const m = await loadEsimMeta()
  return !!m && m.shops.some(s => s.id === shopId && s.count > 0)
}

/** One shop's products across both stores: main products first, then its eSIM plans (shops keep their full
 *  catalog on /shop/<slug> and in the shop=<id> API after eSIMs moved to their own section). */
export async function searchShopAcrossStores(opts: CatalogQuery & { shopId: string }): Promise<CatalogPage> {
  if (!(await esimHasShop(opts.shopId))) return searchCatalog(opts)
  const page = Math.max(1, opts.page || 1)
  const limit = Math.min(100, Math.max(1, opts.limit || 40))
  const start = (page - 1) * limit
  const main = await searchCatalog({ ...opts, page, limit })
  const esCount = await withStore('es', () => searchCatalog({ ...opts, page: 1, limit: 1 }))
  const total = main.total + esCount.total
  let products = main.products
  if (products.length < limit && start + products.length < total) {
    const esOffset = Math.max(0, start - main.total)
    const need = limit - products.length
    const es = await withStore('es', () => searchCatalog({ ...opts, page: 1, limit: need, offset: esOffset }))
    products = products.concat(es.products)
  }
  return { products, total, page, limit, hasMore: start + limit < total, ...(main.seed != null ? { seed: main.seed } : {}), timing: main.timing }
}

export async function countProductsForRegion(region: string): Promise<number> {
  const meta = await loadMeta()
  let n = 0
  for (const s of meta.shops) {
    const d = docOf(s.id)
    if (!d || d.siteStatus === 'dead') continue
    if (!shopShipsTo(region, { shopId: s.id, ship: d.ship, shipsTo: d.shipsTo, countryCode: d.country?.code })) continue
    n += Math.max(0, s.count - (s.catn || 0))
  }
  return n
}

/** Public cards for global product ids (admin browse test). Keeps order; skips rows that no longer resolve. */
export async function productsByIds(ids: number[]): Promise<PublicProduct[]> {
  const meta = await loadMeta()
  const recs = await loadRecords(ids, meta)
  const out: PublicProduct[] = []
  for (const id of ids) {
    const r = recs.get(id)
    const shop = r ? meta.shops[r[6]] : undefined
    const p = r && shop ? recToPublic(r, shop, meta.prefixes) : null
    if (p) out.push(p)
  }
  return out
}

export async function productMapByIds(ids: number[]): Promise<Map<number, PublicProduct>> {
  const meta = await loadMeta()
  const recs = await loadRecords(ids, meta)
  const out = new Map<number, PublicProduct>()
  for (const id of ids) {
    const r = recs.get(id)
    const shop = r ? meta.shops[r[6]] : undefined
    const p = r && shop ? recToPublic(r, shop, meta.prefixes) : null
    if (p) out.set(id, p)
  }
  return out
}
