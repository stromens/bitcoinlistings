import bcrypt from 'bcryptjs';
import { randomBytes } from 'crypto';
import { writeFileSync } from 'fs';

// bcrypt cost: 12 minimum; BCRYPT_COST can raise it, never lower it.
export const BCRYPT_COST = Math.max(12, Number(process.env.BCRYPT_COST) || 12);

export function hashPassword(plain: string): Promise<string> {
  return bcrypt.hash(plain, BCRYPT_COST);
}

/**
 * Admin password for setup scripts. Never printed.
 * - ADMIN_PASSWORD set: used as-is (min 12 chars).
 * - Otherwise a random 24-char password is generated and written (mode 600)
 *   to ADMIN_PASSWORD_FILE, which is then required.
 */
export function resolveAdminPassword(): string {
  const fromEnv = process.env.ADMIN_PASSWORD;
  if (fromEnv) {
    if (fromEnv.length < 12) throw new Error('ADMIN_PASSWORD must be at least 12 characters');
    return fromEnv;
  }
  const file = process.env.ADMIN_PASSWORD_FILE;
  if (!file) {
    throw new Error('Set ADMIN_PASSWORD, or ADMIN_PASSWORD_FILE to receive a generated password');
  }
  const generated = randomBytes(18).toString('base64url'); // 24 chars
  writeFileSync(file, `${generated}\n`, { mode: 0o600 });
  console.log(`Generated admin password written to ${file} (mode 600)`);
  return generated;
}

export function requireAdminEmail(): string {
  const email = (process.env.ADMIN_EMAIL || '').trim().toLowerCase();
  if (!email || !email.includes('@')) throw new Error('ADMIN_EMAIL is required');
  return email;
}
