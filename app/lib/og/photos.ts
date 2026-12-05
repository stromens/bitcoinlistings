/** Fetch remote product photos for OG images. Skip formats we cannot decode. Never throws. */

const MAX_BYTES = 5_000_000

function sniff(buf: Buffer): 'image/jpeg' | 'image/png' | 'image/gif' | null {
  if (buf.length < 8) return null
  if (buf[0] === 0xff && buf[1] === 0xd8) return 'image/jpeg'
  if (buf[0] === 0x89 && buf[1] === 0x50 && buf[2] === 0x4e) return 'image/png'
  if (buf[0] === 0x47 && buf[1] === 0x49 && buf[2] === 0x46) return 'image/gif'
  return null
}

export async function fetchSharePhoto(url: string, timeoutMs = 2000): Promise<string | null> {
  if (!url || !/^https?:\/\//i.test(url)) return null
  const ac = new AbortController()
  const timer = setTimeout(() => ac.abort(), timeoutMs)
  try {
    const r = await fetch(url, {
      signal: ac.signal,
      redirect: 'follow',
      headers: {
        'User-Agent': 'BitcoinListings/1.0 (link preview)',
        Accept: 'image/png,image/jpeg,image/gif',
      },
    })
    if (!r.ok) return null
    const buf = Buffer.from(await r.arrayBuffer())
    if (buf.length < 32 || buf.length > MAX_BYTES) return null
    const mime = sniff(buf)
    if (!mime) return null
    return `data:${mime};base64,${buf.toString('base64')}`
  } catch {
    return null
  } finally {
    clearTimeout(timer)
  }
}

export async function fetchSharePhotos(urls: string[], limit = 3): Promise<string[]> {
  const uniq: string[] = []
  for (const u of urls) {
    if (u && !uniq.includes(u)) uniq.push(u)
    if (uniq.length >= limit) break
  }
  const settled = await Promise.allSettled(uniq.slice(0, limit).map(u => fetchSharePhoto(u)))
  const out: string[] = []
  for (const s of settled) {
    if (s.status === 'fulfilled' && s.value) out.push(s.value)
    if (out.length >= limit) break
  }
  return out
}

/** Prefer a modest raster the OG renderer can decode. Avoid Accept:webp so Shopify does not transcode to webp. */
export function ogPhotoUrl(img: string): string {
  if (!img) return ''
  if (img.includes('cdn.shopify.com') || img.includes('/cdn/shop/')) {
    return img + (img.includes('?') ? '&' : '?') + 'width=400'
  }
  if (/^https:\/\/i\d\.wp\.com\//.test(img)) {
    return img.includes('w=') ? img : img + (img.includes('?') ? '&' : '?') + 'w=400'
  }
  return img
}
