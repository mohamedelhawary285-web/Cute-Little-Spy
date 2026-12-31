/**
 * What a new password still lacks (FR-009), or null when it meets the rule. The
 * form shows it while typing and `setPassword` refuses with it, so both agree.
 */
export function passwordProblem(password: string): { problem: string; length?: number } | null {
  if (!password) return { problem: 'passwordEmpty' }
  // Supabase reads 72 bytes at most, and an Arabic letter is two.
  if (new TextEncoder().encode(password).length > 72) return { problem: 'long' }
  if (password.length < 10) return { problem: 'short', length: password.length }
  if (!/[A-Za-z]/.test(password)) return { problem: 'letter' }
  if (!/[0-9]/.test(password)) return { problem: 'digit' }
  return null
}
