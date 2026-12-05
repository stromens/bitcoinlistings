import { permanentRedirect } from 'next/navigation'

export const dynamic = 'force-dynamic'

/** Old admin-only homepage preview: the same homepage is public at /. */
export default async function AdminBrowseHomeRedirect() {
  permanentRedirect('/')
}
