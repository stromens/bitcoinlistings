'use client'

import { useState } from 'react'
import { useRouter } from 'next/navigation'
import { SearchSuggest } from '@/components/search-suggest'

export function HomeSearch() {
  const router = useRouter()
  const [q, setQ] = useState('')

  const go = (v?: string) => {
    const term = (typeof v === 'string' ? v : q).trim()
    if (term) router.push('/search?q=' + encodeURIComponent(term))
    else router.push('/search')
  }

  return (
    <SearchSuggest
      value={q}
      onChange={setQ}
      onSubmit={go}
      filters={{ country: 'all', category: 'all', payment: 'all' }}
      size="hero"
    />
  )
}
