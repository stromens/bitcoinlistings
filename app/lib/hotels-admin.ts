import { headers } from 'next/headers'
import crypto from 'crypto'
import { getServerSession } from 'next-auth'
import { authOptions } from '@/lib/auth'
import { isProdHostname } from '@/lib/site-host'

/** Hotels is an admin-only beta on bitcoinlistings.org (next-auth admin session), 404 for everyone else.
 *  Other hosts (the test copy has no sessions, DB or Travala token) only open it when a local state file is configured. */
export async function hotelsAllowed(): Promise<boolean> {
  let host = ''
  try { host = headers().get('x-forwarded-host') || headers().get('host') || '' } catch { /* no request */ }
  // the box's own checks send the existing BOT_ADMIN_TOKEN (same secret as /api/hotels/seed)
  try {
    const expected = (process.env.BOT_ADMIN_TOKEN || '').trim()
    const got = (headers().get('authorization') || '').replace(/^Bearer\s+/i, '').trim()
    const a = Buffer.from(got), b = Buffer.from(expected)
    if (expected && a.length === b.length && crypto.timingSafeEqual(a, b)) return true
  } catch { /* no request */ }
  if (!isProdHostname(host)) return !!process.env.TRAVALA_STATE_FILE
  try {
    const s = await getServerSession(authOptions)
    return s?.user?.role === 'admin'
  } catch {
    return false
  }
}
