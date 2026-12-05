import { isProdRequest } from '@/lib/site-host-server'
import { groups, renderUrlset } from '@/lib/seo-sitemap'

export const dynamic = 'force-dynamic'

const TEST_SITE = (process.env.NEXT_PUBLIC_TEST_SITE_URL || 'http://localhost:3000')
const PROD_SITE = 'https://bitcoinlistings.org'

export function GET(_req: Request, { params }: { params: { file: string } }) {
  const base = isProdRequest() ? PROD_SITE : TEST_SITE
  const name = params.file.replace(/\.xml$/, '')
  const g = groups(base).find(x => x.name === name)
  if (!g) return new Response('Not found', { status: 404 })
  return new Response(renderUrlset(g.entries), {
    headers: { 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'public, s-maxage=3600, stale-while-revalidate=86400' },
  })
}
