import { NextRequest, NextResponse } from 'next/server'
import { getGiftOffers, withAffiliateOffers } from '@/lib/giftcards'

export const dynamic = 'force-dynamic'

export async function GET(_req: NextRequest, { params }: { params: { id: string } }) {
  const id = decodeURIComponent(params.id || '')
  const row = getGiftOffers(id)
  if (!row) return NextResponse.json({ error: 'not found' }, { status: 404 })
  return NextResponse.json(withAffiliateOffers(row))
}
