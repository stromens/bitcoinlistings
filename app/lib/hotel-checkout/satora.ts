import type { SwapEstimate, SwapProvider } from './types'

const BASE = 'https://api.satora.io'
// Arbitrum USDC is the CCTP hub; bridge_target_chain=Base makes the payout land as USDC on Base (chain 8453).
const ARB_USDC = '0xaf88d065e77c8cC2239327C5EDb3A432268e5831'

/** Satora: Lightning BTC -> USDC (Arbitrum hub) -> CCTP bridge -> USDC on Base. Public GET /quote, no API key needed
 *  (optional API key only for tracking). createSwap is NOT called here: it generates the swap secret client-side and
 *  returns the BOLT11 invoice; after payment the recipient side must claim (gasless) and then bridge to Base. */
export const satora: SwapProvider = {
  id: 'satora',
  label: 'Satora',
  async estimateExactOut(usdcUnits: bigint): Promise<SwapEstimate> {
    const base: SwapEstimate = {
      provider: 'satora', label: 'Satora', ok: false, targetUsdcUnits: usdcUnits.toString(), requiredSats: null,
      providerFeeUsd: null, providerFeeBps: null, bridgeFeeUsd: null, route: [], limits: { minUsd: null, maxUsd: null, minSats: null, maxSats: null },
      quoteTtlSec: null, fetchedAt: new Date().toISOString(),
    }
    try {
      const q = new URLSearchParams({ source_chain: 'Lightning', source_token: 'btc', target_chain: '42161', target_token: ARB_USDC, bridge_target_chain: 'Base', target_amount: usdcUnits.toString() })
      const r = await fetch(`${BASE}/quote?${q}`, { cache: 'no-store', signal: AbortSignal.timeout(12000), headers: { 'User-Agent': 'BitcoinListings/1.0 (+https://bitcoinlistings.org)' } })
      const j: any = await r.json().catch(() => ({}))
      if (!r.ok || j.net_source_amount == null) return { ...base, error: String(j?.error || `http ${r.status}`) }
      const net = Number(j.net_source_amount), gross = Number(j.source_amount)
      const btcUsd = Number(j.exchange_rate)
      const feeSats = Math.max(0, net - gross) // exact-out: net_source_amount already includes protocol + network fees
      const bridge = j.bridge_fee != null ? Number(j.bridge_fee) / 1e6 : null
      const feeUsd = btcUsd > 0 ? (feeSats / 1e8) * btcUsd + (bridge || 0) : null
      return {
        ...base, ok: true, requiredSats: net,
        providerFeeUsd: feeUsd,
        providerFeeBps: Number.isFinite(Number(j.protocol_fee_rate)) ? Math.round(Number(j.protocol_fee_rate) * 10000) : null,
        bridgeFeeUsd: bridge,
        route: ['Lightning BTC', 'USDC (Arbitrum)', 'USDC (Base)'],
        limits: { minUsd: null, maxUsd: null, minSats: Number(j.min_amount) || null, maxSats: Number(j.max_amount) || null },
      }
    } catch {
      return { ...base, error: 'unavailable' }
    }
  },
}
