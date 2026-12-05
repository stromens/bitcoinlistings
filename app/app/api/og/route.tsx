import { NextRequest, NextResponse } from 'next/server'
import { DEFAULT_LOCALE, isLocale } from '@/lib/i18n/locales'
import { getLocale } from '@/lib/i18n/get-locale'
import { renderOg } from '@/lib/og/render'

export const runtime = 'nodejs'

const CACHE = 'public, max-age=300, s-maxage=3600, stale-while-revalidate=86400'

export async function GET(req: NextRequest) {
  const sp = req.nextUrl.searchParams
  const lang = (sp.get('lang') || '').trim()
  const locale = isLocale(lang) ? lang : (getLocale() || DEFAULT_LOCALE)
  const input = {
    type: (sp.get('type') || 'home').trim().toLowerCase() || 'home',
    id: sp.get('id') || undefined,
    q: sp.get('q') || undefined,
    slug: sp.get('slug') || undefined,
    title: sp.get('title') || undefined,
    locale,
  }
  try {
    const img = await renderOg(input)
    return new NextResponse(await img.arrayBuffer(), {
      status: 200,
      headers: {
        'Content-Type': 'image/png',
        'Cache-Control': CACHE,
      },
    })
  } catch (err) {
    console.error('og render failed', err)
    try {
      const img = await renderOg({ type: 'home', locale: 'en' })
      return new NextResponse(await img.arrayBuffer(), {
        status: 200,
        headers: {
          'Content-Type': 'image/png',
          'Cache-Control': 'public, max-age=60, s-maxage=300',
        },
      })
    } catch (err2) {
      console.error('og fallback failed', err2)
      return new NextResponse('Preview unavailable', { status: 500 })
    }
  }
}
