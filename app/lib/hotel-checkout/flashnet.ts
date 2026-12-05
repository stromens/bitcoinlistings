import type { SwapEstimate, SwapProvider } from './types'

const BASE = 'https://orchestration.flashnet.xyz'

/** Flashnet Orchestra: Lightning BTC -> USDC on Base, exact-out. Public GET /estimate (no key).
 *  A firm quote (POST /v1/orchestration/quote) needs a Flashnet server key (fn_...) after Flashnet reviews the account,
 *  a recipientAddress (Travala payment address if one exists per booking, else our Base wallet) and, for exact-out, a refundAddress.
 *  Live mode is intentionally not implemented in this prototype. */
export const flashnet: SwapProvider = {
  id: 'flashnet',
  label: 'Flashnet Orchestra',
  async estimateExactOut(usdcUnits: bigint): Promise<SwapEstimate> {
    const base: SwapEstimate = {
      provider: 'flashnet', label: 'Flashnet Orchestra', ok: false, targetUsdcUnits: usdcUnits.toString(), requiredSats: null,
      providerFeeUsd: null, providerFeeBps: null, bridgeFeeUsd: null, route: [], limits: { minUsd: null, maxUsd: null, minSats: null, maxSats: null },
      quoteTtlSec: 120, fetchedAt: new Date().toISOString(),
    }
    try {
      const q = new URLSearchParams({ sourceChain: 'lightning', sourceAsset: 'BTC', destinationChain: 'base', destinationAsset: 'USDC', amount: usdcUnits.toString(), amountMode: 'exact_out' })
      const r = await fetch(`${BASE}/v1/orchestration/estimate?${q}`, { cache: 'no-store', signal: AbortSignal.timeout(12000), headers: { 'User-Agent': 'BitcoinListings/1.0 (+https://bitcoinlistings.org)' } })
      const j: any = await r.json().catch(() => ({}))
      if (!r.ok || j.requiredAmountIn == null) return { ...base, error: String(j?.error?.code || j?.code || `http ${r.status}`) }
      const feeUnits = Number(j.totalFeeAmount ?? j.feeAmount ?? 0)
      return {
        ...base, ok: true,
        requiredSats: Number(j.requiredAmountIn),
        providerFeeUsd: Number.isFinite(feeUnits) ? feeUnits / 1e6 : null,
        providerFeeBps: Number.isFinite(Number(j.feeBps)) ? Number(j.feeBps) : null,
        route: Array.isArray(j.route) ? j.route.map(String) : [],
      }
    } catch (e) {
      return { ...base, error: 'unavailable' }
    }
  },
}

/** Public route limits for Lightning BTC -> Base USDC (no key). */
export async function flashnetLimits(): Promise<{ minUsd: number | null; maxUsd: number | null; minSats: number | null }> {
  try {
    const r = await fetch(`${BASE}/v1/orchestration/limits?sourceChain=lightning&sourceAsset=BTC&destinationChain=base&destinationAsset=USDC`, { next: { revalidate: 3600 }, signal: AbortSignal.timeout(12000) })
    const j: any = await r.json()
    const row = (j.routes || [])[0]
    const n = row?.limits?.orderNotionalUsd
    const s = row?.limits?.exactIn?.requestAmount?.minAmountSmallest
    return { minUsd: n ? Number(n.minCents) / 100 : null, maxUsd: n ? Number(n.maxCents) / 100 : null, minSats: s ? Number(s) : null }
  } catch { return { minUsd: null, maxUsd: null, minSats: null } }
}
