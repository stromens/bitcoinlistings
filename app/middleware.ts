import { NextRequest, NextResponse } from 'next/server'
import { isLocale } from '@/lib/i18n/locales'
import { canonicalShopPath } from '@/lib/shop-slug'
import { canonCategoryParam } from '@/lib/categories'

const PROD_HOSTS = new Set(['bitcoinlistings.org', 'www.bitcoinlistings.org'])

function shopSlugRedirect(req: NextRequest): NextResponse | null {
  const path = req.nextUrl.pathname
  let locale: string | null = null
  let param: string | null = null
  const plain = path.match(/^\/shop\/([^/]+)\/?$/)
  const prefixed = path.match(/^\/([a-z]{2,3})\/shop\/([^/]+)\/?$/)
  if (plain) {
    param = decodeURIComponent(plain[1])
  } else if (prefixed && isLocale(prefixed[1])) {
    locale = prefixed[1]
    param = decodeURIComponent(prefixed[2])
  } else {
    return null
  }
  const dest = canonicalShopPath(param)
  if (!dest) return null
  const current = path.replace(/\/$/, '') || path
  // Already on the canonical /shop/<slug> path: leave it alone.
  if (!locale && current === dest) return null
  const url = req.nextUrl.clone()
  url.pathname = dest
  return NextResponse.redirect(url, 301)
}

// Old ?category= values (Electronics ...) 301 to the current label so old links keep working.
function categoryRedirect(req: NextRequest): NextResponse | null {
  if (!/^\/(?:[a-z]{2,3}\/)?(?:search|shops)\/?$/.test(req.nextUrl.pathname)) return null
  const cat = req.nextUrl.searchParams.get('category')
  if (!cat) return null
  const canon = canonCategoryParam(cat)
  if (canon === 'all' || canon === cat) return null
  const url = req.nextUrl.clone()
  url.searchParams.set('category', canon)
  return NextResponse.redirect(url, 301)
}

// TEST SITE: block every write and every admin/auth API so the test copy can never change anything.
export function middleware(req: NextRequest) {
  const slugRedirect = shopSlugRedirect(req)
  if (slugRedirect) return slugRedirect
  const catRedirect = categoryRedirect(req)
  if (catRedirect) return catRedirect
  const { pathname } = req.nextUrl
  // PRODUCTION (bitcoinlistings.org): keep the original live behaviour - submissions,
  // change requests, sign-in and admin go to the original API routes and the live DB.
  // Only the test copy (any other host) is read-only.
  const host = (req.headers.get('host') || req.nextUrl.hostname || '').toLowerCase().split(':')[0]
  if (PROD_HOSTS.has(host)) return NextResponse.next()
  if (pathname === '/api/auth/session') return NextResponse.json({})
  // Stats beacon: the test copy has no DB, so accept and drop it.
  if (pathname === '/api/t') return new NextResponse(null, { status: 204 })
  // Donate invoices are fetched from the Lightning address; they do not write site data.
  if (pathname === '/api/donate-invoice' || pathname.startsWith('/api/donate-invoice/')) {
    return NextResponse.next()
  }
  const write = !['GET', 'HEAD', 'OPTIONS'].includes(req.method)
  if (pathname.startsWith('/api/') && (write || pathname.startsWith('/api/admin') || pathname.startsWith('/api/auth') || pathname.startsWith('/api/submissions') || pathname.startsWith('/api/change-requests') || /^\/api\/businesses\/[^/]+/.test(pathname))) {
    return NextResponse.json({ error: 'This is a read-only test copy of bitcoinlistings.org. Submissions, change requests and admin are disabled here.' }, { status: 403 })
  }
  return NextResponse.next()
}

export const config = {
  matcher: ['/api/:path*', '/shop/:path*', '/:locale/shop/:path*', '/search', '/shops', '/:locale/search', '/:locale/shops'],
}
