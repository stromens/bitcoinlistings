/**
 * Carriers Travala does not sell (so they cannot be booked with bitcoin here).
 * Evidence, 2026-12-02 (public Travala offer-request JSON, plus dest-travala-spot.json):
 *   - FR (Ryanair) never appeared in Travala results: STO–RIX, STO–TIA, LON–BOG cache FR,
 *     Travala returned other airlines only. STO–TCI / ARN–TFS (2027-01-24) Travala airlines
 *     were D8, SK, W6, W4, VY, … — no FR. VST–TFS (the Ryanair cache route) returned no offers.
 *   - MW (Malta Air, Ryanair group): STO–DAC cache MW, not in Travala’s airline list.
 *   - RK (Ryanair UK), RR (Buzz), LW (Lauda Europe) are the rest of the Ryanair group;
 *     treated the same (no Travala inventory; same distribution policy as FR).
 * Wizz (W6/W4/W9), Norwegian (D8/DY), SAS (SK), easyJet (U2) do appear on Travala and are kept.
 */
export const TRAVALA_EXCLUDED = new Set(['FR', 'RK', 'RR', 'MW', 'LW'])

export function isTravalaBookable(airline: string | undefined | null): boolean {
  const al = (airline || '').toUpperCase()
  if (!al) return false
  return !TRAVALA_EXCLUDED.has(al)
}
