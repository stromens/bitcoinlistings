/** Swap-provider adapter for the admin hotel checkout (Lightning BTC in -> USDC on Base out).
 *  Dry-run only: providers here call public, stateless ESTIMATE endpoints. Nothing is created, funded or paid. */

export type SwapProviderId = 'flashnet' | 'satora'

export interface SwapEstimate {
  provider: SwapProviderId
  label: string
  ok: boolean
  error?: string
  /** Exact-out target: USDC on Base the booking needs (6-decimal smallest units, as a string). */
  targetUsdcUnits: string
  /** Lightning sats the customer would pay for that exact USDC amount (provider fees included). */
  requiredSats: number | null
  /** Provider fee in USDC. */
  providerFeeUsd: number | null
  providerFeeBps: number | null
  /** Extra bridge fee (Satora CCTP Arbitrum -> Base), USDC. */
  bridgeFeeUsd: number | null
  route: string[]
  limits: { minUsd: number | null; maxUsd: number | null; minSats: number | null; maxSats: number | null }
  /** Price validity of a real quote (Flashnet quotes last 2 minutes). */
  quoteTtlSec: number | null
  fetchedAt: string
}

export interface SwapProvider {
  id: SwapProviderId
  label: string
  /** Stateless indicative price for receiving exactly `usdcUnits` (6 decimals) of USDC on Base. */
  estimateExactOut(usdcUnits: bigint): Promise<SwapEstimate>
}
