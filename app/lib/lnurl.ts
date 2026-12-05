/**
 * Bech32 LNURL helpers (LUD-06). No extra dependency.
 * Used to turn the LNURL-pay HTTPS URL into a lightning:LNURL1... URI
 * that wallets accept more reliably than lightning:user@domain.
 */

const CHARSET = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l'
const GEN = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3]

function polymod(values: number[]): number {
  let chk = 1
  for (const v of values) {
    const b = chk >> 25
    chk = ((chk & 0x1ffffff) << 5) ^ v
    for (let i = 0; i < 5; i++) {
      if ((b >> i) & 1) chk ^= GEN[i]
    }
  }
  return chk
}

function hrpExpand(hrp: string): number[] {
  const ret: number[] = []
  for (let i = 0; i < hrp.length; i++) ret.push(hrp.charCodeAt(i) >> 5)
  ret.push(0)
  for (let i = 0; i < hrp.length; i++) ret.push(hrp.charCodeAt(i) & 31)
  return ret
}

function createChecksum(hrp: string, data: number[]): number[] {
  const values = hrpExpand(hrp).concat(data).concat([0, 0, 0, 0, 0, 0])
  const mod = polymod(values) ^ 1
  const ret: number[] = []
  for (let i = 0; i < 6; i++) ret.push((mod >> (5 * (5 - i))) & 31)
  return ret
}

function verifyChecksum(hrp: string, data: number[]): boolean {
  return polymod(hrpExpand(hrp).concat(data)) === 1
}

function convertBits(data: ArrayLike<number>, from: number, to: number, pad: boolean): number[] | null {
  let acc = 0
  let bits = 0
  const ret: number[] = []
  const maxv = (1 << to) - 1
  const maxAcc = (1 << (from + to - 1)) - 1
  for (let i = 0; i < data.length; i++) {
    const value = data[i]
    if (value < 0 || value >> from) return null
    acc = ((acc << from) | value) & maxAcc
    bits += from
    while (bits >= to) {
      bits -= to
      ret.push((acc >> bits) & maxv)
    }
  }
  if (pad) {
    if (bits > 0) ret.push((acc << (to - bits)) & maxv)
  } else if (bits >= from || ((acc << (to - bits)) & maxv)) {
    return null
  }
  return ret
}

function bech32Encode(hrp: string, data: number[]): string {
  const combined = data.concat(createChecksum(hrp, data))
  return hrp + '1' + combined.map((d) => CHARSET[d]).join('')
}

function bech32Decode(s: string): { hrp: string; data: number[] } | null {
  const str = s.trim().toLowerCase()
  if (str.length < 8) return null
  for (let i = 0; i < str.length; i++) {
    const c = str.charCodeAt(i)
    if (c < 33 || c > 126) return null
  }
  const pos = str.lastIndexOf('1')
  if (pos < 1 || pos + 7 > str.length) return null
  const hrp = str.slice(0, pos)
  const data: number[] = []
  const payload = str.slice(pos + 1)
  for (let i = 0; i < payload.length; i++) {
    const v = CHARSET.indexOf(payload[i])
    if (v < 0) return null
    data.push(v)
  }
  if (!verifyChecksum(hrp, data)) return null
  return { hrp, data: data.slice(0, -6) }
}

/** Bech32-encode an LNURL-pay HTTPS URL as uppercase LNURL1... */
export function encodeLnurl(url: string): string {
  const words = convertBits(Buffer.from(url, 'utf8'), 8, 5, true)
  if (!words) throw new Error('LNURL encode failed')
  return bech32Encode('lnurl', words).toUpperCase()
}

/** Decode a LNURL1... (optionally with a lightning: prefix) back to the HTTPS URL. */
export function decodeLnurl(lnurl: string): string {
  const raw = String(lnurl).trim().replace(/^lightning:/i, '')
  const dec = bech32Decode(raw)
  if (!dec || dec.hrp !== 'lnurl') throw new Error('Invalid LNURL')
  const bytes = convertBits(dec.data, 5, 8, false)
  if (!bytes) throw new Error('Invalid LNURL data')
  return Buffer.from(bytes).toString('utf8')
}
