import { headers } from 'next/headers'
import { getServerSession } from 'next-auth'
import { authOptions } from '@/lib/auth'
import { isProdHostname } from '@/lib/site-host'

/** Flights is an admin-only test on bitcoinlistings.org (existing next-auth admin session). The test copy
 *  (any other host) has no sessions or DB and is already noindex, so it stays open there. */
export async function flightsAllowed(): Promise<boolean> {
  let host = ''
  try { host = headers().get('x-forwarded-host') || headers().get('host') || '' } catch { /* no request */ }
  if (!isProdHostname(host)) return true
  try {
    const s = await getServerSession(authOptions)
    return s?.user?.role === 'admin'
  } catch {
    return false
  }
}
