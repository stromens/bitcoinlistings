/** Same-origin image proxy URL (app/api/img). Used only as a fallback when a shop's own image URL fails to load
 *  in the browser (hotlink/referrer blocking, http-only, flaky TLS). Images are never stored, only passed through. */
export function proxied(u: string): string {
  if (!u || u.startsWith('/api/img')) return ''
  if (!/^https?:\/\//i.test(u)) return ''
  return '/api/img?u=' + encodeURIComponent(u)
}
