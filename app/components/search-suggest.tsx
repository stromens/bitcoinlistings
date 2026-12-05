'use client'

import { useEffect, useRef, useState } from 'react'
import { useBackToClose } from '@/hooks/use-back-to-close'
import { useRouter } from 'next/navigation'
import { Search, Loader2 } from 'lucide-react'
import { ShopIcon } from '@/components/shop-icon'
import { PaymentBadge } from '@/components/payment-badge'
import { Input } from '@/components/ui/input'
import { ProductThumb } from '@/components/product-thumb'
import { useI18n } from '@/components/i18n-provider'
import { shopPath } from '@/lib/shop-slug'
import { outboundRel } from '@/lib/affiliates'

interface SuggestBusiness {
  id: string; name: string; website?: string; fav?: string; lightningAccepted: boolean; country: string; flagUrl: string
  category?: string; matched: string[]; sells?: string; products?: { title: string; url: string; img?: string }[]
  vetStatus?: string | null
}

interface Props {
  value: string
  onChange: (v: string) => void
  onSubmit: (v?: string) => void
  filters: { country: string; lightning?: string; category: string; payment?: string }
  size?: 'hero' | 'bar'
  autoFocus?: boolean
  placeholder?: string
  noSuggest?: boolean   // plain search box (the eSIM section searches its own store, not shops/terms)
}

export function SearchSuggest({ value, onChange, onSubmit, filters, size = 'bar', autoFocus = false, placeholder, noSuggest = false }: Props) {
  const { t, locale } = useI18n()
  const router = useRouter()
  const [open, setOpen] = useState(false)
  const [loading, setLoading] = useState(false)
  const [terms, setTerms] = useState<string[]>([])
  const [biz, setBiz] = useState<SuggestBusiness[]>([])
  const [active, setActive] = useState(-1)
  const boxRef = useRef<HTMLDivElement>(null)
  const reqId = useRef(0)

  useEffect(() => {
    const q = value.trim()
    if (q.length < 2 || noSuggest) { setTerms([]); setBiz([]); return }
    const id = ++reqId.current
    setLoading(true)
    const t = setTimeout(async () => {
      try {
        const params = new URLSearchParams({
          q,
          country: filters.country,
          category: filters.category,
          lightning: filters.lightning || 'all',
          payment: filters.payment || '',
        })
        if (locale !== 'en') params.set('lang', locale)
        const r = await fetch(`/api/suggest?${params}`)
        const j = await r.json()
        if (id !== reqId.current) return
        setTerms(j.terms || []); setBiz(j.businesses || []); setActive(-1)
      } catch { /* ignore */ } finally { if (id === reqId.current) setLoading(false) }
    }, 120)
    return () => clearTimeout(t)
  }, [value, filters.country, filters.lightning, filters.category, filters.payment])

  useEffect(() => {
    const h = (e: MouseEvent) => { if (boxRef.current && !boxRef.current.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [])

  const items: ({ kind: 'term'; term: string } | { kind: 'biz'; b: SuggestBusiness })[] = [
    ...terms.map(term => ({ kind: 'term' as const, term })),
    ...biz.map(b => ({ kind: 'biz' as const, b })),
  ]

  const choose = (i: number) => {
    const it = items[i]; if (!it) return
    if (it.kind === 'term') { onChange(it.term); onSubmit(it.term); setOpen(false) }
    else { setOpen(false); router.push(shopPath(it.b.id)) }
  }

  const showDrop = open && value.trim().length >= 2 && (items.length > 0 || loading)
  const dismissSuggest = useBackToClose(showDrop, () => setOpen(false))
  const hero = size === 'hero'

  return (
    <div className={`relative ${hero ? '' : 'mb-0'}`} ref={boxRef}>
      <Search className={`absolute left-4 top-1/2 -translate-y-1/2 text-muted-foreground z-10 ${hero ? 'h-5 w-5' : 'h-4 w-4'}`} />
      <Input
        placeholder={placeholder || t('searchPlaceholder')}
        value={value}
        autoFocus={autoFocus}
        onChange={(e) => { onChange(e.target.value); setOpen(true) }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown') { e.preventDefault(); setActive(a => Math.min(items.length - 1, a + 1)) }
          else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(a => Math.max(-1, a - 1)) }
          else if (e.key === 'Escape') dismissSuggest()
          else if (e.key === 'Enter') {
            e.preventDefault()
            if (active >= 0) choose(active)
            else { onSubmit(); setOpen(false) }
          }
        }}
        className={`pl-11 pr-4 bg-card shadow-sm ${hero ? 'h-14 text-base rounded-2xl' : 'h-11 text-base rounded-xl'}`}
        aria-autocomplete="list"
        role="combobox"
        aria-expanded={showDrop}
        aria-label={t('searchPlaceholder')}
      />
      {showDrop && (
        <div className="absolute z-50 mt-2 w-full rounded-2xl border bg-popover shadow-xl overflow-hidden" role="listbox">
          {loading && items.length === 0 && (
            <div className="flex items-center gap-2 p-3 text-sm text-muted-foreground"><Loader2 className="h-4 w-4 animate-spin" /> {t('searching')}</div>
          )}
          {terms.length > 0 && (
            <div className="px-3 pt-2 pb-1 flex flex-wrap gap-2">
              {terms.map((t, i) => (
                <button key={t} onMouseDown={(e) => { e.preventDefault(); choose(i) }}
                  className={`text-sm px-2.5 py-1 rounded-full border ${active === i ? 'bg-primary text-primary-foreground border-primary' : 'bg-muted/60 text-foreground border-border'}`}>
                  <Search className="inline h-3 w-3 mr-1" />{t}
                </button>
              ))}
            </div>
          )}
          {biz.length > 0 && (
            <ul className="max-h-[420px] overflow-y-auto py-1">
              {biz.map((b, j) => {
                const i = terms.length + j
                return (
                  <li key={b.id}>
                    <button onMouseDown={(e) => { e.preventDefault(); choose(i) }}
                      className={`w-full text-left px-3 py-2.5 flex gap-3 items-start ${active === i ? 'bg-accent' : 'hover:bg-muted/60'}`}>
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img src={b.flagUrl} alt="" className="w-5 h-5 rounded-sm mt-0.5 flex-shrink-0" />
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-1.5 font-medium">
                          <ShopIcon fav={b.fav} lightning={b.vetStatus === 'PASS_LN'} size={16} />
                          <span className="truncate">{b.name}</span>
                          <PaymentBadge status={b.vetStatus} />
                          <span className="text-xs text-muted-foreground font-normal ml-auto flex-shrink-0">{b.country}</span>
                        </span>
                        {b.sells && <span className="block text-xs text-muted-foreground truncate mt-0.5">{b.sells}</span>}
                        {b.matched.length > 0 && (
                          <span className="flex flex-wrap gap-1 mt-1">
                            {b.matched.filter(m => !(b.products || []).some(p => p.url && p.title === m)).map(m => (
                              <span key={m} className="text-[11px] px-1.5 rounded bg-amber-50 text-amber-900 dark:bg-amber-400/10 dark:text-amber-200">{m.length > 40 ? m.slice(0, 38) + '…' : m}</span>
                            ))}
                          </span>
                        )}
                      </span>
                    </button>
                    {(b.products || []).filter(p => p.url).length > 0 && (
                      <span className="block pl-11 pr-3 pb-2 -mt-1 space-y-0.5">
                        {(b.products || []).filter(p => p.url).slice(0, 2).map(p => (
                          <a key={p.url} href={p.url} target="_blank" rel={outboundRel(b.id, p.url)} onMouseDown={(e) => e.preventDefault()}
                            onClick={() => setOpen(false)}
                            className="flex items-center gap-2 text-xs text-primary hover:underline">
                            <ProductThumb src={p.img} name={b.name} size={40} fav={b.fav} />
                            <span className="truncate">{p.title}</span>
                          </a>
                        ))}
                      </span>
                    )}
                  </li>
                )
              })}
            </ul>
          )}
          <button onMouseDown={(e) => { e.preventDefault(); onSubmit(); setOpen(false) }}
            className="w-full text-left px-3 py-2.5 text-sm border-t text-primary hover:bg-muted/60">
            {t('seeAllResultsFor', { q: value.trim() })} →
          </button>
        </div>
      )}
    </div>
  )
}
