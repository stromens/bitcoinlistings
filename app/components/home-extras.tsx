'use client'

import dynamic from 'next/dynamic'

const NearMe = dynamic(() => import('@/components/near-me').then(m => m.NearMe), {
  ssr: false,
  loading: () => <div className="h-10" />,
})

const SatsHelper = dynamic(() => import('@/components/sats-helper').then(m => m.SatsHelper), {
  ssr: false,
  loading: () => <div className="min-h-[8rem]" />,
})

export function HomeNearMe({ codes }: { codes: string[] }) {
  return <NearMe codes={codes} />
}

export function HomeSatsHelper() {
  return <SatsHelper />
}
