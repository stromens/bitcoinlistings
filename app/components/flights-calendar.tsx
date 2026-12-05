'use client'

import { useMemo } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { DayPicker, type DateRange } from 'react-day-picker'
import { cn } from '@/lib/utils'

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

/** Short price for a calendar cell: "$153", "kr 1,234" or, on narrow screens, "1.2k". */
export function calPrice(n: number, cur: string, locale: string, compact: boolean): string {
  if (compact) return n >= 1000 ? `${(n / 1000).toFixed(1).replace(/\.0$/, '')}k` : String(Math.round(n))
  try {
    return new Intl.NumberFormat(locale === 'pcm' ? 'en' : locale, { style: 'currency', currency: cur, currencyDisplay: 'narrowSymbol', maximumFractionDigits: 0 }).format(n).replace(/\u00a0/g, ' ')
  } catch { return `${Math.round(n)}` }
}

/** Tertiles over the prices in the visible months: 0 cheaper third, 1 middle, 2 pricey third. Fewer than 3 prices: neutral. */
function thirds(values: number[]): (v: number) => 0 | 1 | 2 {
  const sorted = [...values].sort((a, b) => a - b)
  if (sorted.length < 3) return () => 1
  const lo = sorted[Math.floor(sorted.length / 3) - 1] ?? sorted[0], hi = sorted[Math.ceil((sorted.length * 2) / 3)] ?? sorted[sorted.length - 1]
  return v => (v <= lo ? 0 : v >= hi ? 2 : 1)
}

export function FlightsCalendar(props: {
  trip: 'return' | 'oneway'
  range: DateRange | undefined
  onDay: (d: Date) => void
  month: Date
  onMonth: (d: Date) => void
  months: number
  /** relative cache signal per day (for green/grey/red colour) */
  labels: Record<string, number>
  /** calibrated estimates to print under the day; omitted days stay blank */
  prices?: Record<string, number>
  cur: string
  locale: string
  compact: boolean
  disabledBefore: Date
}) {
  const { labels, prices, month, months, cur, locale, compact } = props
  const classify = useMemo(() => {
    const vis: number[] = []
    for (let i = 0; i < months; i++) {
      const m = new Date(month.getFullYear(), month.getMonth() + i, 1)
      const pre = `${m.getFullYear()}-${String(m.getMonth() + 1).padStart(2, '0')}-`
      for (const [d, p] of Object.entries(labels)) if (d.startsWith(pre)) vis.push(p)
    }
    return thirds(vis)
  }, [labels, month, months])

  const tone = ['bg-emerald-500', 'bg-zinc-400/60 dark:bg-zinc-500/60', 'bg-rose-500']
  const toneLabel = ['cheaper', 'average', 'pricier']
  const selected = props.trip === 'return' ? props.range : props.range?.from
  return (
    <DayPicker
      mode={props.trip === 'return' ? 'range' : 'single'}
      {...({ selected } as any)}
      month={month}
      onMonthChange={props.onMonth}
      numberOfMonths={months}
      showOutsideDays={false}
      disabled={{ before: props.disabledBefore }}
      onDayClick={(d: Date) => props.onDay(d)}
      className="p-1 sm:p-3"
      classNames={{
        months: 'flex flex-col sm:flex-row gap-4',
        month: 'space-y-3',
        caption: 'flex justify-center pt-1 relative items-center',
        caption_label: 'text-sm font-semibold',
        nav: 'flex items-center',
        nav_button: 'h-7 w-7 rounded-full border bg-transparent p-0 inline-flex items-center justify-center opacity-60 hover:opacity-100',
        nav_button_previous: 'absolute left-1',
        nav_button_next: 'absolute right-1',
        table: 'w-full border-collapse',
        head_row: 'flex',
        head_cell: 'text-muted-foreground w-11 sm:w-12 text-[0.75rem] font-normal',
        row: 'flex w-full mt-1',
        cell: 'h-12 w-11 sm:w-12 p-0 text-center text-sm relative [&:has([aria-selected].day-range-middle)]:bg-accent first:[&:has([aria-selected])]:rounded-l-md last:[&:has([aria-selected])]:rounded-r-md',
        day: 'h-12 w-11 sm:w-12 p-0 font-normal rounded-md hover:bg-accent aria-selected:opacity-100 disabled:opacity-40',
        day_selected: 'bg-primary text-primary-foreground hover:bg-primary',
        day_range_middle: 'day-range-middle bg-accent text-accent-foreground aria-selected:bg-accent aria-selected:text-accent-foreground',
        day_today: 'font-bold underline underline-offset-2',
        day_disabled: 'opacity-40',
        day_hidden: 'invisible',
      }}
      components={{
        IconLeft: () => <ChevronLeft className="h-4 w-4" />,
        IconRight: () => <ChevronRight className="h-4 w-4" />,
        DayContent: ({ date, activeModifiers }) => {
          const p = labels[iso(date)]
          const sel = !!activeModifiers.selected && !activeModifiers.range_middle
          return (
            <span className="flex flex-col items-center justify-center leading-none">
              <span className="text-sm">{date.getDate()}</span>
              <span className={cn('mt-0.5 text-[9px] sm:text-[10px] font-medium tabular-nums leading-none whitespace-nowrap', p !== undefined && !sel ? (['text-emerald-600 dark:text-emerald-400','text-muted-foreground','text-rose-600 dark:text-rose-400'][classify(p)]) : 'invisible')}>
                {prices && prices[iso(date)] !== undefined && !sel ? calPrice(prices[iso(date)], cur, locale, compact) : (p !== undefined ? '\u00a0' : '')}
              </span>
              <span aria-label={p !== undefined ? toneLabel[classify(p)] : undefined} className={cn('mt-0.5 h-1 w-5 rounded-full', p !== undefined && !sel ? tone[classify(p)] : 'bg-transparent')} />
            </span>
          )
        },
      }}
    />
  )
}
