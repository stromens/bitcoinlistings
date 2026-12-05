'use client'

import { isProdHostname } from '@/lib/site-host'
import { useSession } from 'next-auth/react'
import { useEffect, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Plus, Settings, Heart, Sun, Moon, Menu } from 'lucide-react'
import { useURLTheme } from '@/hooks/use-url-theme'
import Link from 'next/link'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { useI18n } from '@/components/i18n-provider'
import { DonateModal } from '@/components/donate-modal'
import { flightsT } from '@/lib/flights-i18n'
import { hotelsT } from '@/lib/hotels-i18n'
import { BetaPill } from '@/components/beta-pill'


export function Header() {
  // Live site (bitcoinlistings.org) hides the Test badge; shown on the test copy after mount.
  const [isTestHost, setIsTestHost] = useState(false)
  useEffect(() => { setIsTestHost(!isProdHostname(window.location.hostname)) }, [])
  const { data: session } = useSession()
  const { resolvedTheme, toggleTheme } = useURLTheme()
  const [showDonateModal, setShowDonateModal] = useState(false)
  const [mounted, setMounted] = useState(false)
  const { t, locale } = useI18n()

  useEffect(() => { setMounted(true) }, [])

  const flightsLabel = flightsT(locale)('flights')
  const hotelsLabel = hotelsT(locale)('hotels')
  const isStaff = session?.user?.role === 'admin' || session?.user?.role === 'moderator'

  return (
    <header className="sticky top-0 z-50 w-full border-b border-border/80 bg-background/85 backdrop-blur-md">
      <div className="container flex h-16 items-center justify-between gap-2 px-3 sm:px-4 mx-auto max-w-6xl flex-nowrap">
        <Link href="/" className="flex items-center gap-2 shrink-0" aria-label="Bitcoin Listings">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/favicon.svg" alt="" width={28} height={28} className="h-7 w-7 rounded-md shrink-0" />
          <span className="hidden min-[360px]:inline font-semibold tracking-tight text-[15px] sm:text-base whitespace-nowrap shrink-0">
            <span className="text-primary">Bitcoin</span> Listings
          </span>
          {isTestHost ? (
            <span className="rounded-full bg-muted px-1.5 py-0.5 text-[10px] font-medium tracking-wide text-muted-foreground">
              {t('testBadge')}
            </span>
          ) : null}
        </Link>

        <nav className="flex items-center gap-1 sm:gap-2 min-w-0 shrink">
          <div className="hidden md:flex items-center gap-1 sm:gap-2 min-w-0 overflow-x-auto overflow-y-hidden [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
            <Link href="/search" className="inline-flex shrink-0 text-sm font-medium px-2 py-1.5 rounded-md hover:text-primary">{t('products')}</Link>
            <Link href="/gift-cards" className="inline-flex shrink-0 text-sm font-medium px-2 py-1.5 rounded-md hover:text-primary">{t('giftCards')}</Link>
            <Link href="/esims" className={`inline-flex shrink-0 text-sm font-medium px-2 py-1.5 rounded-md hover:text-primary `}>{t('esims')}</Link>
            <Link href="/flights" className="inline-flex shrink-0 items-center gap-1 text-sm font-medium px-2 py-1.5 rounded-md hover:text-primary">{flightsLabel}<BetaPill /></Link>
            <Link href="/hotels" className="inline-flex shrink-0 items-center gap-1 text-sm font-medium px-2 py-1.5 rounded-md hover:text-primary">{hotelsLabel}<BetaPill /></Link>
          </div>
          {/* Mobile: hamburger with only the primary section links. */}
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="sm" className="px-2 shrink-0 md:hidden" aria-label={t('more')}>
                <Menu className="h-4 w-4" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem asChild><Link href="/search">{t('products')}</Link></DropdownMenuItem>
              <DropdownMenuItem asChild><Link href="/gift-cards">{t('giftCards')}</Link></DropdownMenuItem>
              <DropdownMenuItem asChild><Link href="/esims">{t('esims')}</Link></DropdownMenuItem>
              <DropdownMenuItem asChild><Link href="/flights" className="flex items-center gap-1.5">{flightsLabel}<BetaPill /></Link></DropdownMenuItem>
              <DropdownMenuItem asChild><Link href="/hotels" className="flex items-center gap-1.5">{hotelsLabel}<BetaPill /></Link></DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setShowDonateModal(true)}
            className="px-2 sm:px-3 shrink-0"
            aria-label={t('donate')}
            data-bl="donate-btn-v2"
          >
            <Heart className="hidden min-[390px]:inline h-4 w-4 mr-1 sm:mr-1.5 shrink-0" />
            <span className="whitespace-nowrap bl-donate-label">{t('donate')}</span>
          </Button>
          <Button asChild size="sm" className="bg-primary text-primary-foreground hover:bg-primary/90 shrink-0">
            <Link href="/submit" aria-label={t('submitShop')}>
              <Plus className="h-4 w-4 lg:mr-1.5" />
              <span className="hidden lg:inline">{t('submitShop')}</span>
            </Link>
          </Button>
          {mounted && (
            <Button
              variant="outline"
              size="sm"
              onClick={toggleTheme}
              title={t('switchTheme')}
              className="px-2 shrink-0"
            >
              {resolvedTheme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </Button>
          )}
          {isStaff && (
            <Button asChild variant="outline" size="sm" title="Admin" className="shrink-0">
              <Link href="/admin"><Settings className="h-4 w-4" /></Link>
            </Button>
          )}
        </nav>
      </div>


      <DonateModal open={showDonateModal} onOpenChange={setShowDonateModal} />
    </header>
  )
}
