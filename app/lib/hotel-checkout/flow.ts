/** Checkout state machine for the admin hotel checkout prototype. Pure data: no provider call, no payment, no booking.
 *
 *  quoted ──create invoice (dry-run)──▶ invoice_shown ──customer pays LN──▶ swap_pending ──USDC on Base delivered──▶ swap_done
 *     swap_done ──re-quote Travala──▶ booking_pending ──Travala confirms──▶ booked
 *  Failure branches (we carry the risk once the customer's sats are converted):
 *     swap_pending ──swap fails/expires──▶ swap_failed            (Lightning: unpaid invoice expires; paid-but-failed = provider refund)
 *     booking_pending ──booking fails / price moved up──▶ refund_due ──refund sent──▶ refunded
 */
export type CheckoutState =
  | 'quoted' | 'invoice_shown' | 'swap_pending' | 'swap_done' | 'booking_pending' | 'booked'
  | 'swap_failed' | 'refund_due' | 'refunded'

export const CHECKOUT_TRANSITIONS: Record<CheckoutState, CheckoutState[]> = {
  quoted: ['invoice_shown'],
  invoice_shown: ['swap_pending', 'swap_failed'],
  swap_pending: ['swap_done', 'swap_failed'],
  swap_done: ['booking_pending'],
  booking_pending: ['booked', 'refund_due'],
  booked: [],
  swap_failed: ['refund_due'],
  refund_due: ['refunded'],
  refunded: [],
}

/** Refund handling stub. Nothing here moves money.
 *  - Before the swap settles (invoice unpaid/expired): nothing to refund.
 *  - Swap settled, booking failed or Travala price moved above what was collected: USDC sits in our Base wallet.
 *    Refund = send the customer back the sats they paid, by one of:
 *      a) reverse swap USDC (Base) -> Lightning to a customer-supplied Lightning address / BOLT11 (Flashnet supports
 *         Base USDC -> Lightning as a route; Satora supports EVM -> Lightning), paid from our Base wallet;
 *      b) manual refund by the maintainer.
 *    Price-moved-down after payment: keep the difference or refund it (policy decision for the maintainer).
 *  - Partial: if the swap delivered less USDC than the booking needs (slippage), top up from our wallet or refund. */
export interface RefundCase {
  orderId: string
  reason: 'booking_failed' | 'price_moved' | 'swap_underdelivered' | 'customer_cancelled'
  customerPaidSats: number
  usdcHeldUnits: string
  customerRefundTarget?: string
  status: 'open' | 'refund_sent' | 'closed'
}

export function openRefundCase(orderId: string, reason: RefundCase['reason'], customerPaidSats: number, usdcHeldUnits: string): RefundCase {
  return { orderId, reason, customerPaidSats, usdcHeldUnits, status: 'open' }
}
