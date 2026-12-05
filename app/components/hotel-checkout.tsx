'use client'

import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { BedDouble, CalendarDays, Check, ExternalLink, MapPin, Star, Users, Zap } from 'lucide-react'
import { BetaPill } from '@/components/beta-pill'
import type { HotelRow, RoomRow } from '@/lib/hotels'

export type CheckoutStep = 'stay' | 'invoice' | 'booking' | 'confirmed' | 'refund'
type ProviderId = 'flashnet' | 'satora'

interface Estimate {
  provider: ProviderId
  label: string
  ok: boolean
  error?: string
  requiredSats: number | null
  providerFeeUsd: number | null
  providerFeeBps: number | null
  bridgeFeeUsd: number | null
  limits: { minUsd: number | null; maxUsd: number | null; minSats: number | null; maxSats: number | null }
  quoteTtlSec: number | null
}
interface EstimateResponse { ok: boolean; bookingUsd: number; ourFeeBps: number; ourFeeUsd: number; usdcUnits: string; estimates: Estimate[] }

const STEPS: Array<[CheckoutStep, string]> = [['stay', 'Stay'], ['invoice', 'Lightning invoice'], ['booking', 'Booking'], ['confirmed', 'Confirmation']]

const usd = (n: number) => `$${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
const sats = (n: number) => `${Math.round(n).toLocaleString('en-US')} sats`
const fmtDate = (d: string) => new Date(d + 'T12:00:00Z').toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' })

function href(step: CheckoutStep, hotelId: string, provider: ProviderId, roomId?: string | null) {
  const base = step === 'stay' ? '/admin/hotel-checkout' : `/admin/hotel-checkout/${step}`
  return `${base}?hotel=${encodeURIComponent(hotelId)}&provider=${provider}${roomId ? `&room=${encodeURIComponent(roomId)}` : ''}`
}

export function HotelCheckout(props: { step: CheckoutStep; hotel: HotelRow; hotels: HotelRow[]; stay: { location: string; checkIn: string; checkOut: string; rooms: string[]; nights: number }; travalaHref: string; provider: ProviderId; roomOptions: RoomRow[]; room: RoomRow | null }) {
  const { step, hotel, stay, provider, room } = props
  const bookingUsd = room ? room.usdTotal : hotel.usdTotal
  const nightUsd = room ? room.usdNight : hotel.usdNight
  const [data, setData] = useState<EstimateResponse | null>(null)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    let alive = true
    setData(null); setFailed(false)
    fetch(`/api/hotel-checkout/estimate?usd=${encodeURIComponent(bookingUsd.toFixed(2))}`)
      .then(r => r.json()).then(j => { if (alive) { if (j.ok) setData(j); else setFailed(true) } })
      .catch(() => { if (alive) setFailed(true) })
    return () => { alive = false }
  }, [bookingUsd])

  const chosen = useMemo(() => data?.estimates.find(e => e.provider === provider) || null, [data, provider])
  const guests = stay.rooms.reduce((a, r) => a + (Number(r.split(',')[0]) || 0), 0)

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 sm:py-8">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Hotel checkout</h1>
        <BetaPill />
        <span className="rounded-full border border-amber-500 bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-800 dark:bg-amber-950 dark:text-amber-200">Dry-run · admin</span>
      </div>

      <ol className="mt-5 flex flex-wrap items-center gap-2 text-sm">
        {STEPS.map(([s, label], i) => {
          const idx = STEPS.findIndex(x => x[0] === (step === 'refund' ? 'booking' : step))
          const active = s === step || (step === 'refund' && s === 'booking')
          return (
            <li key={s} className="flex items-center gap-2">
              <Link href={href(s, hotel.id, provider, room?.id)} className={`inline-flex items-center gap-2 rounded-full border px-3 py-1 font-medium ${active ? 'border-foreground bg-foreground text-background' : i < idx ? 'border-foreground/40' : 'text-muted-foreground'}`}>
                <span className="tabular-nums">{i + 1}</span>{label}
              </Link>
              {i < STEPS.length - 1 && <span className="text-muted-foreground">›</span>}
            </li>
          )
        })}
      </ol>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_380px]">
        <div className="min-w-0 space-y-6">
          <StayCard hotel={hotel} stay={stay} guests={guests} room={room} />
          {step === 'stay' && props.roomOptions.length > 0 && <RoomPicker options={props.roomOptions} room={room} hotel={hotel} provider={provider} step={step} nights={stay.nights} />}
          {step === 'stay' && <GuestForm />}
          {step === 'invoice' && <InvoicePanel chosen={chosen} data={data} failed={failed} hotel={hotel} provider={provider} room={room} bookingUsd={bookingUsd} />}
          {step === 'booking' && <BookingPanel chosen={chosen} hotel={hotel} provider={provider} room={room} bookingUsd={bookingUsd} />}
          {step === 'confirmed' && <ConfirmedPanel chosen={chosen} hotel={hotel} stay={stay} room={room} bookingUsd={bookingUsd} />}
          {step === 'refund' && <RefundPanel chosen={chosen} hotel={hotel} provider={provider} room={room} bookingUsd={bookingUsd} />}
        </div>
        <aside className="space-y-4">
          <PriceSummary hotel={hotel} nightUsd={nightUsd} bookingUsd={bookingUsd} stay={stay} data={data} chosen={chosen} failed={failed} />
          {step === 'stay' && <PayOptions hotel={hotel} provider={provider} travalaHref={props.travalaHref} chosen={chosen} room={room} />}
          <ProviderPicker data={data} provider={provider} hotel={hotel} step={step} room={room} />
        </aside>
      </div>
    </div>
  )
}

function StayCard({ hotel, stay, guests, room }: { hotel: HotelRow; stay: { location: string; checkIn: string; checkOut: string; nights: number }; guests: number; room: RoomRow | null }) {
  return (
    <section className="overflow-hidden rounded-2xl border bg-card">
      <div className="grid sm:grid-cols-[280px_1fr]">
        <div className="relative aspect-[4/3] bg-muted sm:aspect-auto sm:min-h-[210px]">
          {hotel.img ? <img src={hotel.img} alt="" referrerPolicy="no-referrer" className="absolute inset-0 h-full w-full object-cover" /> : <span className="absolute inset-0 flex items-center justify-center text-muted-foreground"><BedDouble className="h-10 w-10" /></span>}
        </div>
        <div className="flex flex-col gap-3 p-4 sm:p-5">
          <div className="flex items-start gap-2">
            <h2 className="flex-1 text-xl font-bold leading-tight">{hotel.name}</h2>
            {hotel.rating != null && <span className="shrink-0 rounded-md bg-primary px-1.5 py-0.5 text-sm font-semibold text-primary-foreground tabular-nums">{hotel.rating.toFixed(1)}</span>}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            {hotel.stars > 0 && <span className="inline-flex items-center gap-0.5">{Array.from({ length: hotel.stars }, (_, i) => <Star key={i} className="h-3.5 w-3.5 fill-current" />)}</span>}
            {(hotel.headline || hotel.address) && <span className="inline-flex items-center gap-1"><MapPin className="h-3.5 w-3.5" />{[hotel.headline, hotel.address].filter(Boolean).join(' · ')}</span>}
          </div>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <div><dt className="text-xs text-muted-foreground">Check-in</dt><dd className="font-semibold inline-flex items-center gap-1.5"><CalendarDays className="h-4 w-4" />{fmtDate(stay.checkIn)}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Check-out</dt><dd className="font-semibold inline-flex items-center gap-1.5"><CalendarDays className="h-4 w-4" />{fmtDate(stay.checkOut)}</dd></div>
            <div><dt className="text-xs text-muted-foreground">Guests</dt><dd className="font-semibold inline-flex items-center gap-1.5"><Users className="h-4 w-4" />{guests} adults · 1 room</dd></div>
            <div><dt className="text-xs text-muted-foreground">Nights</dt><dd className="font-semibold">{stay.nights}</dd></div>
          </dl>
          {room && <p className="inline-flex items-center gap-1.5 text-sm font-semibold"><BedDouble className="h-4 w-4" />{room.name}{room.meal ? <span className="font-normal text-muted-foreground"> · {room.meal}</span> : null}</p>}
          {(room ? room.refundable === true : hotel.freeCancel) && <p className="text-sm font-medium text-emerald-600 dark:text-emerald-400">Free cancellation</p>}
        </div>
      </div>
    </section>
  )
}

function GuestForm() {
  const cls = 'mt-1 w-full rounded-lg border bg-background px-3 py-2 text-sm'
  return (
    <section className="rounded-2xl border bg-card p-4 sm:p-5">
      <h3 className="text-lg font-bold">Guest</h3>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <label className="text-sm font-medium">First name<input className={cls} defaultValue="Jane" readOnly /></label>
        <label className="text-sm font-medium">Last name<input className={cls} defaultValue="Doe" readOnly /></label>
        <label className="text-sm font-medium sm:col-span-2">Email<input className={cls} defaultValue="guest@example.com" readOnly /></label>
      </div>
    </section>
  )
}

function PriceSummary({ hotel, nightUsd, bookingUsd, stay, data, chosen, failed }: { hotel: HotelRow; nightUsd: number; bookingUsd: number; stay: { nights: number }; data: EstimateResponse | null; chosen: Estimate | null; failed: boolean }) {
  const usdc = data ? Number(data.usdcUnits) / 1e6 : null
  return (
    <section className="rounded-2xl border bg-card p-4 sm:p-5">
      <h3 className="text-lg font-bold">Price</h3>
      <dl className="mt-3 space-y-2 text-sm">
        <div className="flex justify-between gap-3"><dt className="text-muted-foreground">{usd(nightUsd)} × {stay.nights} nights</dt><dd className="font-medium tabular-nums">{usd(bookingUsd)}</dd></div>
        <div className="flex justify-between gap-3"><dt className="text-muted-foreground">USDC on Base for Travala</dt><dd className="font-medium tabular-nums">{usdc != null ? `${usdc.toFixed(2)} USDC` : '…'}</dd></div>
        <div className="flex justify-between gap-3"><dt className="text-muted-foreground">{chosen ? `${chosen.label} fee` : 'Swap fee'}</dt><dd className="font-medium tabular-nums">{chosen?.ok && chosen.providerFeeUsd != null ? `${usd(chosen.providerFeeUsd)}${chosen.providerFeeBps != null ? ` (${(chosen.providerFeeBps / 100).toFixed(2)}%)` : ''}` : failed ? '—' : '…'}</dd></div>
        {data && data.ourFeeBps > 0 && <div className="flex justify-between gap-3"><dt className="text-muted-foreground">Service fee</dt><dd className="font-medium tabular-nums">{usd(data.ourFeeUsd)}</dd></div>}
        <div className="flex items-baseline justify-between gap-3 border-t pt-3">
          <dt className="font-bold">Pay with Lightning</dt>
          <dd className="text-right">
            <span className="block text-2xl font-bold tabular-nums">{chosen?.ok && chosen.requiredSats != null ? sats(chosen.requiredSats) : failed ? '—' : '…'}</span>
            <span className="block text-xs text-muted-foreground tabular-nums">≈ {usd(bookingUsd + (chosen?.providerFeeUsd || 0) + (data?.ourFeeUsd || 0))}</span>
          </dd>
        </div>
      </dl>
    </section>
  )
}

function PayOptions({ hotel, provider, travalaHref, chosen, room }: { hotel: HotelRow; provider: ProviderId; travalaHref: string; chosen: Estimate | null; room: RoomRow | null }) {
  return (
    <section className="grid grid-cols-2 gap-3">
      <Link href={href('invoice', hotel.id, provider, room?.id)} className="flex flex-col items-center justify-center rounded-2xl bg-primary px-4 py-4 text-center text-primary-foreground hover:bg-primary/90">
        <span className="inline-flex items-center gap-2 text-base font-bold"><Zap className="h-5 w-5" />Pay with Lightning</span>
        {chosen?.ok && chosen.requiredSats != null && <span className="mt-0.5 text-sm font-semibold tabular-nums">{sats(chosen.requiredSats)}</span>}
      </Link>
      <a href={travalaHref} target="_blank" rel="sponsored noopener" className="flex flex-col items-center justify-center rounded-2xl border-2 border-foreground px-4 py-4 text-center font-bold hover:bg-accent">
        <span className="inline-flex items-center gap-2 text-base">Pay on Travala<ExternalLink className="h-4 w-4" /></span>
      </a>
    </section>
  )
}

function ProviderPicker({ data, provider, hotel, step, room }: { data: EstimateResponse | null; provider: ProviderId; hotel: HotelRow; step: CheckoutStep; room: RoomRow | null }) {
  const rows: Array<{ id: ProviderId; label: string }> = [{ id: 'flashnet', label: 'Flashnet Orchestra' }, { id: 'satora', label: 'Satora' }]
  return (
    <section className="rounded-2xl border bg-card p-4">
      <h3 className="text-sm font-bold">Swap provider</h3>
      <ul className="mt-2 divide-y">
        {rows.map(r => {
          const e = data?.estimates.find(x => x.provider === r.id)
          return (
            <li key={r.id}>
              <Link href={href(step, hotel.id, r.id)} className="flex items-center gap-3 py-2 text-sm">
                <span className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${provider === r.id ? 'border-foreground bg-foreground text-background' : ''}`}>{provider === r.id && <Check className="h-3 w-3" />}</span>
                <span className="flex-1 font-medium">{r.label}{r.id === 'flashnet' && <span className="ml-1.5 text-xs text-muted-foreground">preferred</span>}</span>
                <span className="text-right tabular-nums">
                  {e?.ok && e.requiredSats != null ? sats(e.requiredSats) : '…'}
                  {e?.ok && e.providerFeeUsd != null && <span className="block text-xs text-muted-foreground">fee {usd(e.providerFeeUsd)}</span>}
                </span>
              </Link>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function DryInvoice({ satsAmount }: { satsAmount: number | null }) {
  // Not a BOLT11 invoice: a plain text placeholder, so the QR can never be paid.
  const text = `DRY-RUN — no Lightning invoice issued${satsAmount != null ? ` — ${Math.round(satsAmount)} sats` : ''}`
  const [qr, setQr] = useState<string>('')
  useEffect(() => {
    import('qrcode').then(q => q.toDataURL(text, { margin: 1, width: 520, errorCorrectionLevel: 'M' })).then(setQr).catch(() => {})
  }, [text])
  return (
    <div className="flex flex-col items-center gap-3">
      <div className="relative rounded-xl border bg-white p-3">
        {qr ? <img src={qr} alt="" className="h-[240px] w-[240px] opacity-30" /> : <div className="h-[240px] w-[240px] bg-muted" />}
        <span className="absolute inset-0 flex items-center justify-center"><span className="rounded-full bg-foreground px-3 py-1 text-sm font-bold text-background">DRY-RUN</span></span>
      </div>
      <code className="max-w-full break-all rounded-lg bg-muted px-3 py-2 text-xs">{text}</code>
    </div>
  )
}

function InvoicePanel({ chosen, data, failed, hotel, provider, room, bookingUsd }: { chosen: Estimate | null; data: EstimateResponse | null; failed: boolean; hotel: HotelRow; provider: ProviderId; room: RoomRow | null; bookingUsd: number }) {
  return (
    <section className="rounded-2xl border bg-card p-4 sm:p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-lg font-bold inline-flex items-center gap-2"><Zap className="h-5 w-5" />Lightning invoice</h3>
        <span className="text-sm text-muted-foreground">{chosen?.label || ''}{chosen?.quoteTtlSec ? ` · quote ${chosen.quoteTtlSec / 60} min` : ''}</span>
      </div>
      <div className="mt-4 grid gap-6 md:grid-cols-[260px_1fr]">
        <DryInvoice satsAmount={chosen?.ok ? chosen.requiredSats : null} />
        <div className="space-y-4">
          <div>
            <p className="text-4xl font-bold tabular-nums">{chosen?.ok && chosen.requiredSats != null ? sats(chosen.requiredSats) : failed ? '—' : '…'}</p>
            <p className="text-sm text-muted-foreground tabular-nums">≈ {usd(bookingUsd + (chosen?.providerFeeUsd || 0) + (data?.ourFeeUsd || 0))}</p>
          </div>
          <ol className="space-y-2 text-sm">
            {[
              ['Invoice shown', 'done'],
              ['Lightning payment received', 'pending'],
              ['USDC on Base delivered', 'pending'],
              ['Travala booking', 'pending'],
            ].map(([label, st], i) => (
              <li key={label} className="flex items-center gap-2">
                <span className={`flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-bold ${st === 'done' ? 'bg-foreground text-background' : 'border text-muted-foreground'}`}>{i + 1}</span>
                <span className={st === 'done' ? 'font-semibold' : 'text-muted-foreground'}>{label}</span>
              </li>
            ))}
          </ol>
          <div className="flex flex-wrap gap-2">
            <Link href={href('booking', hotel.id, provider, room?.id)} className="inline-flex items-center rounded-full bg-foreground px-4 py-2 text-sm font-semibold text-background">Simulate paid →</Link>
            <Link href={href('refund', hotel.id, provider, room?.id)} className="inline-flex items-center rounded-full border px-4 py-2 text-sm font-semibold hover:bg-accent">Simulate booking failure →</Link>
          </div>
        </div>
      </div>
    </section>
  )
}

function BookingPanel({ chosen, hotel, provider, room, bookingUsd }: { chosen: Estimate | null; hotel: HotelRow; provider: ProviderId; room: RoomRow | null; bookingUsd: number }) {
  const rows: Array<[string, string]> = [
    ['Lightning payment received', 'simulated'],
    ['USDC on Base delivered to site wallet', 'simulated'],
    ['Travala price re-quoted', usd(bookingUsd)],
    ['Travala booking (USDC on Base, x402)', 'not sent · dry-run'],
  ]
  return (
    <section className="rounded-2xl border bg-card p-4 sm:p-6">
      <h3 className="text-lg font-bold">Booking</h3>
      <ul className="mt-3 divide-y text-sm">
        {rows.map(([a, b]) => <li key={a} className="flex justify-between gap-3 py-2.5"><span>{a}</span><span className="font-semibold tabular-nums">{b}</span></li>)}
      </ul>
      <div className="mt-4 flex flex-wrap gap-2">
        <Link href={href('confirmed', hotel.id, provider, room?.id)} className="inline-flex items-center rounded-full bg-foreground px-4 py-2 text-sm font-semibold text-background">Simulate booked →</Link>
        <Link href={href('refund', hotel.id, provider, room?.id)} className="inline-flex items-center rounded-full border px-4 py-2 text-sm font-semibold hover:bg-accent">Simulate failure →</Link>
      </div>
    </section>
  )
}

function ConfirmedPanel({ chosen, hotel, stay, room, bookingUsd }: { chosen: Estimate | null; hotel: HotelRow; stay: { checkIn: string; checkOut: string; nights: number }; room: RoomRow | null; bookingUsd: number }) {
  return (
    <section className="rounded-2xl border bg-card p-4 sm:p-6">
      <div className="flex items-center gap-3">
        <span className="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-600 text-white"><Check className="h-6 w-6" /></span>
        <div><h3 className="text-lg font-bold">Booking confirmed</h3><p className="text-sm text-muted-foreground">Dry-run · no booking made</p></div>
      </div>
      <dl className="mt-4 grid gap-3 text-sm sm:grid-cols-2">
        <div><dt className="text-xs text-muted-foreground">Hotel</dt><dd className="font-semibold">{hotel.name}</dd></div>
        <div><dt className="text-xs text-muted-foreground">Booking code</dt><dd className="font-semibold">DRYRUN-0000</dd></div>
        <div><dt className="text-xs text-muted-foreground">Stay</dt><dd className="font-semibold">{fmtDate(stay.checkIn)} → {fmtDate(stay.checkOut)} · {stay.nights} nights</dd></div>
        {room && <div><dt className="text-xs text-muted-foreground">Room</dt><dd className="font-semibold">{room.name}{room.meal ? ` · ${room.meal}` : ''}</dd></div>}
        <div><dt className="text-xs text-muted-foreground">Paid</dt><dd className="font-semibold tabular-nums">{chosen?.ok && chosen.requiredSats != null ? sats(chosen.requiredSats) : '—'} <span className="font-normal text-muted-foreground">via {chosen?.label || ''}</span></dd></div>
        <div><dt className="text-xs text-muted-foreground">Guest</dt><dd className="font-semibold">Jane Doe</dd></div>
      </dl>
    </section>
  )
}

function RefundPanel({ chosen, hotel, provider, room, bookingUsd }: { chosen: Estimate | null; hotel: HotelRow; provider: ProviderId; room: RoomRow | null; bookingUsd: number }) {
  const rows: Array<[string, string]> = [
    ['Lightning payment received', chosen?.ok && chosen.requiredSats != null ? sats(chosen.requiredSats) : '—'],
    ['USDC on Base delivered', `${usd(bookingUsd)} held in site wallet`],
    ['Travala booking', 'failed / price moved'],
    ['Refund case', 'open'],
  ]
  return (
    <section className="rounded-2xl border-2 border-red-500 bg-card p-4 sm:p-6">
      <h3 className="text-lg font-bold text-red-600 dark:text-red-400">Refund needed</h3>
      <ul className="mt-3 divide-y text-sm">
        {rows.map(([a, b]) => <li key={a} className="flex justify-between gap-3 py-2.5"><span>{a}</span><span className="font-semibold tabular-nums">{b}</span></li>)}
      </ul>
      <div className="mt-4 rounded-xl bg-muted p-3 text-sm">
        <p className="font-semibold">Refund path (stub, nothing sent)</p>
        <ul className="mt-1 list-disc space-y-1 pl-5">
          <li>Reverse swap USDC on Base → Lightning to a customer refund address ({chosen?.label || 'provider'})</li>
          <li>Or manual refund</li>
        </ul>
      </div>
      <div className="mt-4"><Link href={href('invoice', hotel.id, provider, room?.id)} className="inline-flex items-center rounded-full border px-4 py-2 text-sm font-semibold hover:bg-accent">← Back to invoice</Link></div>
    </section>
  )
}

function RoomPicker({ options, room, hotel, provider, step, nights }: { options: RoomRow[]; room: RoomRow | null; hotel: HotelRow; provider: ProviderId; step: CheckoutStep; nights: number }) {
  return (
    <section className="rounded-2xl border bg-card p-4 sm:p-5">
      <h3 className="text-lg font-bold">Room</h3>
      <ul className="mt-3 divide-y rounded-xl border">
        {options.map(r => {
          const on = room?.id === r.id
          return (
            <li key={r.id}>
              <Link href={href(step, hotel.id, provider, r.id)} className={`flex items-center gap-3 p-3 ${on ? 'bg-accent' : 'hover:bg-accent/50'}`}>
                <span className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${on ? 'border-foreground bg-foreground text-background' : ''}`}>{on && <Check className="h-3 w-3" />}</span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold">{r.name}</span>
                  <span className="block text-xs text-muted-foreground">{[r.meal, r.refundable === true ? 'Free cancellation' : ''].filter(Boolean).join(' · ')}</span>
                </span>
                <span className="text-right tabular-nums"><span className="block text-sm font-semibold">{usd(r.usdTotal)}</span><span className="block text-xs text-muted-foreground">{usd(r.usdNight)} / night</span></span>
              </Link>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
