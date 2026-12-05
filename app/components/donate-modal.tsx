'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useBackToClose } from '@/hooks/use-back-to-close'
import { createPortal } from 'react-dom'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Zap, Copy, Check, Delete, X } from 'lucide-react'
import { useI18n } from '@/components/i18n-provider'
import { useRates } from '@/lib/rates'
import { formatSats } from '@/lib/money'
import { encodeLnurl } from '@/lib/lnurl'

// Set NEXT_PUBLIC_DONATE_LIGHTNING_ADDRESS (user@domain) to enable donations.
const LIGHTNING_ADDRESS = process.env.NEXT_PUBLIC_DONATE_LIGHTNING_ADDRESS || ''
// Bech32 LNURL-pay for https://<domain>/.well-known/lnurlp/<user>
// Wallets accept lightning:LNURL1... much more reliably than lightning:user@domain.
const [LN_USER = '', LN_HOST = ''] = LIGHTNING_ADDRESS.split('@')
const LNURL = LIGHTNING_ADDRESS ? encodeLnurl(`https://${LN_HOST}/.well-known/lnurlp/${LN_USER}`) : ''
const LNURL_URI = `lightning:${LNURL}`
const QUICK_USD = [1, 5, 21] as const
const KEYPAD: Array<string | 'back'> = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '.', '0', 'back']

type Limits = { minSats: number; maxSats: number; commentAllowed: number; minUsd?: number; maxUsd?: number }
type Tab = 'scan' | 'amount'

type Invoice = {
  pr: string
  amountSats: number
  amountUsd: number
  expiresAt: number
  verify: string | null
}

function formatRemain(ms: number): string {
  const s = Math.max(0, Math.ceil(ms / 1000))
  const m = Math.floor(s / 60)
  const r = s % 60
  return `${m}:${r.toString().padStart(2, '0')}`
}

function formatUsd(n: number): string {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(n)
}

function applyKey(current: string, key: string): string {
  if (key === 'back') return current.slice(0, -1)
  if (key === '.') {
    if (current.includes('.')) return current
    return current === '' ? '0.' : current + '.'
  }
  if (!/^\d$/.test(key)) return current
  if (current === '0') return key
  const dot = current.indexOf('.')
  if (dot >= 0 && current.length - dot > 2) return current
  const intPart = dot >= 0 ? current.slice(0, dot) : current
  if (dot < 0 && intPart.length >= 8) return current
  return current + key
}

function parseUsdInput(amount: string): number | null {
  if (!amount || amount === '.' || amount === '0' || amount === '0.') return null
  if (!/^\d+(\.\d{0,2})?$/.test(amount)) return null
  const n = Number(amount)
  if (!Number.isFinite(n) || n <= 0) return null
  return Math.round(n * 100) / 100
}

function useQrDataUrl(value: string) {
  const [src, setSrc] = useState('')
  useEffect(() => {
    if (!value) {
      setSrc('')
      return
    }
    let alive = true
    const payload = value.startsWith('lightning:') ? value : `lightning:${value}`
    import('qrcode')
      .then((QR) =>
        QR.toDataURL(payload, {
          errorCorrectionLevel: 'M',
          margin: 4,
          width: 768,
          color: { dark: '#000000', light: '#FFFFFF' },
        }),
      )
      .then((url) => {
        if (alive) setSrc(url)
      })
      .catch(() => {
        if (alive) setSrc('')
      })
    return () => {
      alive = false
    }
  }, [value])
  return src
}

function openWallet(uri: string, e: React.MouseEvent<HTMLAnchorElement>) {
  // Custom schemes often fail with target=_blank or window.open in mobile /
  // in-app browsers. Navigate in the same window from a user gesture instead.
  e.preventDefault()
  window.location.href = uri
}

function QrLightbox({ src, label, onClose }: { src: string; label: string; onClose: () => void }) {
  const { t } = useI18n()
  const dismiss = useBackToClose(true, onClose)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') dismiss()
    }
    window.addEventListener('keydown', onKey)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = prev
    }
  }, [dismiss])

  if (typeof document === 'undefined') return null
  return createPortal(
    <div
      className="fixed inset-0 z-[200] flex items-center justify-center bg-black/85 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={label}
      onClick={dismiss}
    >
      <button
        type="button"
        onClick={dismiss}
        className="absolute right-4 top-4 rounded-full bg-white text-black p-2 shadow-lg hover:bg-neutral-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
        aria-label={t('close')}
      >
        <X className="h-5 w-5" />
      </button>
      <div
        className="bg-white p-5 sm:p-6 rounded-2xl shadow-2xl w-[min(92vw,520px)] aspect-square"
        onClick={(e) => e.stopPropagation()}
      >
        <img src={src} alt="" className="h-full w-full object-contain" />
      </div>
    </div>,
    document.body,
  )
}

export function DonateModal({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { t } = useI18n()
  const rates = useRates()
  const [copied, setCopied] = useState(false)
  const [amount, setAmount] = useState('')
  const [comment, setComment] = useState('')
  const [limits, setLimits] = useState<Limits | null>(null)
  const [invoice, setInvoice] = useState<Invoice | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [errorVars, setErrorVars] = useState<{ min?: string; max?: string }>({})
  const [errorKey, setErrorKey] = useState<'' | 'invalidAmount' | 'amountOutOfRange' | 'invoiceFailed'>('')
  const [now, setNow] = useState(() => Date.now())
  const [settled, setSettled] = useState(false)
  const [tab, setTab] = useState<Tab>('scan')
  const [enlargeSrc, setEnlargeSrc] = useState('')
  const amountRef = useRef(amount)
  amountRef.current = amount
  const invoiceQr = useQrDataUrl(invoice?.pr || '')
  const addressQr = useQrDataUrl(LNURL_URI)

  useEffect(() => {
    if (!open) return
    setCopied(false)
    setAmount('')
    setComment('')
    setInvoice(null)
    setLoading(false)
    setError('')
    setErrorKey('')
    setSettled(false)
    setTab('scan')
    setEnlargeSrc('')
    let alive = true
    fetch('/api/donate-invoice', { cache: 'no-store' })
      .then(async (r) => {
        const j = await r.json().catch(() => ({}))
        if (!alive) return
        if (!r.ok || !j?.minSats) {
          setError(typeof j?.error === 'string' && j.error ? j.error : 'Could not reach the Lightning address')
          return
        }
        setLimits({
          minSats: Number(j.minSats),
          maxSats: Number(j.maxSats),
          commentAllowed: Number(j.commentAllowed) || 0,
          minUsd: j.minUsd != null ? Number(j.minUsd) : undefined,
          maxUsd: j.maxUsd != null ? Number(j.maxUsd) : undefined,
        })
      })
      .catch(() => {
        if (alive) setError('Could not reach the Lightning address')
      })
    return () => {
      alive = false
    }
  }, [open])

  useEffect(() => {
    if (!invoice || settled) return
    const id = window.setInterval(() => setNow(Date.now()), 250)
    return () => window.clearInterval(id)
  }, [invoice, settled])

  useEffect(() => {
    if (!invoice?.verify || settled) return
    let alive = true
    const poll = async () => {
      try {
        const r = await fetch('/api/donate-invoice', {
          method: 'POST',
          cache: 'no-store',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ verify: invoice.verify }),
        })
        const j = await r.json()
        if (!alive) return
        if (j?.settled === true) setSettled(true)
      } catch {
        /* try again on the next tick */
      }
    }
    poll()
    const id = window.setInterval(poll, 3000)
    return () => {
      alive = false
      window.clearInterval(id)
    }
  }, [invoice, settled])

  const copyToClipboard = useCallback(async (text: string) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch (err) {
      console.error('Failed to copy text: ', err)
    }
  }, [])

  const usd = useMemo(() => parseUsdInput(amount), [amount])

  const previewSats = useMemo(() => {
    if (usd == null || !rates?.usd) return null
    return Math.round((usd / rates.usd) * 100_000_000)
  }, [usd, rates])

  const remaining = invoice ? invoice.expiresAt - now : 0
  const expired = !!invoice && !settled && remaining <= 0

  const pressKey = useCallback((key: string) => {
    setError('')
    setErrorKey('')
    setAmount((prev) => applyKey(prev, key))
  }, [])

  const setQuick = (n: number) => {
    setError('')
    setErrorKey('')
    setAmount(String(n))
  }

  const getInvoice = useCallback(async () => {
    const value = parseUsdInput(amountRef.current)
    if (value == null) {
      setErrorKey('invalidAmount')
      setError('')
      return
    }
    if (limits?.minUsd != null && limits.maxUsd != null && (value < limits.minUsd || value > limits.maxUsd)) {
      setErrorKey('amountOutOfRange')
      setErrorVars({ min: formatUsd(limits.minUsd), max: formatUsd(limits.maxUsd) })
      setError('')
      return
    }
    setLoading(true)
    setError('')
    setErrorKey('')
    setSettled(false)
    try {
      const r = await fetch('/api/donate-invoice', {
        method: 'POST',
        cache: 'no-store',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          amountUsd: value,
          comment: comment.trim() || undefined,
        }),
      })
      const j = await r.json()
      if (!r.ok || !j?.pr) {
        if (j?.code === 'invalid_amount') setErrorKey('invalidAmount')
        else if (j?.code === 'out_of_range') {
          setErrorKey('amountOutOfRange')
          setErrorVars({
            min: formatUsd(Number(j.minUsd || limits?.minUsd || 0)),
            max: formatUsd(Number(j.maxUsd || limits?.maxUsd || 0)),
          })
        } else setErrorKey('invoiceFailed')
        setError(typeof j?.error === 'string' ? j.error : '')
        setInvoice(null)
        return
      }
      setCopied(false)
      setInvoice({
        pr: j.pr,
        amountSats: Number(j.amountSats),
        amountUsd: Number(j.amountUsd) || value,
        expiresAt: Number(j.expiresAt) || Date.now() + 900_000,
        verify: typeof j.verify === 'string' ? j.verify : null,
      })
      setNow(Date.now())
    } catch {
      setErrorKey('invoiceFailed')
      setError('')
      setInvoice(null)
    } finally {
      setLoading(false)
    }
  }, [comment, limits])

  useEffect(() => {
    if (!open || invoice || settled || loading || tab !== 'amount') return
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)) return
      if (e.metaKey || e.ctrlKey || e.altKey) return
      if (e.key >= '0' && e.key <= '9') {
        e.preventDefault()
        pressKey(e.key)
      } else if (e.key === '.' || e.key === ',') {
        e.preventDefault()
        pressKey('.')
      } else if (e.key === 'Backspace') {
        e.preventDefault()
        pressKey('back')
      } else if (e.key === 'Enter') {
        e.preventDefault()
        void getInvoice()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, invoice, settled, loading, tab, pressKey, getInvoice])

  const newInvoice = () => {
    setInvoice(null)
    setSettled(false)
    setCopied(false)
    setError('')
    setErrorKey('')
    setTab('amount')
    setEnlargeSrc('')
  }

  const errorText = errorKey ? t(errorKey, errorVars) : error
  const display = amount === '' ? '0' : amount

  const amountSummary = (usdAmt: number, satsAmt: number) => (
    <p className="text-center">
      <span className="block text-xl font-semibold tabular-nums text-foreground">{formatUsd(usdAmt)}</span>
      <span className="block text-sm font-medium text-muted-foreground">{formatSats(satsAmt)}</span>
    </p>
  )

  const tabBtn = (id: Tab, label: string) => (
    <button
      type="button"
      onClick={() => setTab(id)}
      className={`h-9 rounded-lg px-3 text-sm font-semibold transition-colors ${
        tab === id
          ? 'bg-background text-foreground shadow-sm'
          : 'text-muted-foreground hover:text-foreground'
      }`}
      aria-pressed={tab === id}
    >
      {label}
    </button>
  )

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="w-[95vw] max-w-md mx-auto max-h-[90vh] overflow-y-auto p-4 sm:p-6">
        <DialogHeader className="space-y-0">
          <DialogTitle className="text-center">{t('supportTitle')}</DialogTitle>
        </DialogHeader>
        <div className="flex flex-col items-center gap-3 pt-1">
          {settled ? (
            <div className="flex flex-col items-center text-center space-y-3 py-6 px-4">
              <div className="rounded-full bg-green-600 text-white p-3">
                <Check className="h-6 w-6" />
              </div>
              <p className="text-lg font-semibold">{t('thankYou')}</p>
              {invoice && amountSummary(invoice.amountUsd, invoice.amountSats)}
              <Button variant="outline" size="sm" onClick={newInvoice}>
                {t('newInvoice')}
              </Button>
            </div>
          ) : invoice ? (
            <>
              <button
                type="button"
                className="relative w-[280px] h-[280px] sm:w-[300px] sm:h-[300px] bg-white p-2 rounded-2xl border shadow-lg cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                onClick={() => invoiceQr && setEnlargeSrc(invoiceQr)}
                title={t('tapToEnlarge')}
                aria-label={t('tapToEnlarge')}
              >
                {!expired && invoiceQr && (
                  <img src={invoiceQr} alt="" className="h-full w-full object-contain" />
                )}
                {!expired && !invoiceQr && (
                  <div className="h-full w-full animate-pulse rounded-xl bg-muted" />
                )}
                {expired && (
                  <div className="flex h-full items-center justify-center text-center px-4">
                    <p className="text-sm font-medium text-foreground">{t('invoiceExpired')}</p>
                  </div>
                )}
              </button>
              <p className="text-xs text-muted-foreground -mt-1">{t('tapToEnlarge')}</p>
              <div className="text-center space-y-2 w-full px-1 sm:px-4">
                {amountSummary(invoice.amountUsd, invoice.amountSats)}
                {!expired && (
                  <div
                    className="flex items-center justify-center space-x-2 cursor-pointer hover:bg-muted/50 p-2 rounded-lg transition-colors group"
                    onClick={() => copyToClipboard(invoice.pr)}
                  >
                    <p className="text-[11px] sm:text-xs font-mono text-primary break-all text-left max-w-[16rem] sm:max-w-[20rem] select-all leading-snug">
                      {invoice.pr.slice(0, 22)}…
                    </p>
                    {copied ? (
                      <Check className="h-4 w-4 text-green-600 flex-shrink-0" />
                    ) : (
                      <Copy className="h-4 w-4 text-muted-foreground group-hover:text-primary flex-shrink-0 transition-colors" />
                    )}
                  </div>
                )}
                {copied && !expired && (
                  <p className="text-xs text-green-700 dark:text-green-400 font-medium">{t('copied')}</p>
                )}
                <p className={`text-xs font-medium ${expired || remaining < 60_000 ? 'text-red-600 dark:text-red-400' : 'text-muted-foreground'}`}>
                  {expired ? t('invoiceExpired') : t('expiresIn', { time: formatRemain(remaining) })}
                </p>
                <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
                  {!expired && (
                    <Button asChild variant="outline" size="sm">
                      <a href={`lightning:${invoice.pr}`} onClick={(e) => openWallet(`lightning:${invoice.pr}`, e)}>
                        <Zap className="h-4 w-4 mr-1.5" />
                        {t('openInWallet')}
                      </a>
                    </Button>
                  )}
                  <Button variant="outline" size="sm" onClick={newInvoice}>
                    {t('newInvoice')}
                  </Button>
                </div>
              </div>
            </>
          ) : (
            <>
              <div className="grid w-full grid-cols-2 gap-1 rounded-xl border border-border bg-muted/70 p-1" role="tablist">
                {tabBtn('scan', t('donateScan'))}
                {tabBtn('amount', t('donateEnterAmount'))}
              </div>

              {tab === 'scan' ? (
                <>
                  <button
                    type="button"
                    className="w-[256px] h-[256px] sm:w-[264px] sm:h-[264px] bg-white p-2 rounded-2xl border shadow-lg cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    onClick={() => addressQr && setEnlargeSrc(addressQr)}
                    title={t('tapToEnlarge')}
                    aria-label={t('tapToEnlarge')}
                  >
                    {addressQr ? (
                      <img
                        src={addressQr}
                        alt={t('lnAddressQrAlt')}
                        width={240}
                        height={240}
                        className="h-full w-full object-contain"
                      />
                    ) : (
                      <div className="h-full w-full animate-pulse rounded-xl bg-muted" />
                    )}
                  </button>
                  <p className="text-xs text-muted-foreground -mt-1">{t('tapToEnlarge')}</p>
                  <div className="text-center space-y-1.5 w-full">
                    <p className="text-sm font-medium text-muted-foreground">{t('lightningAddress')}</p>
                    <button
                      type="button"
                      className="mx-auto flex items-center justify-center gap-2 max-w-full hover:bg-muted/50 px-2 py-1.5 rounded-lg"
                      onClick={() => copyToClipboard(LIGHTNING_ADDRESS)}
                    >
                      <span className="text-sm font-mono text-primary truncate">{LIGHTNING_ADDRESS}</span>
                      {copied ? <Check className="h-4 w-4 text-green-600 shrink-0" /> : <Copy className="h-4 w-4 text-muted-foreground shrink-0" />}
                    </button>
                    {copied && (
                      <p className="text-xs text-green-700 dark:text-green-400 font-medium">{t('copied')}</p>
                    )}
                    {errorText && (
                      <p className="text-sm font-medium text-red-600 dark:text-red-400" role="alert">
                        {errorText}
                      </p>
                    )}
                    <Button asChild variant="outline" size="sm">
                      <a href={LNURL_URI} onClick={(e) => openWallet(LNURL_URI, e)}>
                        <Zap className="h-4 w-4 mr-1.5" />
                        {t('openInWallet')}
                      </a>
                    </Button>
                  </div>
                </>
              ) : (
                <>
                  <div className="w-full text-center pt-0.5">
                    <p className="text-4xl sm:text-5xl font-semibold tabular-nums tracking-tight text-foreground leading-none">
                      ${display}
                    </p>
                    <p className="mt-1.5 text-sm font-medium text-muted-foreground">
                      {previewSats != null
                        ? t('approxSats', { sats: previewSats.toLocaleString() })
                        : usd != null
                          ? '…'
                          : t('approxSats', { sats: '0' })}
                    </p>
                  </div>

                  <div className="flex w-full justify-center gap-2">
                    {QUICK_USD.map((n) => (
                      <Button
                        key={n}
                        type="button"
                        variant={usd === n ? 'default' : 'outline'}
                        size="sm"
                        className="min-w-[4.25rem] tabular-nums font-semibold"
                        onClick={() => setQuick(n)}
                      >
                        ${n}
                      </Button>
                    ))}
                  </div>

                  <div className="grid w-full grid-cols-3 gap-1.5 sm:gap-2" role="group" aria-label={t('amountSats')}>
                    {KEYPAD.map((key) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => pressKey(key)}
                        className="h-11 sm:h-12 rounded-xl border border-border bg-card text-lg sm:text-xl font-semibold tabular-nums text-foreground shadow-sm hover:bg-accent active:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        aria-label={key === 'back' ? t('backspace') : key === '.' ? t('decimalPoint') : key}
                      >
                        {key === 'back' ? <Delete className="h-5 w-5 mx-auto" /> : key}
                      </button>
                    ))}
                  </div>

                  <div className="w-full space-y-2">
                    {limits && limits.commentAllowed > 0 && (
                      <div>
                        <label className="block text-xs font-medium text-foreground mb-1" htmlFor="donate-comment">
                          {t('commentOptional')}
                        </label>
                        <Input
                          id="donate-comment"
                          value={comment}
                          onChange={(e) => setComment(e.target.value.slice(0, limits.commentAllowed))}
                          maxLength={limits.commentAllowed}
                          className="h-9 text-sm"
                        />
                      </div>
                    )}
                    {errorText && (
                      <p className="text-sm font-medium text-red-600 dark:text-red-400" role="alert">
                        {errorText}
                      </p>
                    )}
                    <Button
                      className="w-full h-11 bg-primary text-primary-foreground hover:bg-primary/90 font-semibold"
                      onClick={() => void getInvoice()}
                      disabled={loading}
                    >
                      {loading ? t('gettingInvoice') : t('getInvoice')}
                    </Button>
                  </div>
                </>
              )}
            </>
          )}
        </div>
      </DialogContent>
      {enlargeSrc && (
        <QrLightbox src={enlargeSrc} label={t('tapToEnlarge')} onClose={() => setEnlargeSrc('')} />
      )}
    </Dialog>
  )
}
