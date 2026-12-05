import { NextRequest, NextResponse } from 'next/server'
import { prototypesAllowed } from '@/lib/prototypes-admin'
import { SWAP_PROVIDERS, OUR_FEE_BPS, usdToUsdcUnitsCeilCent } from '@/lib/hotel-checkout'
import { flashnetLimits } from '@/lib/hotel-checkout/flashnet'

export const dynamic = 'force-dynamic'
const NO = { 'Cache-Control': 'private, no-store', 'X-Robots-Tag': 'noindex, nofollow' }

/** Dry-run exact-out estimates (Lightning BTC -> USDC on Base) from every swap provider, for a booking amount in USD.
 *  Public stateless estimate endpoints only: no quote, invoice, swap or booking is created. Admin-only on prod. */
export async function GET(req: NextRequest) {
  if (!(await prototypesAllowed())) return new NextResponse('Not found', { status: 404, headers: NO })
  const usd = Number(req.nextUrl.searchParams.get('usd'))
  if (!Number.isFinite(usd) || usd <= 0 || usd > 20000) return NextResponse.json({ ok: false, error: 'usd' }, { status: 400, headers: NO })
  const ourFeeUsd = Math.ceil(usd * OUR_FEE_BPS / 100) / 100
  const units = usdToUsdcUnitsCeilCent(usd + ourFeeUsd)
  const [estimates, limits] = await Promise.all([Promise.all(SWAP_PROVIDERS.map(p => p.estimateExactOut(units))), flashnetLimits()])
  const fl = estimates.find(e => e.provider === 'flashnet')
  if (fl) fl.limits = { ...fl.limits, minUsd: limits.minUsd, maxUsd: limits.maxUsd, minSats: limits.minSats ?? fl.limits.minSats }
  return NextResponse.json({ ok: true, mode: 'dry-run', bookingUsd: usd, ourFeeBps: OUR_FEE_BPS, ourFeeUsd, usdcUnits: units.toString(), estimates }, { headers: NO })
}
