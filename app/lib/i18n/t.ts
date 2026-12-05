import { DEFAULT_LOCALE, isLocale, type LocaleId } from './locales'
import { MESSAGES, type MessageKey } from './messages'

export type { MessageKey }

export type TVars = Record<string, string | number>

export function translate(locale: string | null | undefined, key: MessageKey, vars?: TVars): string {
  const id: LocaleId = isLocale(locale) ? locale : DEFAULT_LOCALE
  let s = MESSAGES[id]?.[key] || MESSAGES[DEFAULT_LOCALE][key] || (key in MESSAGES[DEFAULT_LOCALE] ? '' : key)
  if (vars) {
    for (const [k, v] of Object.entries(vars)) {
      s = s.split('{' + k + '}').join(String(v))
    }
  }
  return s
}

export function makeT(locale: string | null | undefined) {
  return (key: MessageKey, vars?: TVars) => translate(locale, key, vars)
}
