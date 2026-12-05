import { headers } from 'next/headers'
import crypto from 'crypto'
import { getServerSession } from 'next-auth'
import { authOptions } from '@/lib/auth'
import { isProdHostname } from '@/lib/site-host'

/** Admin-only prototypes (price-drop alerts /alerts, comparison pages /best): on bitcoinlistings.org only the
 *  next-auth admin session or the existing BOT_ADMIN_TOKEN (Bearer) gets through; everyone else gets 404.
 *  The test copy (any other host) has no sessions or DB, so it stays open there. Always noindex. */
export async function prototypesAllowed(): Promise<boolean> {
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

export const PROTOTYPE_ROBOTS = { index: false, follow: false } as const
