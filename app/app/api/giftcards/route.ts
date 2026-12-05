import { NextRequest, NextResponse } from 'next/server'
import { listGiftCards, getGiftMeta } from '@/lib/giftcards'

export const dynamic = 'force-dynamic'

export async function GET(req: NextRequest) {
  const sp = req.nextUrl.searchParams
  if (sp.get('meta') === '1') {
    return NextResponse.json(getGiftMeta())
  }
  const page = listGiftCards({
    q: sp.get('q') || '',
    category: sp.get('category') || 'all',
    country: sp.get('country') || 'all',
    payment: sp.get('payment') || 'all',
    sort: sp.get('sort') || 'popular',
    page: parseInt(sp.get('page') || '1', 10) || 1,
    limit: parseInt(sp.get('limit') || '40', 10) || 40,
    includeGlobal: sp.get('includeGlobal') !== '0',
    inStockOnly: sp.get('stock') === 'in',
  })
  return NextResponse.json(page)
}
