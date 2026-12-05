import { recentlyAdded } from '@/lib/collections'
import { paymentLabel } from '@/lib/vet'

export const dynamic = 'force-dynamic'

const SITE = 'https://bitcoinlistings.org'

export async function GET() {
  const items = recentlyAdded(30)
  const body = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Bitcoin Listings — recently added shops</title>
    <link>${SITE}</link>
    <description>A recent slice of shops in the directory that take Lightning or on-chain payments.</description>
    ${items.map(({ doc, at }) => {
      const kind = paymentLabel(doc.vetStatus)
      const pay = kind === 'both' ? 'Lightning and on-chain' : kind === 'lightning' ? 'Lightning' : kind === 'onchain' ? 'On-chain' : ''
      const safe = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      return `<item>
      <title>${safe(doc.name.trim())}${pay ? ` (${pay})` : ''}</title>
      <link>${SITE}${doc.url}</link>
      <guid>${SITE}${doc.url}</guid>
      <pubDate>${new Date(at).toUTCString()}</pubDate>
      <description>${safe((doc.sells || doc.description || '').slice(0, 280))}</description>
    </item>`
    }).join('\n    ')}
  </channel>
</rss>`
  return new Response(body, { headers: { 'Content-Type': 'application/rss+xml; charset=utf-8', 'Cache-Control': 'public, max-age=300' } })
}
