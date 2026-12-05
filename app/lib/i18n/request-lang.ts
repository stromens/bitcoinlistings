import { DEFAULT_LOCALE, isLocale, localeFromAcceptLanguage, type LocaleId } from './locales'

/**
 * Resolve the public API language: ?lang= wins when it is a known locale code,
 * otherwise Accept-Language, otherwise English. Does not use cookies or IP country,
 * so the default stays English.
 */
export function requestLang(request: Request): LocaleId {
  const param = new URL(request.url).searchParams.get('lang')
  if (param && isLocale(param.trim().toLowerCase())) return param.trim().toLowerCase() as LocaleId
  return localeFromAcceptLanguage(request.headers.get('accept-language')) || DEFAULT_LOCALE
}

export function langHeaders(extra?: Record<string, string>): Record<string, string> {
  return { Vary: 'Accept-Language', ...(extra || {}) }
}
