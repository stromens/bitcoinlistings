import { isProdRequest } from '@/lib/site-host-server'
import { groups, renderIndex } from '@/lib/seo-sitemap'

export const dynamic = 'force-dynamic'

const TEST_SITE = (process.env.NEXT_PUBLIC_TEST_SITE_URL || 'http://localhost:3000')
const PROD_SITE = 'https://bitcoinlistings.org'

export function GET() {
  const base = isProdRequest() ? PROD_SITE : TEST_SITE
  return new Response(renderIndex(base, groups(base)), {
    headers: { 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'public, s-maxage=3600, stale-while-revalidate=86400' },
  })
}
