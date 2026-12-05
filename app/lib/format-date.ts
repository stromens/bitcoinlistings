/** Admin date format: "November 27, 2026 10:14" (24h, Europe/Stockholm). */
const TZ = 'Europe/Stockholm'
const dtf = new Intl.DateTimeFormat('en-US', { timeZone: TZ, month: 'long', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const df = new Intl.DateTimeFormat('en-US', { timeZone: TZ, month: 'long', day: 'numeric', year: 'numeric' })

function toDate(v: string | number | Date | null | undefined): Date | null {
  if (v == null || v === '') return null
  const d = v instanceof Date ? v : new Date(v)
  return isNaN(d.getTime()) ? null : d
}

export function fmtDateTime(v: string | number | Date | null | undefined): string {
  const d = toDate(v)
  if (!d) return '–'
  const p = Object.fromEntries(dtf.formatToParts(d).map(x => [x.type, x.value]))
  return `${p.month} ${p.day}, ${p.year} ${p.hour}:${p.minute}`
}

export function fmtDate(v: string | number | Date | null | undefined): string {
  const d = toDate(v)
  return d ? df.format(d) : '–'
}

/** A calendar day "YYYY-MM-DD" (already a Stockholm day) -> "November 27, 2026". */
export function fmtDay(day: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day || '')
  if (!m) return day
  return new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', month: 'long', day: 'numeric', year: 'numeric' }).format(new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], 12)))
}
