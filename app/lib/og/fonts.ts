import { existsSync, readFileSync } from 'fs'
import { join } from 'path'

function fontDir(): string {
  const candidates = [
    join(process.cwd(), 'lib/og/fonts'),
    join(process.cwd(), 'app/lib/og/fonts'),
    join(__dirname, 'fonts'),
  ]
  return candidates.find(d => existsSync(join(d, 'sans-regular.ttf'))) || candidates[0]
}

let cached: { name: string; data: Buffer; weight: 400 | 700; style: 'normal' }[] | null = null

export function ogFonts() {
  if (cached) return cached
  const dir = fontDir()
  cached = [
    { name: 'Sans', data: readFileSync(join(dir, 'sans-regular.ttf')), weight: 400, style: 'normal' },
    { name: 'Sans', data: readFileSync(join(dir, 'sans-bold.ttf')), weight: 700, style: 'normal' },
  ]
  return cached
}

/** Liberation Sans covers Latin, Cyrillic, Greek, Vietnamese. Other scripts fall back to English on the image. */
const FONT_OK = new Set([
  'en', 'es', 'fr', 'pt', 'ru', 'id', 'de', 'pcm', 'sw', 'tr', 'vi', 'it', 'sv', 'nl', 'pl',
])

export function ogLocale(locale: string | null | undefined): string {
  return locale && FONT_OK.has(locale) ? locale : 'en'
}
