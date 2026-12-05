'use client'
import { useState } from 'react'

/** The shop's own site icon (a local 128px copy under /shop-icons, or a
 *  verified URL). A neutral background keeps dark or transparent icons
 *  visible on the dark theme. The orange B tile is used only when no icon
 *  is on file, or the image fails to load. */
export function ShopIcon({ fav, lightning: _lightning, size = 16, className = '' }: { fav?: string; lightning: boolean; size?: number; className?: string }) {
  const [failed, setFailed] = useState(false)
  if (!fav || failed) {
    return (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src="/favicon.svg"
        alt=""
        width={size}
        height={size}
        style={{ width: size, height: size }}
        className={`flex-shrink-0 rounded-[4px] object-contain ${className}`}
      />
    )
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={fav} alt="" width={size} height={size} loading="lazy" decoding="async" referrerPolicy="no-referrer"
      onError={() => setFailed(true)} style={{ width: size, height: size, backgroundColor: '#f4f4f5' }}
      className={`flex-shrink-0 rounded-[4px] object-contain ${className}`} />
  )
}
