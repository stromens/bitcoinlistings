export const PROD_HOSTS = ['bitcoinlistings.org', 'www.bitcoinlistings.org']

export function isProdHostname(host: string | null | undefined): boolean {
  return PROD_HOSTS.includes((host || '').toLowerCase().split(':')[0])
}
