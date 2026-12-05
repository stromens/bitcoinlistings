import React from 'react'
import { ImageResponse } from 'next/og'
import { directoryStats, getDocByRef } from '@/lib/listings'
import { catalogItems } from '@/lib/products'
import { getIndex } from '@/lib/listings'
import { getVet, acceptsLightning, acceptsOnchain } from '@/lib/vet'
import { countryLabel } from '@/lib/i18n/shop-text'
import { isWorldwide } from '@/lib/country-mapping'
import { COLLECTIONS, collectionKeys } from '@/lib/collections'
import { loadMeta } from '@/lib/search/product-store'
import { isLocale, type LocaleId, DEFAULT_LOCALE } from '@/lib/i18n/locales'
import { makeT } from '@/lib/i18n/t'
import { ogFonts, ogLocale } from './fonts'
import { fetchSharePhotos, ogPhotoUrl } from './photos'

export const OG_SIZE = { width: 1200, height: 630 }

const ORANGE = '#F7931A'
const INK = '#1A1200'
const CREAM = '#F7F4EF'
const MUTED = '#5C534A'
const LN_BG = '#F5B000'
const LN_FG = '#111111'
const ON_BG = '#1E3A8A'

function fmt(n: number, locale: string): string {
  const loc = locale === 'pcm' ? 'en' : locale
  try {
    return n.toLocaleString(loc)
  } catch {
    return n.toLocaleString('en-US')
  }
}

function Logo({ size = 88 }: { size?: number }) {
  const radius = Math.round(size * 0.25)
  const fontSize = Math.round(size * 0.58)
  return (
    <div
      style={{
        width: size,
        height: size,
        borderRadius: radius,
        background: ORANGE,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexShrink: 0,
      }}
    >
      <div style={{ color: INK, fontSize, fontWeight: 700, fontFamily: 'Sans', lineHeight: 1, marginTop: Math.round(size * 0.04) }}>B</div>
    </div>
  )
}

function BrandMark() {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
      <Logo size={56} />
      <div style={{ fontSize: 28, fontWeight: 700, color: INK, fontFamily: 'Sans' }}>Bitcoin Listings</div>
    </div>
  )
}

function Frame({ children }: { children: any }) {
  return (
    <div
      style={{
        width: '100%',
        height: '100%',
        display: 'flex',
        background: CREAM,
        fontFamily: 'Sans',
        color: INK,
        position: 'relative',
      }}
    >
      <div style={{ width: 16, height: '100%', background: ORANGE, flexShrink: 0 }} />
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', padding: '56px 64px', height: '100%' }}>
        {children}
      </div>
    </div>
  )
}

function Pill({ bg, color, children }: { bg: string; color: string; children: React.ReactNode }) {
  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        background: bg,
        color,
        borderRadius: 999,
        padding: '10px 20px',
        fontSize: 28,
        fontWeight: 700,
        letterSpacing: 0.3,
      }}
    >
      {children}
    </div>
  )
}

function Badge({ status, lightning, onchain }: { status?: string | null; lightning: string; onchain: string }) {
  const pills: React.ReactNode[] = []
  if (acceptsLightning(status)) pills.push(<Pill key="ln" bg={LN_BG} color={LN_FG}>{lightning}</Pill>)
  if (acceptsOnchain(status)) pills.push(<Pill key="oc" bg={ON_BG} color="#FFFFFF">{onchain}</Pill>)
  if (!pills.length) return null
  if (pills.length === 1) return pills[0]
  return <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>{pills}</div>
}

function Photos({ srcs, wide }: { srcs: string[]; wide?: boolean }) {
  if (!srcs.length) return null
  const w = wide ? 280 : 200
  const h = wide ? 280 : 240
  return (
    <div style={{ display: 'flex', gap: 16, alignItems: 'center' }}>
      {srcs.map((src, i) => (
        <img
          key={i}
          src={src}
          width={w}
          height={h}
          alt=""
          style={{
            width: w,
            height: h,
            objectFit: 'cover',
            borderRadius: 24,
            background: '#E8E2D8',
            boxShadow: '0 8px 24px rgba(26,18,0,0.12)',
          }}
        />
      ))}
    </div>
  )
}

function letterTile(name: string) {
  const ch = (name.trim()[0] || 'B').toUpperCase()
  return (
    <div
      style={{
        width: 200,
        height: 200,
        borderRadius: 28,
        background: ORANGE,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        color: INK,
        fontSize: 110,
        fontWeight: 700,
        fontFamily: 'Sans',
      }}
    >
      {ch}
    </div>
  )
}

async function productCount(): Promise<number> {
  try {
    const m = await loadMeta()
    if (m?.productCount) return m.productCount
  } catch { /* slim fallback */ }
  let n = 0
  try {
    const { DOCS } = await import('@/lib/listings')
    for (const d of DOCS) n += catalogItems(d).length
  } catch { /* ignore */ }
  return n
}

function shopPhotoUrls(id: string): string[] {
  const doc = getDocByRef(id)
  if (!doc) return []
  const items = catalogItems(doc).filter(it => it.img && it.stock !== 'out')
  const pool = (items.length ? items : catalogItems(doc).filter(it => it.img)).slice(0, 6)
  return pool.map(it => ogPhotoUrl(it.img)).filter(Boolean)
}

function searchPhotoUrls(q: string): string[] {
  try {
    const r = getIndex().searchProducts(q)
    const urls: string[] = []
    for (const p of r.products) {
      if (!p.img) continue
      const u = ogPhotoUrl(p.img)
      if (u && !urls.includes(u)) urls.push(u)
      if (urls.length >= 6) break
    }
    return urls
  } catch {
    return []
  }
}

export type OgInput = {
  type: string
  id?: string
  q?: string
  slug?: string
  title?: string
  locale: LocaleId
}

export async function renderOg(input: OgInput): Promise<ImageResponse> {
  const pageLocale = isLocale(input.locale) ? input.locale : DEFAULT_LOCALE
  const locale = (ogLocale(pageLocale) as LocaleId)
  const t = makeT(locale)
  const type = input.type || 'home'
  const fonts = ogFonts()

  let jsx: JSX.Element

  if (type === 'shop' && input.id) {
    const doc = getDocByRef(input.id)
    const name = doc?.name.trim() || t('metaShopNotFound')
    const country = doc?.country
      ? (isWorldwide(doc.country.name) ? t('shipsWorldwide') : countryLabel(locale, doc.country.code, doc.country.name))
      : ''
    const status = doc ? getVet(doc.id)?.status || null : null
    const photos = doc ? await fetchSharePhotos(shopPhotoUrls(doc.id), 3) : []
    jsx = (
      <Frame>
        <BrandMark />
        <div style={{ flex: 1, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 48, marginTop: 24 }}>
          <div style={{ display: 'flex', flexDirection: 'column', flex: 1, maxWidth: photos.length ? 640 : 1000 }}>
            {status === 'PASS_LN' || status === 'PASS_ONCHAIN' ? (
              <div style={{ display: 'flex', marginBottom: 20 }}>
                <Badge status={status} lightning={t('lightning')} onchain={t('onchain')} />
              </div>
            ) : null}
            <div
              style={{
                fontSize: name.length > 32 ? 56 : 68,
                fontWeight: 700,
                lineHeight: 1.1,
                letterSpacing: -1,
              }}
            >
              {name}
            </div>
            {country ? (
              <div style={{ marginTop: 18, fontSize: 32, color: MUTED, fontWeight: 400 }}>{country}</div>
            ) : null}
          </div>
          <div style={{ display: 'flex', flexShrink: 0 }}>
            {photos.length ? <Photos srcs={photos} /> : letterTile(name)}
          </div>
        </div>
      </Frame>
    )
  } else if (type === 'search') {
    const q = (input.q || '').trim()
    const photos = q ? await fetchSharePhotos(searchPhotoUrls(q), 3) : []
    const heading = q ? `“${q}”` : t('products')
    jsx = (
      <Frame>
        <BrandMark />
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 36 }}>
          <div style={{ fontSize: 22, color: MUTED, fontWeight: 400, letterSpacing: 0.4, textTransform: 'uppercase' as const }}>
            {t('products')}
          </div>
          <div style={{ fontSize: heading.length > 40 ? 52 : 68, fontWeight: 700, lineHeight: 1.15, letterSpacing: -1 }}>
            {heading}
          </div>
          {photos.length ? <Photos srcs={photos} wide /> : null}
        </div>
      </Frame>
    )
  } else if (type === 'home') {
    const shops = directoryStats().total
    let products = 0
    try {
      products = await productCount()
    } catch { products = 0 }
    const counts = [
      t('shopsCount', { n: fmt(shops, locale) }),
      products ? t('ogProductsCount', { n: fmt(products, locale) }) : '',
    ].filter(Boolean).join('  ·  ')
    jsx = (
      <Frame>
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 28, marginBottom: 36 }}>
            <Logo size={120} />
            <div style={{ display: 'flex', flexDirection: 'column' }}>
              <div style={{ fontSize: 72, fontWeight: 700, letterSpacing: -1.5, lineHeight: 1 }}>Bitcoin Listings</div>
              <div style={{ marginTop: 16, fontSize: 36, color: MUTED, fontWeight: 400 }}>{t('ogTagline')}</div>
            </div>
          </div>
          {counts ? (
            <div
              style={{
                display: 'flex',
                alignSelf: 'flex-start',
                marginTop: 12,
                background: '#FFFFFF',
                border: '2px solid rgba(247,147,26,0.35)',
                borderRadius: 999,
                padding: '14px 28px',
                fontSize: 32,
                fontWeight: 700,
                color: INK,
              }}
            >
              {counts}
            </div>
          ) : null}
        </div>
        <div style={{ fontSize: 24, color: MUTED }}>bitcoinlistings.org</div>
      </Frame>
    )
  } else {
    let title = (input.title || '').trim()
    if (type === 'guide' && input.slug) {
      const c = COLLECTIONS.find(x => x.slug === input.slug)
      if (c) title = t(collectionKeys(c.slug).title)
    }
    if (type === 'gift-cards' && !title) title = t('giftCards')
    if (!title) title = 'Bitcoin Listings'
    jsx = (
      <Frame>
        <BrandMark />
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
          <div style={{ fontSize: title.length > 42 ? 52 : 68, fontWeight: 700, lineHeight: 1.15, letterSpacing: -1, maxWidth: 1000 }}>
            {title}
          </div>
          <div style={{ marginTop: 24, fontSize: 32, color: MUTED }}>{t('ogTagline')}</div>
        </div>
      </Frame>
    )
  }

  return new ImageResponse(jsx, { ...OG_SIZE, fonts })
}
