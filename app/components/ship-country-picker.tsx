'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronDown, Search, X } from 'lucide-react'
import COUNTRIES from '@/data/ship-countries.json'
import { useI18n } from '@/components/i18n-provider'

/** Searchable "Ships to" picker: every ISO country, plus the old region quick groups. Value is an ISO code
 *  ('DE'), a region group id ('eu-ch', 'worldwide'...) or 'all'. */
const UI: Record<string, { any: string; search: string; groups: string; countries: string; none: string; clear: string }> = {
  en: { any: 'Ships to — any country', search: 'Search a country', groups: 'Quick groups', countries: 'All countries', none: 'No country found', clear: 'Clear' },
  sv: { any: 'Skickar till — alla länder', search: 'Sök ett land', groups: 'Snabbval', countries: 'Alla länder', none: 'Inget land hittades', clear: 'Rensa' },
  de: { any: 'Versand nach — alle Länder', search: 'Land suchen', groups: 'Schnellauswahl', countries: 'Alle Länder', none: 'Kein Land gefunden', clear: 'Zurücksetzen' },
  es: { any: 'Envío a — cualquier país', search: 'Buscar un país', groups: 'Grupos rápidos', countries: 'Todos los países', none: 'Ningún país encontrado', clear: 'Borrar' },
  fr: { any: 'Livraison — tous pays', search: 'Chercher un pays', groups: 'Groupes rapides', countries: 'Tous les pays', none: 'Aucun pays trouvé', clear: 'Effacer' },
}

function flag(code: string) {
  if (!/^[A-Z]{2}$/.test(code)) return ''
  return String.fromCodePoint(...[...code].map(c => 0x1f1e6 + c.charCodeAt(0) - 65))
}

const fold = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

export function ShipCountryPicker({ value, onChange, locale, groups }: {
  value: string
  onChange: (v: string) => void
  locale: string
  groups: { id: string; label: string }[]
}) {
  const { t } = useI18n()
  const base = UI[locale] || UI.en
  // translated in all 26 locales (messages.ts); the local table keeps the older quick-group / clear wording
  const ui = { ...base, any: t('shipAnyCountry'), search: t('uiSearchCountry'), none: t('uiNoCountryFound'), groups: t('shipQuickGroups'), countries: t('allCountries'), clear: t('clear') }
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [hi, setHi] = useState(0)
  const box = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLUListElement>(null)

  const countries = useMemo(() => {
    let dn: Intl.DisplayNames | null = null
    try { dn = new Intl.DisplayNames([locale, 'en'], { type: 'region' }) } catch { dn = null }
    const rows = (COUNTRIES as [string, string][]).map(([code, en]) => {
      let name = en
      try { name = (dn && dn.of(code)) || en } catch { /* keep English */ }
      return { code, name, en, key: fold(name + ' ' + en + ' ' + code) }
    })
    return rows.sort((a, b) => a.name.localeCompare(b.name, locale))
  }, [locale])

  const fq = fold(q.trim())
  const shownGroups = fq ? groups.filter(g => fold(g.label).includes(fq)) : groups
  const shownCountries = fq
    ? countries.filter(c => c.key.includes(fq)).sort((a, b) => Number(!fold(a.name).startsWith(fq)) - Number(!fold(b.name).startsWith(fq)))
    : countries
  const options = [...shownGroups.map(g => ({ v: g.id, label: g.label, f: g.id === 'worldwide' ? '🌍' : '' })), ...shownCountries.map(c => ({ v: c.code, label: c.name, f: flag(c.code) }))]

  const current = value === 'all' ? null
    : groups.find(g => g.id === value)?.label || countries.find(c => c.code === value)?.name || value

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

  const pick = (v: string) => { onChange(v); setOpen(false); setQ('') }

  return (
    <div ref={box} className="relative min-w-0" data-bl="ship-country-picker">
      <button
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen(o => !o)}
        className={`flex h-9 w-full min-w-0 items-center gap-1.5 rounded-full border px-3 text-sm ${current ? 'border-primary bg-primary text-primary-foreground' : 'border-border bg-card text-foreground'}`}
      >
        <span className="truncate">{current ? `${flag(value)} ${current}`.trim() : ui.any}</span>
        <ChevronDown className="ml-auto h-4 w-4 flex-shrink-0" aria-hidden />
      </button>
      {current && (
        <span className="sr-only">{ui.any}</span>
      )}
      {open && (
        <div className="absolute left-0 z-50 mt-1 w-72 max-w-[90vw] rounded-2xl border border-border bg-popover text-popover-foreground shadow-xl">
          <div className="flex items-center gap-2 border-b border-border px-3 py-2">
            <Search className="h-4 w-4 flex-shrink-0 text-muted-foreground" aria-hidden />
            <input
              ref={input}
              value={q}
              onChange={e => setQ(e.target.value)}
              placeholder={ui.search}
              aria-label={ui.search}
              role="combobox"
              aria-expanded
              aria-controls="ship-country-list"
              className="h-8 w-full min-w-0 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground"
              onKeyDown={e => {
                if (e.key === 'ArrowDown') { e.preventDefault(); setHi(h => Math.min(options.length - 1, h + 1)) }
                else if (e.key === 'ArrowUp') { e.preventDefault(); setHi(h => Math.max(0, h - 1)) }
                else if (e.key === 'Enter') { e.preventDefault(); if (options[hi]) pick(options[hi].v) }
                else if (e.key === 'Escape') { setOpen(false) }
              }}
            />
            {value !== 'all' && (
              <button type="button" onClick={() => pick('all')} className="inline-flex items-center gap-1 rounded-full border border-border px-2 py-0.5 text-xs text-foreground hover:border-primary">
                <X className="h-3 w-3" aria-hidden />{ui.clear}
              </button>
            )}
          </div>
          <ul ref={list} id="ship-country-list" role="listbox" className="max-h-80 overflow-y-auto py-1 text-sm">
            {options.length === 0 && <li className="px-3 py-2 text-muted-foreground">{ui.none}</li>}
            {options.map((o, i) => (
              <li key={o.v}>
                {i === 0 && shownGroups.length > 0 && <div className="px-3 pb-1 pt-1 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{ui.groups}</div>}
                {i === shownGroups.length && <div className="px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">{ui.countries} ({shownCountries.length})</div>}
                <button
                  type="button"
                  role="option"
                  data-i={i}
                  aria-selected={o.v === value}
                  onMouseEnter={() => setHi(i)}
                  onClick={() => pick(o.v)}
                  className={`flex w-full items-center gap-2 px-3 py-1.5 text-left ${i === hi ? 'bg-primary text-primary-foreground' : 'text-foreground'} ${o.v === value ? 'font-semibold' : ''}`}
                >
                  <span className="w-5 flex-shrink-0 text-center" aria-hidden>{o.f}</span>
                  <span className="truncate">{o.label}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
