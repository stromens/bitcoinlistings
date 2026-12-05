'use client'
import { useState } from 'react'
import { proxied } from '@/lib/img-proxy'

/** Small product photo loaded straight from the shop's own CDN. Falls back to a dark/orange
 *  branded tile with the shop icon (or the site mark) — never an invented product photo. */
export function ProductThumb({ src, name, size = 48, fav }: { src?: string; name: string; size?: number; fav?: string }) {
  const [favBad, setFavBad] = useState(false)
  const [step, setStep] = useState(0)   // 0 = shop's own URL, 1 = same-origin proxy, 2 = give up
  const failed = step >= 2 || (step === 1 && !proxied(src || ''))
  const cur = step === 1 ? proxied(src || '') : src
  const box = { width: size, height: size }
  if (!src || failed) {
    const icon = fav && !favBad ? fav : '/favicon.svg'
    const inner = Math.max(14, Math.round(size * 0.62))
    return (
      <span style={box} aria-hidden="true" title={name}
        className="flex-shrink-0 rounded-md bg-[hsl(30_10%_7%)] ring-1 ring-primary/30 flex items-center justify-center overflow-hidden">
        <span className="flex items-center justify-center rounded-[5px] bg-white" style={{ width: inner, height: inner }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={icon} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer"
            onError={() => { if (fav && !favBad) setFavBad(true) }}
            style={{ width: Math.round(inner * 0.78), height: Math.round(inner * 0.78) }} className="object-contain" />
        </span>
      </span>
    )
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={cur} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" style={box}
      onError={() => setStep(s => s + 1)}
      className="flex-shrink-0 rounded-md object-cover bg-white border border-gray-200 dark:border-gray-600" />
  )
}
