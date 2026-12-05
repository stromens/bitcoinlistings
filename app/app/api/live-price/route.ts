import { NextRequest, NextResponse } from 'next/server'
import { unstable_cache } from 'next/cache'
import { getDoc, productUrl } from '@/lib/listings'

export const runtime = 'nodejs'

const TIMEOUT_MS = 8000
const REVALIDATE = 3600
const UA = 'BitcoinListings/1.0 (price-check; +https://bitcoinlistings.org)'

type LiveResult = {
  source: 'live' | 'stored'
  price: string
  currency: string
  soldOut: boolean
  stock: string
  checkedAt: string
  storedPrice: string
  storedCurrency: string
  storedCheckedAt: string
}

function storedFromDoc(shopId: string, path: string): { base: string; catalogSrc: string; abs: string; storedPrice: string; storedCurrency: string; storedCheckedAt: string; storedStock: string } | null {
  const doc = getDoc(shopId)
  if (!doc) return null
  const abs = productUrl(doc, path)
  if (!abs || !doc.base) return null
  try {
    const shopOrigin = new URL(doc.base).origin
    const u = new URL(abs)
    if (u.origin !== shopOrigin) return null
  } catch {
    return null
  }
  const i = (doc.catp || []).indexOf(path)
  const storedPrice = i >= 0 ? ((doc.catPrice && doc.catPrice[i]) || '') : ''
  const storedCurrency = i >= 0 ? ((doc.catCur && doc.catCur[i]) || '') : ''
  const storedStock = i >= 0 ? ((doc.catStock && doc.catStock[i]) || '') : ''
  return {
    base: doc.base.replace(/\/$/, ''),
    catalogSrc: doc.catalogSrc || '',
    abs,
    storedPrice,
    storedCurrency,
    storedCheckedAt: doc.priceCheckedAt || '',
    storedStock,
  }
}

function handleFromPath(pathname: string): string {
  const m = pathname.match(/\/(?:products?|produkt|produit|producto|prodotto)\/([^/?#]+)/i)
  return m ? decodeURIComponent(m[1].replace(/\.(html?|php)$/i, '')) : ''
}

function minorToDecimal(raw: string, minor = 2): string {
  const n = Number(String(raw).replace(/,/g, ''))
  if (!Number.isFinite(n)) return ''
  return (n / Math.pow(10, minor)).toFixed(minor)
}

async function getJson(url: string, cookie?: string): Promise<{ status: number; json: any; text: string }> {
  const headers: Record<string, string> = { Accept: 'application/json, text/javascript, */*;q=0.8', 'User-Agent': UA }
  if (cookie) headers.Cookie = cookie
  const r = await fetch(url, {
    headers,
    redirect: 'manual',
    signal: AbortSignal.timeout(TIMEOUT_MS),
    next: { revalidate: REVALIDATE },
  })
  const text = await r.text()
  let json: any = null
  try { json = JSON.parse(text) } catch { json = null }
  return { status: r.status, json, text }
}

function shopifyPrice(product: any, variants: any[]): string {
  const v0 = variants[0]
  if (v0?.price != null && String(v0.price).includes('.')) return String(v0.price)
  if (product.price != null && !String(product.price).includes('.') && Number(product.price) >= 100) {
    return (Number(product.price) / 100).toFixed(2)
  }
  const raw = v0?.price != null ? String(v0.price) : product.price != null ? String(product.price) : ''
  if (!raw) return ''
  return raw.includes('.') ? raw : (Number.isFinite(Number(raw)) ? (Number(raw) / 100).toFixed(2) : raw)
}


function stockFromAvailability(val: unknown): string {
  if (val == null || val === '') return ''
  let raw = ''
  if (typeof val === 'string') raw = val
  else if (typeof val === 'object' && val && ('@id' in (val as any) || 'url' in (val as any))) raw = String((val as any)['@id'] || (val as any).url || '')
  else raw = String(val)
  const s = raw.toLowerCase().split('/').pop()!.replace(/[^a-z]/g, '')
  if (['outofstock', 'soldout', 'discontinued'].includes(s)) return 'out'
  if (['instock', 'instoreonly', 'limitedavailability', 'onlineonly'].includes(s)) return 'in'
  if (['preorder', 'presale', 'backorder'].includes(s)) return 'preorder'
  return ''
}

function stockFromShopifyProduct(product: any): string {
  if (typeof product?.available === 'boolean') return product.available ? 'in' : 'out'
  const variants = product?.variants || []
  const flags: boolean[] = []
  for (const v of variants) {
    if (!v || v.available === undefined || v.available === null) continue
    flags.push(v.available === true || v.available === 'true')
  }
  if (!flags.length) return ''
  return flags.some(Boolean) ? 'in' : 'out'
}

function stockFromWooProduct(p: any): string {
  if (!p) return ''
  if (p.is_in_stock === false) return 'out'
  const avail = stockFromAvailability(p.availability || p.stock_status)
  if (avail) return avail
  if (p.is_purchasable === false) return 'out'
  if (p.is_in_stock === true) return 'in'
  return ''
}

function stockFromJsonLd(html: string): { stock: string; price: string; currency: string } {
  const empty = { stock: '', price: '', currency: '' }
  if (!html) return empty
  const blocks = html.match(/<script[^>]*type=["']application\/ld\+json["'][^>]*>[\s\S]*?<\/script>/gi) || []
  const flag: string[] = []
  let price = '', currency = ''
  const walk = (node: any) => {
    if (!node) return
    if (Array.isArray(node)) { node.forEach(walk); return }
    if (typeof node !== 'object') return
    const typ = node['@type']
    const types = (Array.isArray(typ) ? typ : [typ]).map((x: any) => String(x || '').toLowerCase())
    if (types.some((t: string) => t.includes('product') || t === 'offer')) {
      const st = stockFromAvailability(node.availability) || stockFromAvailability((node.offers && !Array.isArray(node.offers) ? node.offers : null)?.availability)
      if (Array.isArray(node.offers)) {
        const os = node.offers.map((o: any) => stockFromAvailability(o?.availability)).filter(Boolean)
        if (os.includes('in')) flag.push('in')
        else if (os.includes('preorder')) flag.push('preorder')
        else if (os.length && os.every((s: string) => s === 'out')) flag.push('out')
        const o0 = node.offers.find((o: any) => o && (o.price || o.lowPrice))
        if (o0 && !price) { price = String(o0.price || o0.lowPrice || ''); currency = String(o0.priceCurrency || '').toUpperCase() }
      } else if (st) flag.push(st)
      if (node.offers && !Array.isArray(node.offers) && !price) {
        price = String(node.offers.price || node.offers.lowPrice || '')
        currency = String(node.offers.priceCurrency || '').toUpperCase()
      }
    }
    for (const k of ['@graph', 'mainEntity', 'itemListElement', 'item', 'offers']) {
      if (node[k]) walk(node[k])
    }
  }
  for (const b of blocks) {
    const raw = b.replace(/^<script[^>]*>/i, '').replace(/<\/script>$/i, '').trim()
    try { walk(JSON.parse(raw)) } catch { /* ignore broken ld+json */ }
  }
  const meta = html.match(/property=["']product:availability["'][^>]*content=["']([^"']+)/i) || html.match(/content=["']([^"']+)["'][^>]*property=["']product:availability["']/i)
  if (meta) {
    const st = stockFromAvailability(meta[1])
    if (st) flag.push(st)
  }
  const stock = flag.includes('in') ? 'in' : flag.includes('preorder') ? 'preorder' : flag.includes('out') ? 'out' : ''
  return { stock, price, currency }
}

async function htmlLive(abs: string) {
  const r = await fetch(abs, {
    headers: { Accept: 'text/html,application/xhtml+xml', 'User-Agent': UA },
    redirect: 'follow',
    signal: AbortSignal.timeout(TIMEOUT_MS),
    next: { revalidate: REVALIDATE },
  })
  if (r.status === 404) return { kind: 'missing' as const }
  if (!(r.status >= 200 && r.status < 300)) return { kind: 'fail' as const }
  const html = await r.text()
  const parsed = stockFromJsonLd(html)
  if (!parsed.stock && !parsed.price) return { kind: 'fail' as const }
  return { kind: 'ok' as const, price: parsed.price, currency: parsed.currency, stock: parsed.stock, soldOut: parsed.stock === 'out' }
}

function fromShopifyProduct(product: any): { price: string; currency: string; soldOut: boolean; stock: string } | null {
  if (!product) return null
  const variants = product.variants || []
  const currency = (product.price_currency || product.currency || variants[0]?.price_currency || variants[0]?.currency || '').toString().toUpperCase()
  const price = shopifyPrice(product, variants)
  const stock = stockFromShopifyProduct(product)
  const soldOut = stock === 'out'
  if (!price && stock !== 'out') return null
  return { price, currency, soldOut, stock }
}

async function shopifyShopMarket(base: string): Promise<{ currency: string; country: string }> {
  const r = await getJson(`${base}/meta.json`)
  const currency = (r.json && r.json.currency) ? String(r.json.currency).toUpperCase() : ''
  const country = (r.json && r.json.country) ? String(r.json.country).toUpperCase() : ''
  return {
    currency: /^[A-Z]{3}$/.test(currency) ? currency : '',
    country: /^[A-Z]{2}$/.test(country) ? country : '',
  }
}

async function shopifyLive(base: string, handle: string, preferredCurrency?: string) {
  // /meta.json is the shop's own currency/country; stored currency may be a stale locale conversion.
  const market = await shopifyShopMarket(base)
  const shopCurrency = market.currency || (/^[A-Z]{3}$/.test((preferredCurrency || '').toUpperCase()) ? (preferredCurrency || '').toUpperCase() : '')
  const parts: string[] = []
  if (shopCurrency) parts.push(`cart_currency=${shopCurrency}`)
  if (market.country) parts.push(`localization=${market.country}`)
  const cookie = parts.join('; ')
  const jsonUrl = `${base}/products/${encodeURIComponent(handle)}.json`
  const jsUrl = `${base}/products/${encodeURIComponent(handle)}.js`
  const a = await getJson(jsonUrl, cookie)
  if (a.status === 404) return { kind: 'missing' as const }
  if (a.status >= 200 && a.status < 300 && a.json?.product) {
    const parsed = fromShopifyProduct(a.json.product)
    if (parsed) return { kind: 'ok' as const, ...parsed }
  }
  const b = await getJson(jsUrl, cookie)
  if (b.status === 404) return { kind: 'missing' as const }
  if (b.status >= 200 && b.status < 300) {
    let obj = b.json
    if (!obj && b.text) {
      const m = b.text.match(/\{[\s\S]*\}/)
      if (m) { try { obj = JSON.parse(m[0]) } catch { obj = null } }
    }
    const parsed = fromShopifyProduct(obj)
    if (parsed) return { kind: 'ok' as const, ...parsed }
  }
  return { kind: 'fail' as const }
}

async function wooLive(base: string, handle: string) {
  const urls = [
    `${base}/wp-json/wc/store/v1/products?slug=${encodeURIComponent(handle)}`,
    `${base}/wp-json/wc/store/products?slug=${encodeURIComponent(handle)}`,
  ]
  let saw404 = false
  for (const url of urls) {
    const r = await getJson(url)
    if (r.status === 404) { saw404 = true; continue }
    if (!(r.status >= 200 && r.status < 300)) continue
    const list = Array.isArray(r.json) ? r.json : r.json?.id ? [r.json] : []
    const p = list[0]
    if (!p) { saw404 = true; continue }
    const prices = p.prices || {}
    const minor = Number(prices.currency_minor_unit ?? 2)
    const raw = prices.price ?? prices.regular_price ?? ''
    const price = raw === '' ? '' : (String(raw).includes('.') ? String(raw) : minorToDecimal(String(raw), Number.isFinite(minor) ? minor : 2))
    const currency = String(prices.currency_code || p.currency || '').toUpperCase()
    const stock = stockFromWooProduct(p)
    return { kind: 'ok' as const, price, currency, soldOut: stock === 'out', stock }
  }
  return { kind: saw404 ? 'missing' as const : 'fail' as const }
}

async function lookup(shopId: string, path: string): Promise<LiveResult | { error: string; status: number }> {
  const stored = storedFromDoc(shopId, path)
  if (!stored) return { error: 'Unknown shop or product path', status: 404 }
  const fallback = (): LiveResult => ({
    source: 'stored',
    price: stored.storedPrice,
    currency: stored.storedCurrency,
    soldOut: stored.storedStock === 'out',
    stock: stored.storedStock || '',
    checkedAt: stored.storedCheckedAt,
    storedPrice: stored.storedPrice,
    storedCurrency: stored.storedCurrency,
    storedCheckedAt: stored.storedCheckedAt,
  })
  let pathname = ''
  try { pathname = new URL(stored.abs).pathname } catch { return fallback() }
  const handle = handleFromPath(pathname)
  const src = stored.catalogSrc
  const tryShopify = src === 'shopify' || ((!src || src === 'sitemap') && /\/products\//i.test(pathname))
  const tryWoo = src === 'woo' || ((!src || src === 'sitemap') && /\/product\//i.test(pathname) && src !== 'shopify')
  try {
    if (tryShopify && handle) {
      const r = await shopifyLive(stored.base, handle, stored.storedCurrency)
      if (r.kind === 'missing') {
        return { ...fallback(), source: 'live', soldOut: true, stock: 'out', checkedAt: new Date().toISOString() }
      }
      if (r.kind === 'ok') {
        return {
          source: 'live',
          price: r.price || stored.storedPrice,
          currency: r.currency || stored.storedCurrency,
          soldOut: r.soldOut,
          stock: ('stock' in r ? (r as any).stock : '') || (r.soldOut ? 'out' : ''),
          checkedAt: new Date().toISOString(),
          storedPrice: stored.storedPrice,
          storedCurrency: stored.storedCurrency,
          storedCheckedAt: stored.storedCheckedAt,
        }
      }
    }
    if (tryWoo && handle) {
      const r = await wooLive(stored.base, handle)
      if (r.kind === 'missing') {
        return { ...fallback(), source: 'live', soldOut: true, stock: 'out', checkedAt: new Date().toISOString() }
      }
      if (r.kind === 'ok') {
        return {
          source: 'live',
          price: r.price || stored.storedPrice,
          currency: r.currency || stored.storedCurrency,
          soldOut: r.soldOut,
          stock: ('stock' in r ? (r as any).stock : '') || (r.soldOut ? 'out' : ''),
          checkedAt: new Date().toISOString(),
          storedPrice: stored.storedPrice,
          storedCurrency: stored.storedCurrency,
          storedCheckedAt: stored.storedCheckedAt,
        }
      }
    }
    const h = await htmlLive(stored.abs)
    if (h.kind === 'missing') {
      return { ...fallback(), source: 'live', soldOut: true, stock: 'out', checkedAt: new Date().toISOString() }
    }
    if (h.kind === 'ok') {
      return {
        source: 'live',
        price: h.price || stored.storedPrice,
        currency: h.currency || stored.storedCurrency,
        soldOut: h.soldOut,
        stock: h.stock || (h.soldOut ? 'out' : ''),
        checkedAt: new Date().toISOString(),
        storedPrice: stored.storedPrice,
        storedCurrency: stored.storedCurrency,
        storedCheckedAt: stored.storedCheckedAt,
      }
    }
  } catch {
    return fallback()
  }
  return fallback()
}

export async function GET(req: NextRequest) {
  const sp = req.nextUrl.searchParams
  const shop = (sp.get('shop') || '').trim()
  const path = (sp.get('path') || '').trim()
  if (!shop || !path) {
    return NextResponse.json({ error: 'shop and path are required' }, { status: 400 })
  }
  const cached = unstable_cache(
    async () => lookup(shop, path),
    ['live-price', shop, path],
    { revalidate: REVALIDATE },
  )
  const result = await cached()
  if ('error' in result) {
    return NextResponse.json({ error: result.error }, { status: result.status })
  }
  return NextResponse.json(result, {
    headers: { 'Cache-Control': `public, s-maxage=${REVALIDATE}, stale-while-revalidate=86400` },
  })
}
