export const LOCALES = [
  { id: 'en', name: 'English', native: 'English' },
  { id: 'zh', name: 'Mandarin Chinese', native: '中文' },
  { id: 'hi', name: 'Hindi', native: 'हिन्दी' },
  { id: 'es', name: 'Spanish', native: 'Español' },
  { id: 'fr', name: 'French', native: 'Français' },
  { id: 'ar', name: 'Arabic', native: 'العربية', rtl: true },
  { id: 'bn', name: 'Bengali', native: 'বাংলা' },
  { id: 'pt', name: 'Portuguese', native: 'Português' },
  { id: 'ru', name: 'Russian', native: 'Русский' },
  { id: 'ur', name: 'Urdu', native: 'اردو', rtl: true },
  { id: 'id', name: 'Indonesian', native: 'Bahasa Indonesia' },
  { id: 'de', name: 'German', native: 'Deutsch' },
  { id: 'ja', name: 'Japanese', native: '日本語' },
  { id: 'pcm', name: 'Nigerian Pidgin', native: 'Naija' },
  { id: 'sw', name: 'Swahili', native: 'Kiswahili' },
  { id: 'mr', name: 'Marathi', native: 'मराठी' },
  { id: 'te', name: 'Telugu', native: 'తెలుగు' },
  { id: 'tr', name: 'Turkish', native: 'Türkçe' },
  { id: 'ta', name: 'Tamil', native: 'தமிழ்' },
  { id: 'vi', name: 'Vietnamese', native: 'Tiếng Việt' },
  { id: 'ko', name: 'Korean', native: '한국어' },
  { id: 'it', name: 'Italian', native: 'Italiano' },
  { id: 'sv', name: 'Swedish', native: 'Svenska' },
  { id: 'nl', name: 'Dutch', native: 'Nederlands' },
  { id: 'pl', name: 'Polish', native: 'Polski' },
] as const

export type LocaleId = (typeof LOCALES)[number]['id']

export const LOCALE_IDS = LOCALES.map(l => l.id) as LocaleId[]
export const DEFAULT_LOCALE: LocaleId = 'en'
export const LANG_COOKIE = 'bls_lang'

export function isLocale(s: string | undefined | null): s is LocaleId {
  return !!s && (LOCALE_IDS as string[]).includes(s)
}

export function localeMeta(id: string): { id: string; name: string; native: string; rtl?: boolean } {
  return LOCALES.find(l => l.id === id) || LOCALES[0]
}

/** Country code (ISO 3166-1 alpha-2) → UI language when Accept-Language is missing. */
export const COUNTRY_LOCALE: Record<string, LocaleId> = {
  BR: 'pt', PT: 'pt', AO: 'pt', MZ: 'pt', CV: 'pt',
  ES: 'es', MX: 'es', AR: 'es', CO: 'es', CL: 'es', PE: 'es', VE: 'es',
  EC: 'es', GT: 'es', CU: 'es', BO: 'es', DO: 'es', HN: 'es', PY: 'es',
  SV: 'es', NI: 'es', CR: 'es', PA: 'es', UY: 'es',
  FR: 'fr', SN: 'fr', CI: 'fr', ML: 'fr', CD: 'fr', MG: 'fr',
  DE: 'de', AT: 'de', LI: 'de',
  IT: 'it',
  NL: 'nl', SR: 'nl',
  PL: 'pl',
  SE: 'sv',
  TR: 'tr',
  RU: 'ru', BY: 'ru', KZ: 'ru',
  JP: 'ja',
  KR: 'ko',
  CN: 'zh', TW: 'zh', HK: 'zh',
  ID: 'id',
  VN: 'vi',
  SA: 'ar', AE: 'ar', EG: 'ar', MA: 'ar', DZ: 'ar', IQ: 'ar', JO: 'ar', QA: 'ar', KW: 'ar', LB: 'ar', TN: 'ar',
  PK: 'ur',
  BD: 'bn',
  IN: 'hi',
  KE: 'sw', TZ: 'sw', UG: 'sw',
  NG: 'pcm',
}

export function localeFromAcceptLanguage(header?: string | null): LocaleId | null {
  if (!header) return null
  const parts = header.split(',').map(p => {
    const [tag, ...params] = p.trim().split(';')
    const q = params.find(x => x.trim().startsWith('q='))
    const quality = q ? parseFloat(q.split('=')[1]) : 1
    return { tag: tag.trim().toLowerCase(), quality: isNaN(quality) ? 0 : quality }
  }).sort((a, b) => b.quality - a.quality)
  for (const p of parts) {
    const base = p.tag.split('-')[0]
    // Portuguese Brazil vs Portugal both map to pt
    if (p.tag.startsWith('zh')) return 'zh'
    if (p.tag === 'nb' || p.tag === 'nn' || p.tag === 'no') continue
    if (isLocale(base)) return base
    if (p.tag === 'fil') continue
  }
  return null
}

export function localeFromCountry(code?: string | null): LocaleId | null {
  if (!code) return null
  return COUNTRY_LOCALE[code.trim().toUpperCase()] || null
}
