'use client'

import { useState } from 'react'
import { Check, Share2 } from 'lucide-react'

export function ShareLink({ title, label = 'Share', copiedLabel = 'Link copied' }: { title: string; label?: string; copiedLabel?: string }) {
  const [copied, setCopied] = useState(false)

  const share = async () => {
    const url = window.location.href
    if (navigator.share) {
      try { await navigator.share({ title, url }); return } catch { /* fall through */ }
    }
    await navigator.clipboard.writeText(url)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <button
      type="button"
      onClick={share}
      className="inline-flex items-center gap-1.5 text-sm font-medium text-foreground/80 hover:text-primary"
    >
      <Check className={`h-4 w-4 ${copied ? '' : 'hidden'}`} />
      <Share2 className={`h-4 w-4 ${copied ? 'hidden' : ''}`} />
      {copied ? copiedLabel : label}
    </button>
  )
}
