'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { LocateFixed, Loader2 } from 'lucide-react'
import { useI18n } from '@/components/i18n-provider'

export function NearMe({ codes }: { codes: string[] }) {
  const router = useRouter()
  const { t, locale } = useI18n()
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const known = new Set(codes.map(c => c.toUpperCase()))

  const find = () => {
    if (!navigator.geolocation) {
      setMsg(t('nearNoGeo'))
      return
    }
    setBusy(true)
    setMsg('')
    navigator.geolocation.getCurrentPosition(async (pos) => {
      try {
        const url = `https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${pos.coords.latitude}&longitude=${pos.coords.longitude}&localityLanguage=${locale === 'pcm' ? 'en' : locale}`
        const r = await fetch(url)
        const j = await r.json()
        const code = String(j.countryCode || '').toUpperCase()
        if (code && known.has(code)) {
          router.push('/country/' + code.toLowerCase())
          return
        }
        setMsg(code ? t('nearNoShops', { country: j.countryName || code }) : t('nearUnknownCountry'))
      } catch {
        setMsg(t('nearLookupFailed'))
      } finally {
        setBusy(false)
      }
    }, () => {
      setBusy(false)
      setMsg(t('nearDeclined'))
    }, { timeout: 10000, maximumAge: 300000 })
  }

  return (
    <div>
      <button
        type="button"
        onClick={find}
        disabled={busy}
        className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2 text-sm font-medium hover:border-primary/40"
      >
        {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <LocateFixed className="h-4 w-4" />}
        {t('nearMe')}
      </button>
      {msg && <p className="mt-2 text-sm text-muted-foreground">{msg}</p>}
    </div>
  )
}
