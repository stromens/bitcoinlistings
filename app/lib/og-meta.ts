import type { Metadata } from 'next'
import { isProdRequest } from '@/lib/site-host-server'

export const PROD_ORIGIN = 'https://bitcoinlistings.org'
export const TEST_ORIGIN = (process.env.NEXT_PUBLIC_TEST_SITE_URL || 'http://localhost:3000')

export function siteOrigin(): string {
  return isProdRequest() ? PROD_ORIGIN : TEST_ORIGIN
}

export type OgImageParams = {
  type?: string
  id?: string
  q?: string
  slug?: string
  title?: string
  lang?: string
}

/** Absolute /api/og URL for a page. */
export function ogImageUrl(params: OgImageParams, origin = siteOrigin()): string {
  const u = new URL('/api/og', origin)
  const type = params.type || 'home'
  if (type !== 'home') u.searchParams.set('type', type)
  if (params.id) u.searchParams.set('id', params.id)
  if (params.q) u.searchParams.set('q', params.q)
  if (params.slug) u.searchParams.set('slug', params.slug)
  if (params.title) u.searchParams.set('title', params.title.slice(0, 120))
  if (params.lang) u.searchParams.set('lang', params.lang)
  return u.toString()
}

/** openGraph + twitter + canonical for a public page. Keep page-level title/description as they are. */
export function shareMeta(opts: {
  title: string
  description: string
  path: string
  image?: OgImageParams
  locale?: string
}): Pick<Metadata, 'openGraph' | 'twitter' | 'alternates'> {
  const origin = siteOrigin()
  const path = opts.path.startsWith('/') ? opts.path : '/' + opts.path
  const url = origin + path
  const locale = opts.locale || 'en'
  const image = ogImageUrl({ ...(opts.image || { type: 'home' }), lang: opts.image?.lang || locale }, origin)
  const ogLocale = locale === 'en' ? 'en_US' : locale
  return {
    alternates: { canonical: url },
    openGraph: {
      type: 'website',
      locale: ogLocale,
      url,
      siteName: 'Bitcoin Listings',
      title: opts.title,
      description: opts.description,
      images: [{ url: image, width: 1200, height: 630, type: 'image/png', alt: opts.title }],
    },
    twitter: {
      card: 'summary_large_image',
      title: opts.title,
      description: opts.description,
      images: [image],
    },
  }
}

/** title + description plus share tags for a simple page. */
export function pageShare(
  title: string,
  description: string,
  path: string,
  image?: OgImageParams,
  locale?: string,
): Metadata {
  return {
    title,
    description,
    ...shareMeta({ title, description, path, image: image || { type: 'generic', title }, locale }),
  }
}
