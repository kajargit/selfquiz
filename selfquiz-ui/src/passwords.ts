import type { MessageKey } from './i18n'

export const MIN_PASSWORD_LENGTH = 8

export function newPasswordProblem(password: string, again: string): MessageKey | null {
  if (password.length < MIN_PASSWORD_LENGTH) return 'serverMessages.password_too_short'
  if (!/[^\p{L}\p{N}\s]/u.test(password)) return 'serverMessages.password_needs_special'
  if (password !== again) return 'setup.mismatch'
  return null
}
