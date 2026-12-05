'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronDown, Search } from 'lucide-react'
import { useI18n } from '@/components/i18n-provider'
import COUNTRIES from '@/data/ship-countries.json'
import { saveShipChoice } from '@/lib/visitor-ship-client'

/** Low-key "Ships to" country dropdown for the /admin/browse filter bar (GET form).
 *  Searchable, flag + country name. Writes the `ship` field: ISO code, or "all" (= any country, also clears a geo preselect).
 *  Picking a country submits the form (same Apply behaviour as the other controls). */
function flag(code: string) {
  if (!/^[A-Z]{2}$/.test(code)) return ''
  return String.fromCodePoint(...[...code].map(c => 0x1f1e6 + c.charCodeAt(0) - 65))
}
const fold = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

export function BrowseShipFilter({ value, className, onPick }: { value: string; className?: string; onPick?: (v: string) => void }) {
  const { t, locale } = useI18n()
  const [val, setVal] = useState(value)
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [hi, setHi] = useState(0)
  const box = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const hidden = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLUListElement>(null)

  const countries = useMemo(() => {
    let dn: Intl.DisplayNames | null = null
    try { dn = new Intl.DisplayNames([locale === 'pcm' ? 'en' : locale], { type: 'region' }) } catch { dn = null }
    return (COUNTRIES as [string, string][]).map(([code, en]) => {
      let name = en
      try { name = (dn && dn.of(code)) || en } catch { /* keep */ }
      return { code, name, key: fold(name + ' ' + en + ' ' + code) }
    }).sort((a, b) => a.name.localeCompare(b.name, locale === 'pcm' ? 'en' : locale))
  }, [locale])

  const fq = fold(q.trim())
  const shown = fq
    ? countries.filter(c => c.key.includes(fq)).sort((a, b) => Number(!fold(a.name).startsWith(fq)) - Number(!fold(b.name).startsWith(fq)))
    : countries
  const options = [{ code: 'all', name: t('uiAnyCountry'), f: '' }, ...shown.map(c => ({ ...c, f: flag(c.code) }))]
  const cur = val && val !== 'all' ? countries.find(c => c.code === val) : null

  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false) }
    document.addEventListener('mousedown', onDoc)
    setTimeout(() => input.current?.focus(), 0)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [open])
  useEffect(() => { setHi(0) }, [q])
  useEffect(() => {
    const el = list.current?.querySelector(`[data-i="${hi}"]`) as HTMLElement | null
    el?.scrollIntoView({ block: 'nearest' })
  }, [hi])

  const pick = (v: string) => {
    saveShipChoice(v)
    setVal(v)
    setOpen(false)
    setQ('')
    if (onPick) { onPick(v); return }
    if (hidden.current) {
      hidden.current.value = v
      const form = hidden.current.form
      if (form) {
        const pg = form.querySelector('input[name="page"]') as HTMLInputElement | null
        if (pg) pg.disabled = true
        form.requestSubmit()
      }
    }
  }

  return (
    <div ref={box} className="relative min-w-0" data-bl="browse-ship-filter">
      <input ref={hidden} type="hidden" name="ship" value={val || ''} disabled={!val} />
      <button type="button" aria-haspopup="listbox" aria-expanded={open} aria-label={t('uiShipsTo')} onClick={() => setOpen(o => !o)}
        className={`${className || ''} inline-flex items-center gap-1.5 whitespace-nowrap`}>
        <span className="text-muted-foreground lg:hidden">{t('uiShipsTo')}</span>
        {cur ? <span className="truncate"><span aria-hidden>{flag(cur.code)}</span> {cur.name}</span> : <span className="truncate">{t('uiAnyCountry')}</span>}
        <ChevronDown className="h-3.5 w-3.5 flex-shrink-0 text-muted-foreground" aria-hidden />
      </button>
      {open && (
        <div className="absolute left-0 z-50 mt-1 w-72 max-w-[calc(100vw-2rem)] rounded-md border bg-popover text-popover-foreground shadow-lg">
          <div className="flex items-center gap-2 border-b px-3 py-2">
            <Search className="h-4 w-4 flex-shrink-0 text-muted-foreground" aria-hidden />
            <input ref={input} value={q} onChange={e => setQ(e.target.value)} placeholder={t('uiSearchCountry')} aria-label={t('uiSearchCountry')}
              role="combobox" aria-expanded aria-controls="browse-ship-list"
              className="h-7 w-full min-w-0 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
              onKeyDown={e => {
                if (e.key === 'ArrowDown') { e.preventDefault(); setHi(h => Math.min(options.length - 1, h + 1)) }
                else if (e.key === 'ArrowUp') { e.preventDefault(); setHi(h => Math.max(0, h - 1)) }
                else if (e.key === 'Enter') { e.preventDefault(); if (options[hi]) pick(options[hi].code) }
                else if (e.key === 'Escape') { setOpen(false) }
              }} />
          </div>
          <ul ref={list} id="browse-ship-list" role="listbox" className="max-h-72 overflow-y-auto py-1 text-sm">
            {options.length === 1 && <li className="px-3 py-2 text-muted-foreground">{t('uiNoCountryFound')}</li>}
            {options.map((o, i) => (
              <li key={o.code}>
                <button type="button" role="option" data-i={i} aria-selected={o.code === (val || 'all')} onMouseEnter={() => setHi(i)} onClick={() => pick(o.code)}
                  className={`flex w-full items-center gap-2 px-3 py-1.5 text-left ${i === hi ? 'bg-muted' : ''} ${o.code === (val || 'all') ? 'font-semibold' : ''}`}>
                  <span className="w-5 flex-shrink-0 text-center" aria-hidden>{o.f}</span>
                  <span className="truncate">{o.name}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

/** Low-key "include unknown" checkbox. Default on: when unchecked a hidden shipu=0 is submitted. */
export function BrowseShipUnknownToggle({ checked }: { checked: boolean }) {
  const { t } = useI18n()
  const [on, setOn] = useState(checked)
  return (
    <label className="inline-flex h-9 cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
      <input type="hidden" name="shipu" value="0" disabled={on} />
      <input type="checkbox" checked={on} className="h-3.5 w-3.5 accent-foreground"
        onChange={e => {
          const v = e.target.checked
          setOn(v)
          const form = e.currentTarget.form
          setTimeout(() => form?.requestSubmit(), 0)
        }} />
      <span className="lg:hidden">{t('uiIncludeUnknownLong')}</span><span className="hidden lg:inline">{t('uiIncludeUnknown')}</span>
    </label>
  )
}

/** Low-key "include out of stock" checkbox. Default off: only explicit sold-out is hidden; unknown stock stays. oos=1 includes sold out. */
export function BrowseOosToggle({ checked }: { checked: boolean }) {
  const { t } = useI18n()
  const [on, setOn] = useState(checked)
  return (
    <label className="inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
      <input type="checkbox" name="oos" value="1" checked={on} className="h-3.5 w-3.5 accent-foreground"
        onChange={e => {
          const v = e.target.checked
          setOn(v)
          const form = e.currentTarget.form
          setTimeout(() => form?.requestSubmit(), 0)
        }} />
      <span>{t('uiIncludeOos')}</span>
    </label>
  )
}
