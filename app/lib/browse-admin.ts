import { headers } from 'next/headers'
import crypto from 'crypto'
import { getServerSession } from 'next-auth'
import { authOptions } from '@/lib/auth'
import { isProdHostname } from '@/lib/site-host'

/** /admin/browse test: on bitcoinlistings.org only a next-auth admin session (or the box's BOT_ADMIN_TOKEN) gets in,
 *  everyone else gets a 404. The noindex test copy is open. */
export async function browseAllowed(): Promise<boolean> {
  let host = ''
  try { host = headers().get('x-forwarded-host') || headers().get('host') || '' } catch { /* no request */ }
  try {
    const expected = (process.env.BOT_ADMIN_TOKEN || '').trim()
    const got = (headers().get('authorization') || '').replace(/^Bearer\s+/i, '').trim()
    const a = Buffer.from(got), b = Buffer.from(expected)
    if (expected && a.length === b.length && crypto.timingSafeEqual(a, b)) return true
  } catch { /* no request */ }
  if (!isProdHostname(host)) return true
  try {
    const s = await getServerSession(authOptions)
    return s?.user?.role === 'admin'
  } catch {
    return false
  }
}
