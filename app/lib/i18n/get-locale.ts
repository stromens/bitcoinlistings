import { cookies, headers } from 'next/headers'
import {
  DEFAULT_LOCALE,
  LANG_COOKIE,
  isLocale,
  localeFromAcceptLanguage,
  localeMeta,
  type LocaleId,
} from './locales'
import { makeT } from './t'
import { BOT_UA_RE } from '@/lib/seo-bots'

/**
 * Real visitors: cookie → Accept-Language → en.
 * Crawlers and link-preview bots (known UAs) always get English. No IP-country language guess, so the HTML
 * a crawler gets never depends on where it connects from.
 */
export function getLocale(): LocaleId {
  const h = headers()
  if (BOT_UA_RE.test(h.get('user-agent') || '')) return DEFAULT_LOCALE
  const c = cookies().get(LANG_COOKIE)?.value
  if (isLocale(c)) return c
  const fromLang = localeFromAcceptLanguage(h.get('accept-language'))
  if (fromLang) return fromLang
  return DEFAULT_LOCALE
}

export function getT() {
  const locale = getLocale()
  return { locale, dir: localeMeta(locale).rtl ? 'rtl' as const : 'ltr' as const, t: makeT(locale) }
}
