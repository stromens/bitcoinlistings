import { cookies, headers } from 'next/headers'
import { resolveShipChoice, SHIP_COOKIE, type ShipChoice } from '@/lib/visitor-ship'

/** Server-side: URL param (undefined when absent) > cookie bls_ship > x-vercel-ip-country. */
export function serverShipChoice(urlParam: string | null | undefined): ShipChoice {
  let ck = ''
  let ip = ''
  try { ck = cookies().get(SHIP_COOKIE)?.value || '' } catch { /* no request */ }
  try { ip = headers().get('x-vercel-ip-country') || '' } catch { /* no request */ }
  return resolveShipChoice(urlParam, ck, ip)
}
