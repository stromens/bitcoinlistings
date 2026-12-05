import { headers } from 'next/headers'
import { isProdHostname } from './site-host'

/** True on bitcoinlistings.org / www (live site); false on the test copy. */
export function isProdRequest(): boolean {
  try {
    return isProdHostname(headers().get('x-forwarded-host') || headers().get('host'))
  } catch {
    return false
  }
}
