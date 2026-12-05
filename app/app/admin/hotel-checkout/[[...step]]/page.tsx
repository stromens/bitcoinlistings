import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { HotelCheckout, type CheckoutStep } from '@/components/hotel-checkout'
import { prototypesAllowed, PROTOTYPE_ROBOTS } from '@/lib/prototypes-admin'
import { lookupAffiliate } from '@/lib/affiliates'
import { travalaHotelUrl, wrapTemplate, nightsBetween, type HotelRow, type RoomRow } from '@/lib/hotels'
import snapshot from '@/data/hotel-checkout-snapshot.json'

export const dynamic = 'force-dynamic'

const STEPS: CheckoutStep[] = ['stay', 'invoice', 'booking', 'confirmed', 'refund']

export async function generateMetadata(): Promise<Metadata> {
  if (!(await prototypesAllowed())) return { title: 'Not found', robots: PROTOTYPE_ROBOTS }
  return { title: { absolute: 'Hotel checkout' }, robots: PROTOTYPE_ROBOTS }
}

/** Admin-only prototype: hotel -> Lightning invoice (swap to USDC on Base) -> Travala booking. Dry-run: nothing is paid or booked.
 *  bitcoinlistings.org: 404 unless next-auth admin session or Bearer BOT_ADMIN_TOKEN. Test copy: open, noindex. */
export default async function HotelCheckoutPage({ params, searchParams }: { params: { step?: string[] }; searchParams: { hotel?: string; provider?: string; room?: string } }) {
  if (!(await prototypesAllowed())) notFound()
  const seg = params.step || []
  if (seg.length > 1) notFound()
  const step = (seg[0] || 'stay') as CheckoutStep
  if (!STEPS.includes(step)) notFound()

  const hotels = snapshot.hotels as unknown as HotelRow[]
  const hotel = hotels.find(h => h.id === searchParams.hotel) || hotels.find(h => h.id === '4014') || hotels[0]
  const roomOptions = ((snapshot as unknown as { roomOptions?: Record<string, RoomRow[]> }).roomOptions || {})[hotel.id] || []
  const room = roomOptions.find(r => r.id === searchParams.room) || roomOptions[0] || null
  const stay = { location: snapshot.location, checkIn: snapshot.checkIn, checkOut: snapshot.checkOut, rooms: snapshot.rooms }
  const nights = nightsBetween(stay.checkIn, stay.checkOut)
  const hu = travalaHotelUrl(hotel.name, hotel.id, { checkIn: stay.checkIn, checkOut: stay.checkOut, rooms: stay.rooms })
  const hit = lookupAffiliate('cme4rgpfd00clqr01w1gvdj9h', 'https://www.travala.com/')
  const travalaHref = hit && hit.entry.mode === 'template' ? wrapTemplate(hit.entry.template, hu) : hu
  const provider = searchParams.provider === 'satora' ? 'satora' : 'flashnet'

  return (
    <SiteShell>
      <HotelCheckout step={step} hotel={hotel} hotels={hotels} stay={{ ...stay, nights }} travalaHref={travalaHref} provider={provider} roomOptions={roomOptions} room={room} />
    </SiteShell>
  )
}
