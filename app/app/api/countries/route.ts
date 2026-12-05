import { NextResponse } from 'next/server'
import { COUNTRIES } from '@/lib/listings'

export const dynamic = 'force-dynamic'

export async function GET() {
  return NextResponse.json(COUNTRIES)
}
