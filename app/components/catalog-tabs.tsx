'use client'

import Link from 'next/link'
import { useI18n } from '@/components/i18n-provider'

type TabId = 'products' | 'gift-cards' | 'esims'

export function CatalogTabs({ active }: { active: TabId }) {
  const { t } = useI18n()
  const tab = (href: string, id: TabId, label: string) => {
    const on = active === id
    return (
      <Link
        href={href}
        role="tab"
        aria-selected={on}
        aria-current={on ? 'page' : undefined}
        className={`shrink-0 whitespace-nowrap rounded-full px-3 py-1.5 text-sm font-medium transition sm:px-4 ${
          on
            ? 'bg-background text-foreground shadow-sm'
            : 'text-muted-foreground hover:text-foreground'
        }`}
      >
        {label}
      </Link>
    )
  }
  return (
    <div role="tablist" aria-label={t('products') + ' / ' + t('giftCards') + ' / ' + t('esims')} className="inline-flex max-w-full overflow-x-auto rounded-full border border-border bg-muted/60 p-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {tab('/search', 'products', t('products'))}
      {tab('/gift-cards', 'gift-cards', t('giftCards'))}
      {tab('/esims', 'esims', t('esims'))}
    </div>
  )
}
