import { NextResponse } from 'next/server'
import { fetchPriceRates } from '@/lib/price-rates'

export const dynamic = 'force-dynamic'

export async function GET() {
  const data = await fetchPriceRates()
  if (!data) {
    return NextResponse.json({ error: 'Price unavailable' }, { status: 502 })
  }
  return NextResponse.json(data, {
    headers: { 'Cache-Control': 'public, max-age=30, s-maxage=60' },
  })
}
