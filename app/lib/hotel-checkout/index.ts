import { flashnet } from './flashnet'
import { satora } from './satora'
import type { SwapProvider, SwapProviderId } from './types'

/** Preferred provider first. */
export const SWAP_PROVIDERS: SwapProvider[] = [flashnet, satora]
export const PREFERRED_PROVIDER: SwapProviderId = 'flashnet'

export function swapProvider(id: string | null | undefined): SwapProvider {
  return SWAP_PROVIDERS.find(p => p.id === id) || SWAP_PROVIDERS[0]
}

/** Our own fee on top of the provider cost, in basis points of the booking amount. 0 until the maintainer sets one. */
export const OUR_FEE_BPS = Math.max(0, Math.min(2000, Number(process.env.HOTEL_CHECKOUT_FEE_BPS || 0) || 0))

/** USDC has 6 decimals; Flashnet exact-out stablecoin amounts must be whole cents. Round UP to the next cent. */
export function usdToUsdcUnitsCeilCent(usd: number): bigint {
  const cents = Math.ceil(Math.round(usd * 100 * 1e6) / 1e6)
  return BigInt(cents) * BigInt(10000)
}

export type { SwapEstimate, SwapProvider, SwapProviderId } from './types'
