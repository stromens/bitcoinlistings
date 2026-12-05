import { NextResponse } from 'next/server'
import { DOCS } from '@/lib/listings'
import { isAdultDoc } from '@/lib/adult'
import { getVet } from '@/lib/vet'
import { shopPath } from '@/lib/shop-slug'

export const dynamic = 'force-dynamic'

export async function GET() {
  const ids = DOCS.filter(d => {
    if (isAdultDoc(d)) return false
    const s = getVet(d.id)?.status
    return s === 'PASS_LN' || s === 'PASS_ONCHAIN'
  }).map(d => d.id)
  if (!ids.length) return NextResponse.json({ error: 'none' }, { status: 404 })
  const id = ids[Math.floor(Math.random() * ids.length)]
  return NextResponse.json({ path: shopPath(id) })
}
