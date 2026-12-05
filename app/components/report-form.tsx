'use client'

import { useMemo, useState } from 'react'
import { Check, Copy } from 'lucide-react'
import { useI18n } from '@/components/i18n-provider'

export function ReportForm({ shopId, shopName, shopUrl }: { shopId?: string; shopName?: string; shopUrl?: string }) {
  const { t } = useI18n()
  const [name, setName] = useState(shopName || '')
  const [url, setUrl] = useState(shopUrl || '')
  const [kind, setKind] = useState('no-bitcoin')
  const [details, setDetails] = useState('')
  const [copied, setCopied] = useState(false)

  const text = useMemo(() => {
    const label = { 'no-bitcoin': 'No longer accepts bitcoin', down: 'Site or checkout is down', wrong: 'Listing details are wrong', other: 'Other' }[kind] || kind
    return [
      'Bitcoin Listings report',
      shopId ? `Shop id: ${shopId}` : '',
      `Name: ${name || '(not given)'}`,
      `URL: ${url || '(not given)'}`,
      `Issue: ${label}`,
      details ? `Details:\n${details}` : '',
    ].filter(Boolean).join('\n')
  }, [shopId, name, url, kind, details])

  const copy = async () => {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <form className="space-y-4" onSubmit={e => { e.preventDefault(); copy() }}>
      <label className="block text-sm">
        <span className="block mb-1 text-muted-foreground">{t('shopName')}</span>
        <input value={name} onChange={e => setName(e.target.value)} className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm" />
      </label>
      <label className="block text-sm">
        <span className="block mb-1 text-muted-foreground">{t('shopWebsite')}</span>
        <input value={url} onChange={e => setUrl(e.target.value)} className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm" />
      </label>
      <label className="block text-sm">
        <span className="block mb-1 text-muted-foreground">{t('whatIsWrong')}</span>
        <select value={kind} onChange={e => setKind(e.target.value)} className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm">
          <option value="no-bitcoin">{t('issueNoBitcoin')}</option>
          <option value="down">{t('issueDown')}</option>
          <option value="wrong">{t('issueWrong')}</option>
          <option value="other">{t('issueOther')}</option>
        </select>
      </label>
      <label className="block text-sm">
        <span className="block mb-1 text-muted-foreground">{t('detailsOptional')}</span>
        <textarea value={details} onChange={e => setDetails(e.target.value)} rows={4} className="w-full rounded-xl border border-input bg-background px-3 py-2 text-sm" />
      </label>
      <button type="submit" className="inline-flex items-center gap-2 rounded-full bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
        {copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />}
        {copied ? t('copied') : t('copyReport')}
      </button>
    </form>
  )
}
