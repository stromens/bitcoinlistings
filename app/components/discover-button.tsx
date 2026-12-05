'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { Shuffle } from 'lucide-react'

export function DiscoverButton({ label = 'Surprise me' }: { label?: string }) {
  const router = useRouter()
  const [busy, setBusy] = useState(false)
  const go = async () => {
    if (busy) return
    setBusy(true)
    try {
      const r = await fetch('/api/discover')
      const d = await r.json()
      if (d.path) router.push(d.path)
    } finally {
      setBusy(false)
    }
  }
  return (
    <button
      type="button"
      onClick={go}
      disabled={busy}
      className="inline-flex items-center gap-2 rounded-full bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90"
    >
      <Shuffle className="h-4 w-4" />
      {label}
    </button>
  )
}
