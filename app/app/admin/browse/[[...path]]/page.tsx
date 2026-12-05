import { permanentRedirect } from 'next/navigation'

export const dynamic = 'force-dynamic'

type SP = Record<string, string | string[] | undefined>

/** Old admin-only browse preview: now public at /browse (same page, same data). */
export default async function AdminBrowseRedirect({ params, searchParams }: { params: { path?: string[] }; searchParams?: SP }) {
  const key = (params.path || []).map(decodeURIComponent).join('/')
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(searchParams || {})) if (typeof v === 'string') q.set(k, v)
  const qs = q.toString()
  permanentRedirect('/browse' + (key ? '/' + key : '') + (qs ? '?' + qs : ''))
}
