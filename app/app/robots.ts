import type { MetadataRoute } from 'next'
import { isProdRequest } from '@/lib/site-host-server'

export const dynamic = 'force-dynamic'

const PROD_SITE = 'https://bitcoinlistings.org'

export default function robots(): MetadataRoute.Robots {
  if (!isProdRequest()) {
    return { rules: { userAgent: '*', disallow: '/' } }
  }
  return {
    rules: {
      userAgent: '*',
      // /api/og and /api/v1 stay fetchable (share images and the public data API); everything else under /api/ is closed.
      allow: ['/', '/api/og', '/developers'],
      disallow: ['/admin', '/api/', '/auth', '/submit', '/report'],
    },
    sitemap: `${PROD_SITE}/sitemap.xml`,
    host: PROD_SITE,
  }
}
