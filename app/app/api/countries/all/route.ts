import { NextResponse } from 'next/server'
import ALL from '@/data/countries-all.json'

// TEST SITE: static list of all countries (read-only snapshot of the live /api/countries/all)
export const dynamic = 'force-dynamic'

export async function GET() {
  return NextResponse.json(ALL)
}
